"""Scientific figures from completed fixed-design fields; no FEM."""
from pathlib import Path
import json,csv,math
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm,Normalize
from matplotlib.patches import Polygon,Ellipse,Rectangle
from matplotlib.font_manager import FontProperties
R=Path(__file__).resolve().parent;O=R/'figures';O.mkdir(exist_ok=True)
plt.rcParams['font.family']=FontProperties(fname='C:/Windows/Fonts/meiryo.ttc').get_name();plt.rcParams['axes.unicode_minus']=False
cfg=json.loads((R/'config/case3d.json').read_text());geometry=json.loads((R/'validation/geometry_fixed_design.json').read_text())
sources=[(13.,R/'baseline13','#175b9a'),(12.,R/'baseline12','#35a16b'),(10.5,R,'#d55b25')];metrics={};summaries={};rows=[];differences=[]
for t,P,color in sources:
 s=json.loads((P/'output/summary3d.json').read_text());m=dict(s['cases']['p4']);m['thickness_mm']=t;m['gradient_norm_T_m']=math.hypot(m['gx_T_m'],m['gz_T_m'])
 for k in ['residual','slope','total','weighted']:m[k+'_RMS_mT']=m['mean_mT']*m[k+'_RMS_ppm']*1e-6
 metrics[str(t)]=m;summaries[str(t)]=s;rows.append(m)
new=metrics['10.5']
keys=['center_mT','mean_mT','gx_T_m','gz_T_m','gradient_norm_T_m','residual_RMS_ppm','total_RMS_ppm','weighted_RMS_ppm','residual_RMS_mT','total_RMS_mT','weighted_RMS_mT']
for t in [13.,12.]:
 old=metrics[str(t)]
 for k in keys:differences.append({'baseline_thickness_mm':t,'metric':k,'baseline':old[k],'thin10p5':new[k],'difference':new[k]-old[k],'relative_percent':100*(new[k]-old[k])/old[k] if abs(old[k])>1e-3 else None})
validation={}
s=summaries['10.5']['cases']
for k in ['mean_mT','center_mT','residual_RMS_ppm','total_RMS_ppm','weighted_RMS_ppm','gz_T_m']:
 validation[k]={'p4_thin_mesh_refinement_difference':s['p4'][k]-s['coarse_p4'][k],'p3_to_p4_same_coarse_mesh_difference':s['coarse_p4'][k]-s['base'][k],'p3_outer_boundary_difference':s['outer'][k]-s['base'][k]}
summary={'fixed_design':True,'reoptimization':False,'metrics':metrics,'differences':differences,'mesh_and_boundary_sensitivity':validation,'geometry':geometry,'scope':'Only bottom face thickness changed. All magnet vertices/Br unchanged. No3D mean floor. Thin case does not satisfy old3mm optimization guard; that guard remains unchanged for future optimization.'}
(O/'comparison.json').write_text(json.dumps(summary,indent=2))
for name,rs in [('comparison_metrics.csv',rows),('comparison_differences.csv',differences)]:
 with (O/name).open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
a=np.load(R/'output/field3d_plot.npz');x,z,B=a['x_mm'],a['z_mm'],a['B_T']
fig,ax=plt.subplots(figsize=(13,8.5));fig.subplots_adjust(left=.07,right=.89,bottom=.13,top=.80)
im=ax.pcolormesh(x,z,np.linalg.norm(B,axis=2)*1000,shading='auto',cmap='turbo',norm=LogNorm(1,3000),rasterized=True)
ax.streamplot(x,z,B[...,0],B[...,2],color=(1,1,1,.8),linewidth=.36,density=3.4,arrowsize=.45)
for solid in cfg['layout']['solids']:
 p=np.array(solid['vertices_mm']);name=solid['name'];ax.add_patch(Polygon(p,closed=True,fill=False,ec='#151d29',lw=1.1,zorder=5))
 if name in cfg['magnets']:
  c=p.mean(0);v=np.array(cfg['magnets'][name]['Br_xyz_T'])[[0,2]];v/=np.linalg.norm(v);length=2 if 'inner' in name else 6
  ax.annotate('',xy=c+v*length/2,xytext=c-v*length/2,arrowprops=dict(arrowstyle='-|>',color='black',lw=1.3,mutation_scale=13),zorder=6)
