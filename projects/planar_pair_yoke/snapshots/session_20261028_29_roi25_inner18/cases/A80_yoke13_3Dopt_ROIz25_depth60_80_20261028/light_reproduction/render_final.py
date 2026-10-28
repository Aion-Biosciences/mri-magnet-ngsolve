"""Scientific plots from finalized saved outputs only; no FEM evaluation."""
from pathlib import Path
import json,csv,math,sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.patches import Polygon,Ellipse
from matplotlib.font_manager import FontProperties
R=Path(__file__).resolve().parent;O=R/'output';O.mkdir(exist_ok=True)
plt.rcParams['font.family']=FontProperties(fname='C:/Windows/Fonts/meiryo.ttc').get_name()
plt.rcParams['axes.unicode_minus']=False
comparison=[];parameters=[];summaries={}
axisfig,axs=plt.subplots(2,1,sharex=True,figsize=(11,8.6));axisfig.subplots_adjust(left=.11,right=.96,bottom=.16,top=.90,hspace=.14)
scanfig,sxs=plt.subplots(3,1,sharex=True,figsize=(11,10.5));scanfig.subplots_adjust(left=.13,right=.96,bottom=.13,top=.91,hspace=.14)
invalid_heights=set()
requested_depths=[int(v) for v in sys.argv[1:]] or [60]
for depth,color in [(60,'#175b9a'),(80,'#d55b25')]:
 if depth not in requested_depths:continue
 D=R/f'depth{depth}';V=D/'final_checks'
 cfg=json.loads((V/'config/case3d.json').read_text());s=json.loads((V/'output/summary3d.json').read_text());m=s['cases']['p4']
 initial=json.loads((D/'results/initial.json').read_text());selected=json.loads((D/'results/selected_candidate.json').read_text());opt=json.loads((D/'results/optimization_result.json').read_text())
 assert cfg['ROI']['center_mm']==[0.,25.] and cfg['mean_field_lower_bound_T'] is None
 a=np.load(V/'output/field3d_plot.npz');x,z,B=a['x_mm'],a['z_mm'],a['B_T'];mag=np.linalg.norm(B,axis=2)*1000
 fig,ax=plt.subplots(figsize=(13,8.5));fig.subplots_adjust(left=.07,right=.89,bottom=.12,top=.80)
 img=ax.pcolormesh(x,z,mag,shading='auto',cmap='turbo',norm=LogNorm(1,3000),rasterized=True)
 ax.streamplot(x,z,B[...,0],B[...,2],color=(1,1,1,.8),linewidth=.36,density=3.4,arrowsize=.45)
 for solid in cfg['layout']['solids']:
  name=solid['name'];p=np.array(solid['vertices_mm']);ax.add_patch(Polygon(p,closed=True,fill=False,ec='#151d29',lw=1.1,zorder=5))
  if name in cfg['magnets']:
   center=p.mean(0);br=np.array(cfg['magnets'][name]['Br_xyz_T']);vec=br[[0,2]];vec/=np.linalg.norm(vec);length=2 if 'inner' in name else 6
   ax.annotate('',xy=center+vec*length/2,xytext=center-vec*length/2,arrowprops=dict(arrowstyle='-|>',color='black',lw=1.3,mutation_scale=13),zorder=6)
   parameters.append({'depth_mm':depth,'magnet':name,'center_x_mm':center[0],'center_z_mm':center[1],
    'angle_from_plus_x_deg':math.degrees(math.atan2(br[2],br[0])),'fixed_strength':1.,'Br_x_T':br[0],'Br_y_T':br[1],'Br_z_T':br[2],'outer_angle_deg':selected['angles4_deg'][3]})
 ax.add_patch(Ellipse((0,25),15,3,fill=False,ec='#ff4fa6',lw=1.9,zorder=7));ax.axhline(0,color='white',ls=':',lw=.6)
 ax.set(xlabel='x [mm]',ylabel='z [mm]（中央ヨーク上面＝0）',xlim=(-47,47),ylim=(-16,55),aspect='equal')
 cb=fig.colorbar(img,ax=ax,pad=.025,fraction=.034);cb.set_label('|B| [mT]・対数色軸');ticks=[1,3,10,30,100,300,1000,3000];cb.set_ticks(ticks);cb.set_ticklabels([str(t) for t in ticks])
 fig.suptitle(f'ROI中心z25 mm・奥行き{depth} mm：独立3D局所最適化',fontsize=16,y=.975)
 subtitle=f"中心 {m['center_mT']:.6f} mT ／ ROI平均 {m['mean_mT']:.6f} mT（3Dに50 mT下限なし）\n"
 subtitle+=f"一次傾斜 gx={m['gx_T_m']:.3g}, gz={m['gz_T_m']:.6f} T/m ｜ 傾斜除去後 {m['residual_RMS_ppm']:.2f} ／ 前 {m['total_RMS_ppm']:.2f} ppm\n"
 subtitle+=f"目的RMS（λ=.4）{initial['weighted_RMS_ppm']:.2f} → {m['weighted_RMS_ppm']:.2f} ppm ｜ 外角 {selected['angles4_deg'][3]:.6f}°"
 fig.text(.08,.922,subtitle,fontsize=10.6,va='top')
 fig.text(.08,.044,'ROI：中央断面y=0の15×3 mm楕円。白線は断面内(Bx,Bz)方向。表示色域1〜3000 mT。\nヨーク中央厚13 mm・全磁石強度1。局所解／実用終了であり、大域最適や厳密KKTの証明ではない。',fontsize=9.3)
 fig.savefig(O/f'ROI25_depth{depth}_field_streamlines.png',dpi=185);plt.close(fig)
 a=np.load(V/'output/axis_3d.npz');zz=a['z_mm'];assert np.isclose(zz[0],10) and np.isclose(zz[-1],40)
 axs[0].plot(zz,np.linalg.norm(a['B_T'],axis=1)*1000,color=color,lw=1.8,label=f'奥行き{depth} mm：中心軸 |B|')
 axs[1].plot(zz,a['derivatives_T_m'][2],color=color,lw=1.8,label=f'奥行き{depth} mm：局所 d|B|/dz')
 inside=(zz>=23.5)&(zz<=26.5)
 axs[0].plot(zz[inside],m['mean_mT']+m['gz_T_m']*(zz[inside]-25),color=color,ls='--',lw=1.5,label=f'{depth} mm：ROI一次フィット')
 axs[1].hlines(m['gz_T_m'],23.5,26.5,color=color,ls='--',lw=2,label=f'{depth} mm：ROI gz={m["gz_T_m"]:.4f}')
 # Keep the full requested z range and expose the small ROI-scale changes.
 for k,ax in enumerate(axs):
  ia=ax.inset_axes([.48,.22 if k else .28,.47,.46]);bandzoom=(zz>=22)&(zz<=28)
  y=(np.linalg.norm(a['B_T'],axis=1)*1000 if k==0 else a['derivatives_T_m'][2])
  ia.plot(zz[bandzoom],y[bandzoom],color=color,lw=1.25)
  if k==0:ia.plot(zz[inside],m['mean_mT']+m['gz_T_m']*(zz[inside]-25),color=color,ls='--',lw=1.1)
  else:ia.hlines(m['gz_T_m'],23.5,26.5,color=color,ls='--',lw=1.2)
  ia.axvspan(23.5,26.5,color='#ee8dc6',alpha=.18);ia.axvline(25,color='#cc4488',ls=':',lw=.8)
  ia.set_xlim(22,28);ia.grid(alpha=.2);ia.tick_params(labelsize=7);ia.set_title('ROI付近（22～28 mm、単位は主軸と同じ）',fontsize=7.5)
 axs[1].fill_between(zz,np.min(a['derivatives_T_m'][1:],axis=0),np.max(a['derivatives_T_m'][1:],axis=0),color=color,alpha=.18,label='差分幅0.05～0.2 mmの範囲')
 scan=json.loads((V/'output/ROI_height_scan.json').read_text());rr=scan['rows'];zz=np.array([r['z_mm'] for r in rr])
 assert zz.tolist()==list(range(10,41))
 invalid_heights.update(r['z_mm'] for r in rr if not r['ROI_entirely_air_at_quadrature'])
 def vals(key):return [r[key] if r['ROI_entirely_air_at_quadrature'] else np.nan for r in rr]
 sxs[0].plot(zz,vals('mean_mT'),color=color,label=f'奥行き{depth} mm')
 for ax,unit in zip(sxs[1:],['ppm','mT']):
  ax.plot(zz,vals('residual_RMS_'+unit),color=color,label=f'{depth} mm 傾斜除去後')
  ax.plot(zz,vals('total_RMS_'+unit),color=color,ls='--',label=f'{depth} mm 除去前')
 row={'depth_mm':depth,'ROI_center_z_mm':25,'initial_mean_mT':initial['mean_mT'],'final_mean_mT':m['mean_mT'],
  'initial_weighted_RMS_ppm':initial['weighted_RMS_ppm'],'final_weighted_RMS_ppm':m['weighted_RMS_ppm'],
  'final_center_mT':m['center_mT'],'final_residual_RMS_ppm':m['residual_RMS_ppm'],'final_total_RMS_ppm':m['total_RMS_ppm'],
  'final_gx_T_m':m['gx_T_m'],'final_gz_T_m':m['gz_T_m'],'outer_angle_deg':selected['angles4_deg'][3],
  'cold_reproduction_RMS_difference_ppm':m['weighted_RMS_ppm']-selected['weighted_RMS_ppm'],
  'strict_KKT_certified':False,'termination':opt['termination']['reason']}
 row.update(initial_residual_RMS_mT=initial['mean_mT']*initial['residual_RMS_ppm']*1e-6,final_residual_RMS_mT=m['mean_mT']*m['residual_RMS_ppm']*1e-6,initial_total_RMS_mT=initial['mean_mT']*initial['total_RMS_ppm']*1e-6,final_total_RMS_mT=m['mean_mT']*m['total_RMS_ppm']*1e-6,mean_ratio_final_initial=m['mean_mT']/initial['mean_mT'])
 comparison.append(row);summaries[str(depth)]=s
