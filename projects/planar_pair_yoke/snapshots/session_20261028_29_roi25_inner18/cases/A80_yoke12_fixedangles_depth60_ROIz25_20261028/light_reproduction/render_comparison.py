"""Compare two finalized fields, with identical fixed magnet design."""
from pathlib import Path
import json,csv,hashlib,datetime
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.patches import Polygon,Ellipse
from matplotlib.font_manager import FontProperties
R=Path(__file__).resolve().parent;O=R/'figures';O.mkdir(exist_ok=True)
plt.rcParams['font.family']=FontProperties(fname='C:/Windows/Fonts/meiryo.ttc').get_name();plt.rcParams['axes.unicode_minus']=False
cfg=json.loads((R/'config/case3d.json').read_text());oldcfg=json.loads((R/'baseline/config/case3d.json').read_text())
assert cfg['magnets']==oldcfg['magnets']
assert [s for s in cfg['layout']['solids'] if s['name']!='steel']==[s for s in oldcfg['layout']['solids'] if s['name']!='steel']
news=json.loads((R/'output/summary3d.json').read_text());olds=json.loads((R/'baseline/output/summary3d.json').read_text())
def complete(m):
    d=dict(m);d['gradient_norm_T_m']=float(np.hypot(d['gx_T_m'],d['gz_T_m']))
    for key in ['residual','slope','total','weighted']:d[key+'_RMS_mT']=d[key+'_RMS_ppm']*d['mean_mT']*1e-6
    return d
old,new=complete(olds['cases']['p4']),complete(news['cases']['p4'])
keys=['center_mT','mean_mT','gx_T_m','gz_T_m','gradient_norm_T_m','residual_RMS_ppm','total_RMS_ppm','weighted_RMS_ppm','residual_RMS_mT','total_RMS_mT','weighted_RMS_mT']
rows=[]
for k in keys:
    pct=100*(new[k]-old[k])/old[k] if abs(old[k])>1e-3 else None
    rows.append({'metric':k,'yoke13':old[k],'yoke12':new[k],'difference_12_minus_13':new[k]-old[k],'percent_relative_to_13':pct})
error={}
for k in ['mean_mT','weighted_RMS_ppm','residual_RMS_ppm','total_RMS_ppm','gz_T_m']:
    delta={tag:news['cases'][tag][k]-olds['cases'][tag][k] for tag in ['base','p4','outer']}
    error[k]={'effect_by_discretization':delta,'p4_minus_p3_effect_change':delta['p4']-delta['base'],'outer_minus_base_effect_change_p3':delta['outer']-delta['base']}