ax.add_patch(Ellipse((0,25),15,3,fill=False,ec='#ff4fa6',lw=1.9,zorder=7));ax.axhline(0,color='white',ls=':',lw=.6)
ax.set(xlabel='x [mm]',ylabel='z [mm]（中央ヨーク上面＝0）',xlim=(-47,47),ylim=(-16,55),aspect='equal')
cb=fig.colorbar(im,ax=ax,pad=.025,fraction=.034);cb.set_label('|B| [mT]・対数色軸');ticks=[1,3,10,30,100,300,1000,3000];cb.set_ticks(ticks);cb.set_ticklabels([str(t) for t in ticks])
fig.suptitle('ヨーク中央厚10.5 mm・外端残厚0.5 mm：固定磁石3D比較',fontsize=16,y=.975)
fig.text(.08,.922,f"中心 {new['center_mT']:.6f} mT ／ ROI平均 {new['mean_mT']:.6f} mT\n一次傾斜 gx={new['gx_T_m']:.3g}, gz={new['gz_T_m']:.6f} T/m ｜ 傾斜除去後 {new['residual_RMS_ppm']:.2f} ／ 前 {new['total_RMS_ppm']:.2f} ppm\n重み付きRMS λ=.4：{new['weighted_RMS_ppm']:.2f} ppm ｜ 全磁石の位置・body角・磁化固定",fontsize=10.6,va='top')
fig.text(.08,.044,'奥行60 mm・中央断面y=0・ROI中心z25 mm／15×3 mm楕円。底面だけ−12→−10.5 mm。\n今回限りの薄肉比較。再最適化なし。将来の最適化ガード「外端残厚3 mm以上」は変更していません。',fontsize=9.3)
fig.savefig(O/'yoke10p5_fixed60_field_streamlines.png',dpi=185);plt.close(fig)
fig,axs=plt.subplots(2,1,sharex=True,figsize=(11,8.6));fig.subplots_adjust(left=.11,right=.96,bottom=.14,top=.91,hspace=.15);axis_arrays={}
for t,P,color in sources:
 a=np.load(P/'output/axis_3d.npz');zz=a['z_mm'];b=np.linalg.norm(a['B_T'],axis=1)*1000;der=a['derivatives_T_m'][2];axis_arrays[str(t)]=(zz,b,der)
 axs[0].plot(zz,b,color=color,label=f'厚{t:g} mm');axs[1].plot(zz,der,color=color,label=f'厚{t:g} mm')
 band=(zz>=23.5)&(zz<=26.5);m=metrics[str(t)]
 axs[0].plot(zz[band],m['mean_mT']+m['gz_T_m']*(zz[band]-25),color=color,ls='--',lw=1.3)
 axs[1].hlines(m['gz_T_m'],23.5,26.5,color=color,ls='--',lw=1.5)
for i,ax in enumerate(axs):
 ax.axvspan(23.5,26.5,color='#ee8dc6',alpha=.18);ax.axvline(25,color='#cc4488',ls=':',lw=1);ax.grid(alpha=.2);ax.legend(fontsize=8,ncol=3)
 ia=ax.inset_axes([.48,.24,.47,.44])
 for t,P,color in sources:
  zz,b,d=axis_arrays[str(t)];mask=(zz>=22)&(zz<=28);ia.plot(zz[mask],(b if i==0 else d)[mask],color=color,lw=1.1)
 ia.axvspan(23.5,26.5,color='#ee8dc6',alpha=.18);ia.grid(alpha=.2);ia.set_xlim(22,28);ia.tick_params(labelsize=7);ia.set_title('ROI付近拡大（主軸と同単位）',fontsize=7.5)
axs[0].set_ylabel('|B| [mT]');axs[1].set(xlabel='z [mm]（中央ヨーク上面＝0）',ylabel='符号付き d|B|/dz [T/m]',xlim=(10,40))
fig.suptitle('固定磁石：ヨーク厚13・12・10.5 mm／中心軸 x=y=0',fontsize=14,y=.97)
fig.text(.11,.028,'実線：中心軸局所微分（中心差分h=0.1 mm）。破線：ROI面積重み付き一次フィット。\n両者は異なる量。z約11.4 mm付近の微分は差分間隔に依存します。比較値・間隔感度はCSV/JSONに保存。',fontsize=8.8)
fig.savefig(O/'yoke_thickness_axis_comparison.png',dpi=185);plt.close(fig)
zz=axis_arrays['13.0'][0];cols=[zz];headers=['z_mm']
for t,P,color in sources:
 z,b,d=axis_arrays[str(t)];assert np.array_equal(z,zz);cols.extend([b,d]);headers.extend([f'B_t{t:g}_mT',f'dBdz_t{t:g}_T_m'])
np.savetxt(O/'axis_comparison.csv',np.column_stack(cols),delimiter=',',header=','.join(headers),comments='')
fig,axs=plt.subplots(3,1,sharex=True,figsize=(11,10));fig.subplots_adjust(left=.13,right=.96,bottom=.12,top=.92,hspace=.15);scanrows=[];invalid=set()
for t,P,color in sources:
 rr=json.loads((P/'output/ROI_height_scan.json').read_text())['rows'];zz=[r['z_mm'] for r in rr]
 def vals(k):return [r[k] if r['ROI_entirely_air_at_quadrature'] else np.nan for r in rr]
 invalid.update(r['z_mm'] for r in rr if not r['ROI_entirely_air_at_quadrature']);axs[0].plot(zz,vals('mean_mT'),color=color,label=f'厚{t:g} mm')
 for ax,unit in zip(axs[1:],['ppm','mT']):
  ax.plot(zz,vals('residual_RMS_'+unit),color=color,label=f'{t:g} mm 除去後');ax.plot(zz,vals('total_RMS_'+unit),color=color,ls='--',label=f'{t:g} mm 除去前')
 scanrows += [dict(yoke_thickness_mm=t,**{k:r[k] for k in ['z_mm','status','mean_mT','gx_T_m','gz_T_m','residual_RMS_ppm','total_RMS_ppm','weighted_RMS_ppm','residual_RMS_mT','total_RMS_mT']}) for r in rr]