for ax in axs:
 ax.axvspan(23.5,26.5,color='#ee8dc6',alpha=.18);ax.axvline(25,color='#cc4488',ls=':',lw=1);ax.grid(alpha=.25);ax.legend(fontsize=8.5)
axs[0].set_ylabel('|B| [mT]');axs[1].set(xlabel='z [mm]（中央ヨーク上面＝0）',ylabel='符号付き d|B|/dz [T/m]',xlim=(10,40))
axisfig.suptitle('ROI中心z25 mm：60 mm最終候補・中心軸 x=y=0',fontsize=14.5,y=.97)
axisfig.text(.11,.025,'局所微分：中心差分h=0.1 mm。破線：中央断面ROIの面積重み付き一次フィット。\n両者は異なる量。80 mm探索は途中終了。ROI帯23.5～26.5 mm。\nz≈11.4 mmでは差分幅依存が大きい（0.05対0.1 mm差：最大3.19 T/m）。ROI帯の最大差は0.000187 T/m。',fontsize=8.8)
axisfig.savefig(O/'ROI25_depth60_axis.png',dpi=185);plt.close(axisfig)
for ax in sxs:
 ax.axvline(25,color='#cc4488',ls=':',lw=1);ax.grid(alpha=.25);ax.set_xlim(10,40);ax.legend(fontsize=8.5,ncol=2)
 for h in sorted(invalid_heights):ax.axvspan(max(10,h-.5),min(40,h+.5),color='#aaaaaa',alpha=.12,hatch='///')