assert all(m['nonlinear_residual']<1e-12 for m in news['cases'].values())
summary={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'fixed_design':True,'reoptimization':False,'baseline':old,'new_yoke12':new,'comparisons':rows,'effect_precision_checks':error,'new_independent_checks':news,'geometry':json.loads((R/'validation/geometry_fixed_design.json').read_text()),'percent_note':'100*(12mm-13mm)/13mm. Near-zero gx has no useful relative percentage; omitted. Gradient signs are retained.','material_note':'Original provisional ma2015 steel law and vacuum_c1 extrapolation unchanged; no new measured material identification.'}
(O/'comparison.json').write_text(json.dumps(summary,indent=2))
with (O/'comparison.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
a=np.load(R/'output/field3d_plot.npz');x,z,B=a['x_mm'],a['z_mm'],a['B_T'];mag=np.linalg.norm(B,axis=2)*1000
fig,ax=plt.subplots(figsize=(13,8.5));fig.subplots_adjust(left=.07,right=.89,bottom=.13,top=.80)
im=ax.pcolormesh(x,z,mag,shading='auto',cmap='turbo',norm=LogNorm(1,3000),rasterized=True)
ax.streamplot(x,z,B[...,0],B[...,2],color=(1,1,1,.8),linewidth=.36,density=3.4,arrowsize=.45)
for solid in cfg['layout']['solids']:
    p=np.array(solid['vertices_mm']);name=solid['name'];ax.add_patch(Polygon(p,closed=True,fill=False,ec='#151d29',lw=1.1,zorder=5))
    if name in cfg['magnets']:
        c=p.mean(0);v=np.array(cfg['magnets'][name]['Br_xyz_T'])[[0,2]];v/=np.linalg.norm(v);length=2 if 'inner' in name else 6
        ax.annotate('',xy=c+v*length/2,xytext=c-v*length/2,arrowprops=dict(arrowstyle='-|>',color='black',lw=1.3,mutation_scale=13),zorder=6)
ax.add_patch(Ellipse((0,25),15,3,fill=False,ec='#ff4fa6',lw=1.9,zorder=7));ax.axhline(0,color='white',ls=':',lw=.6)
ax.set(xlabel='x [mm]',ylabel='z [mm]（中央ヨーク上面＝0）',xlim=(-47,47),ylim=(-16,55),aspect='equal')
cb=fig.colorbar(im,ax=ax,pad=.025,fraction=.034);cb.set_label('|B| [mT]・対数色軸');ticks=[1,3,10,30,100,300,1000,3000];cb.set_ticks(ticks);cb.set_ticklabels([str(t) for t in ticks])
fig.suptitle('ヨーク中央厚12 mm：確定磁石配置・磁化を固定した3D比較',fontsize=16,y=.975)
fig.text(.08,.922,f"中心 {new['center_mT']:.6f} mT ／ ROI平均 {new['mean_mT']:.6f} mT\n一次傾斜 gx={new['gx_T_m']:.3g}, gz={new['gz_T_m']:.6f} T/m ｜ 傾斜除去後 {new['residual_RMS_ppm']:.2f} ／ 前 {new['total_RMS_ppm']:.2f} ppm\n13→12 mm：平均差 {new['mean_mT']-old['mean_mT']:+.6f} mT ({100*(new['mean_mT']/old['mean_mT']-1):+.3f}%) ｜ 重み付きRMS λ=.4：{new['weighted_RMS_ppm']:.2f} ppm",fontsize=10.6,va='top')
fig.text(.08,.044,'奥行60 mm・中央断面y=0・ROI中心z25 mm／15×3 mm楕円。底面だけ−13→−12 mm。\n外角30°・全磁石固定、再最適化なし。外端残厚2 mm（旧最適化ガード3 mmを下回る比較条件）。',fontsize=9.3)
fig.savefig(O/'yoke12_fixed60_field_streamlines.png',dpi=185);plt.close(fig)
datasets=[('13 mm',R/'baseline/output','#175b9a',old),('12 mm',R/'output','#d55b25',new)]
fig,axs=plt.subplots(2,1,sharex=True,figsize=(11,8.6));fig.subplots_adjust(left=.11,right=.96,bottom=.14,top=.91,hspace=.15)
axisdata={}
for label,P,color,m in datasets:
    a=np.load(P/'axis_3d.npz');zz=a['z_mm'];b=np.linalg.norm(a['B_T'],axis=1)*1000;d=a['derivatives_T_m'][2];axisdata[label]=(zz,b,d)
    axs[0].plot(zz,b,color=color,label=f'中央厚{label}：軸上 |B|')
    axs[1].plot(zz,d,color=color,label=f'中央厚{label}：局所 d|B|/dz')
    band=(zz>=23.5)&(zz<=26.5)
    axs[0].plot(zz[band],m['mean_mT']+m['gz_T_m']*(zz[band]-25),ls='--',color=color,label=f'{label}：ROI一次フィット')
    axs[1].hlines(m['gz_T_m'],23.5,26.5,color=color,ls='--',lw=2,label=f'{label}：ROI gz')
for ax in axs:
    ax.axvspan(23.5,26.5,color='#ee8dc6',alpha=.18);ax.axvline(25,color='#cc4488',ls=':',lw=1);ax.grid(alpha=.25);ax.legend(fontsize=8)
axs[0].set_ylabel('|B| [mT]');axs[1].set(xlabel='z [mm]（中央ヨーク上面＝0）',ylabel='符号付き d|B|/dz [T/m]',xlim=(10,40))
for i,ax in enumerate(axs):
    ia=ax.inset_axes([.48,.24,.47,.44])
    for label,P,color,m in datasets:
        zz,b,d=axisdata[label];mask=(zz>=22)&(zz<=28);ia.plot(zz[mask],(b if i==0 else d)[mask],color=color,lw=1.2)
    ia.axvspan(23.5,26.5,color='#ee8dc6',alpha=.18);ia.grid(alpha=.2);ia.set_xlim(22,28);ia.tick_params(labelsize=7);ia.set_title('ROI付近拡大（主軸と同単位）',fontsize=7.5)
fig.suptitle('固定磁石：ヨーク中央厚13→12 mm／中心軸 x=y=0',fontsize=14,y=.97)
err=news['gradient_step_comparison']['ROI_h0p05_vs_h0p1_max_abs_T_m']
fig.text(.11,.028,f'実線：軸上局所微分（中心差分h=0.1 mm）。破線：ROI面積重み付き一次フィット。両者は異なる量。\nROI帯でh=.05/.1 mmの勾配差最大 {err:.3g} T/m。z約11.4 mm付近には差分間隔依存性があります。',fontsize=8.8)
fig.savefig(O/'yoke13_to12_axis_comparison.png',dpi=185);plt.close(fig)
z1,b1,d1=axisdata['13 mm'];z2,b2,d2=axisdata['12 mm'];assert np.array_equal(z1,z2)
np.savetxt(O/'axis_comparison.csv',np.column_stack([z1,b1,b2,b2-b1,d1,d2,d2-d1]),delimiter=',',header='z_mm,B13_mT,B12_mT,delta_B_mT,dBdz13_T_m,dBdz12_T_m,delta_dBdz_T_m',comments='')
fig,axs=plt.subplots(3,1,sharex=True,figsize=(11,10));fig.subplots_adjust(left=.13,right=.96,bottom=.12,top=.92,hspace=.15);scanrows=[];invalid=set()
for label,P,color,m in datasets:
    s=json.loads((P/'ROI_height_scan.json').read_text());rr=s['rows'];zz=[r['z_mm'] for r in rr]
    def vals(k):return [r[k] if r['ROI_entirely_air_at_quadrature'] else np.nan for r in rr]
    invalid.update(r['z_mm'] for r in rr if not r['ROI_entirely_air_at_quadrature'])
    axs[0].plot(zz,vals('mean_mT'),color=color,label=f'中央厚{label}')
    for ax,unit in zip(axs[1:],['ppm','mT']):
        ax.plot(zz,vals('residual_RMS_'+unit),color=color,label=f'{label} 傾斜除去後');ax.plot(zz,vals('total_RMS_'+unit),color=color,ls='--',label=f'{label} 除去前')
    scanrows += [dict(yoke_thickness_mm=int(label.split()[0]),**{k:r[k] for k in ['z_mm','status','mean_mT','gx_T_m','gz_T_m','residual_RMS_ppm','total_RMS_ppm','weighted_RMS_ppm','residual_RMS_mT','total_RMS_mT']}) for r in rr]
for ax in axs:
    ax.set_xlim(10,40);ax.axvline(25,color='#cc4488',ls=':',lw=1);ax.grid(alpha=.2);ax.legend(fontsize=8,ncol=2)
    for z in invalid:ax.axvspan(max(10,z-.5),min(40,z+.5),color='#aaa',alpha=.12,hatch='///')
axs[0].set_ylabel('ROI平均 |B| [mT]');axs[1].set(ylabel='ROI RMS [ppm]（対数）',yscale='log');axs[2].set(ylabel='ROI RMS [mT]（対数）',yscale='log',xlabel='ROI中心 z [mm]（中央ヨーク上面＝0）')
fig.suptitle('固定磁石：ヨーク13→12 mm／ROI高さ走査',fontsize=14,y=.97)
fig.text(.13,.035,'15×3 mm楕円を1 mm刻みで移動し、各高さで平均・一次平面を再計算。再最適化なし。\n斜線部の磁石交差ROIは無効。ppmは各ROI平均で規格化。除去前も定数平均は差し引く。',fontsize=9)
fig.savefig(O/'yoke13_to12_height_scan.png',dpi=185);plt.close(fig)
with (O/'height_scan_comparison.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(scanrows[0]));w.writeheader();w.writerows(scanrows)
print(json.dumps({'rows':rows,'effect_precision_checks':error},indent=2))