for ax in axs:
 ax.set_xlim(10,40);ax.axvline(25,color='#cc4488',ls=':',lw=1);ax.grid(alpha=.2);ax.legend(fontsize=7.5,ncol=3)
 for z in invalid:ax.axvspan(max(10,z-.5),min(40,z+.5),color='#aaa',alpha=.12,hatch='///')
axs[0].set_ylabel('ROI平均 |B| [mT]');axs[1].set(ylabel='ROI RMS [ppm]（対数）',yscale='log');axs[2].set(ylabel='ROI RMS [mT]（対数）',yscale='log',xlabel='ROI中心 z [mm]（中央ヨーク上面＝0）')
fig.suptitle('固定磁石：ヨーク厚13・12・10.5 mm／ROI高さ走査',fontsize=14,y=.97)
fig.text(.13,.035,'15×3 mm楕円を1 mm刻みで移動し、平均・一次平面を各高さで再計算。再最適化なし。\n斜線部の磁石交差ROIは無効。ppmは各ROI平均で規格化。除去前でも定数平均は差し引く。',fontsize=9)
fig.savefig(O/'yoke_thickness_height_scan.png',dpi=185);plt.close(fig)
with (O/'height_scan_comparison.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(scanrows[0]));w.writeheader();w.writerows(scanrows)
diagnostics={label:json.loads((R/f'output/diagnostics/{label}/summary.json').read_text()) for label in ['yoke13','yoke12','yoke10p5_coarse','yoke10p5_fine']}
(O/'yoke_diagnostics.json').write_text(json.dumps(diagnostics,indent=2));d=diagnostics['yoke10p5_fine'];a=np.load(R/'output/diagnostics/yoke10p5_fine/central_yoke_map.npz');x,z,b,poly=a['x_mm'],a['z_mm'],a['Bnorm_T'],a['steel_polygon_mm']
fig=plt.figure(figsize=(12,8.4));gs=fig.add_gridspec(2,2,height_ratios=[1,1.25],left=.08,right=.86,bottom=.13,top=.83,hspace=.40,wspace=.22)
ax0=fig.add_subplot(gs[0,:]);axl=fig.add_subplot(gs[1,0]);axr=fig.add_subplot(gs[1,1]);upper=max(2.,float(np.nanpercentile(b,99.9)));norm=Normalize(0,upper)
for ax in [ax0,axl,axr]:
 im=ax.pcolormesh(x,z,b,shading='auto',cmap='turbo',norm=norm,rasterized=True);ax.add_patch(Polygon(poly,fill=False,ec='k',lw=.8));ax.set(xlabel='x [mm]',ylabel='z [mm]');ax.grid(alpha=.1)
ax0.set(xlim=(-40,40),ylim=(-10.6,.1),aspect='equal',title='ヨーク中央断面 y=0（磁石・空気は非表示）')
axl.set(xlim=(-40,-37),ylim=(-10.6,-8.1),aspect='equal',title='左端薄肉部');axr.set(xlim=(37,40),ylim=(-10.6,-8.1),aspect='equal',title='右端薄肉部')
for ax in [axl,axr]:
 if np.nanmax(b)>1.91:ax.contour(x,z,b,levels=[1.91],colors=['magenta'],linewidths=.6)
cb=fig.colorbar(im,cax=fig.add_axes([.89,.18,.025,.61]),extend='max');cb.set_label('|B| [T]（上端超過は飽和色）')
fig.suptitle('中央厚10.5 mm・外端0.5 mm：ヨーク磁束密度と薄肉部',fontsize=15,y=.97)
v=d['volume_statistics'];e=d['thin_region_volume_statistics']
fig.text(.08,.91,f"体積加重平均 {v['weighted_mean_B_T']:.4f} T ／ P95 {v['percentiles_B_T']['p95']:.4f} T ／ P99 {v['percentiles_B_T']['p99']:.4f} T\n1.91 T超：全ヨーク {100*v['fraction_above']['1.91']:.4f}% ／ 薄肉端部(|x|≥38 mm) {100*e['fraction_above']['1.91']:.4f}%",fontsize=10.5,va='top')
fig.text(.08,.035,'統計は3D体積加重サンプル、図は中央断面。角の最大値はメッシュ依存であり、飽和判定の単独根拠にはしない。\n1.91 TはB–H入力表の上端。硬い飽和上限ではなく、それを超える点では既存外挿モデルを使用。',fontsize=9)
fig.savefig(O/'yoke10p5_steel_distribution.png',dpi=185);plt.close(fig)
print(json.dumps({'metrics':metrics,'differences':differences,'mesh_sensitivity':validation,'diagnostics':{k:{'volume':v['volume_statistics'],'thin':v['thin_region_volume_statistics']} for k,v in diagnostics.items()}},indent=2))