sxs[0].set_ylabel('ROI平均 |B| [mT]');sxs[1].set_yscale('log');sxs[2].set_yscale('log');sxs[1].set_ylabel('ROI RMS [ppm]（対数）');sxs[2].set(ylabel='ROI RMS [mT]（対数）',xlabel='ROI中心高さ z [mm]（中央ヨーク上面＝0）')
scanfig.suptitle('ROI高さ走査：15×3 mm楕円、1 mm刻み、各高さで一次フィットを再計算',fontsize=14,y=.97)
scanfig.text(.13,.035,'最適化した高さは25 mmのみ。斜線域はROIが磁石と交差するため無効・統計を非表示。\n断面の面積統計であり体積ROIではない。除去前後とも実際のROI平均を除き、ppmはその平均で規格化。',fontsize=9)
scanfig.savefig(O/'ROI25_depth60_height_scan.png',dpi=185);plt.close(scanfig)
(O/'comparison.json').write_text(json.dumps({'rows':comparison,'independent_validation':summaries,'invalid_scan_heights_mm':sorted(invalid_heights),'scope':'Depth60 final only. Depth80 user-stopped, not independently validated. Started from previous z35 depth-specific angles; only ROI height changed; no3D mean floor.'},indent=2))
for name,rows in [('comparison.csv',comparison),('final_magnet_parameters.csv',parameters)]:
 with (O/name).open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
print(json.dumps(comparison,indent=2))
