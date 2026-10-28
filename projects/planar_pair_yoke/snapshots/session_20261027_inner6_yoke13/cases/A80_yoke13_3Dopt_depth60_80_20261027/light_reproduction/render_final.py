from pathlib import Path
import json,math,csv
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
import render_style
R=Path(__file__).resolve().parent;render_style.R=R
plt.rcParams['font.family']=FontProperties(fname='C:/Windows/Fonts/meiryo.ttc').get_name();plt.rcParams['axes.unicode_minus']=False
rows=[];summaries={};parameters=[]
fig,axs=plt.subplots(2,1,sharex=True,figsize=(11,8.5));fig.subplots_adjust(left=.11,right=.96,bottom=.17,top=.89,hspace=.12)
fig2,bxs=plt.subplots(3,1,sharex=True,figsize=(11,10.5));fig2.subplots_adjust(left=.13,right=.96,bottom=.13,top=.91,hspace=.12)
for depth,color in [(60,'#175b9a'),(80,'#d55b25')]:
 V=R/f'depth{depth}/final_checks';cfg=json.loads((V/'config/case3d.json').read_text());s=json.loads((V/'output/summary3d.json').read_text());m=s['cases']['p4'];summaries[str(depth)]=s
 selected=json.loads((R/f'depth{depth}/results/selected_candidate.json').read_text());initial=json.loads((R/f'depth{depth}/results/initial.json').read_text())
 def angle(name):
  v=cfg['magnets'][name]['Br_xyz_T'];return math.degrees(math.atan2(v[2],v[0]))
 for solid in cfg['layout']['solids']:
  name=solid['name']
  if name not in cfg['magnets']:continue
  verts=np.array(solid['vertices_mm']);center=verts.mean(axis=0);br=np.array(cfg['magnets'][name]['Br_xyz_T'])
  parameters.append({'depth_mm':depth,'magnet':name,'center_x_mm':center[0],'center_z_mm':center[1],'magnetization_angle_from_plus_x_deg':angle(name),'strength_scale_fixed':1.,'Br_x_T':br[0],'Br_y_T':br[1],'Br_z_T':br[2],'Br_norm_T':float(np.linalg.norm(br)),'outer_angle_deg':selected['angles4_deg'][3]})
 meta={'layout':cfg['layout'],'angles_deg':[angle('mag_inner_'+str(i)) for i in range(6)],'main_angles_deg':[angle('mag_left'),angle('mag_right')]}
 subtitle=f"中心 {m['center_mT']:.6f} mT ／ ROI平均 {m['mean_mT']:.6f} mT（3Dには50 mT制約なし）\n一次傾斜 gx={m['gx_T_m']:.3g}, gz={m['gz_T_m']:.6f} T/m ｜ 傾斜除去後 {m['residual_RMS_ppm']:.2f} ／ 前 {m['total_RMS_ppm']:.2f} ppm\n目的RMS（λ=.4）{initial['weighted_RMS_ppm']:.2f} → {m['weighted_RMS_ppm']:.2f} ppm ｜ 外角 {selected['angles4_deg'][3]:.6f}°"
 render_style.diagram(np.load(V/'output/field3d_plot.npz'),meta,f'optimized3d_depth{depth}_streamlines.png',f'奥行き{depth} mmの独立3D局所改善解：中央断面 y＝0',subtitle)
 a=np.load(V/'output/axis_3d.npz');z=a['z_mm'];b=np.linalg.norm(a['B_T'],axis=1)*1000
 initial_axis=np.load(R/f'baseline/depth{depth}_axis.npz')
 for ax,y0,y1 in zip(axs,[np.linalg.norm(initial_axis['B_T'],axis=1)*1000,initial_axis['derivatives_T_m'][2]],[b,a['derivatives_T_m'][2]]):
  ax.plot(z,y0,color=color,ls='--',lw=1.3,alpha=.7,label=f'{depth} mm：2D設計の3D評価')
  ax.plot(z,y1,color=color,lw=1.8,label=f'{depth} mm：3D改善後')
 roi=(z>=33.5)&(z<=36.5);axs[0].plot(z[roi],m['mean_mT']+m['gz_T_m']*(z[roi]-35),color=color,ls=':',lw=2)
 axs[1].hlines(m['gz_T_m'],33.5,36.5,color=color,ls=':',lw=2)
 scan=json.loads((V/'output/ROI_height_scan.json').read_text());sr=scan['rows'];zz=[r['z_mm'] for r in sr]
 bxs[0].plot(zz,[r['mean_mT'] for r in sr],color=color,label=f'奥行き{depth} mm独立改善解')
 for ax,unit in zip(bxs[1:],['ppm','mT']):
  ax.plot(zz,[r['residual_RMS_'+unit] for r in sr],color=color,label=f'{depth} mm 傾斜除去後')
  ax.plot(zz,[r['total_RMS_'+unit] for r in sr],color=color,ls='--',label=f'{depth} mm 除去前')
 rows.append({'depth_mm':depth,'initial_mean_mT':initial['mean_mT'],'final_mean_mT':m['mean_mT'],'initial_weighted_RMS_ppm':initial['weighted_RMS_ppm'],'final_weighted_RMS_ppm':m['weighted_RMS_ppm'],'final_center_mT':m['center_mT'],'final_residual_RMS_ppm':m['residual_RMS_ppm'],'final_total_RMS_ppm':m['total_RMS_ppm'],'final_gx_T_m':m['gx_T_m'],'final_gz_T_m':m['gz_T_m'],'outer_angle_deg':selected['angles4_deg'][3],'cold_reproduction_weighted_difference_ppm':m['weighted_RMS_ppm']-selected['weighted_RMS_ppm']})
for a in axs:
 a.axvspan(33.5,36.5,color='#ee8dc6',alpha=.18);a.axvline(35,color='#cc4488',ls=':',lw=1);a.grid(alpha=.25);a.legend(fontsize=9)
axs[0].set_ylabel('|B| [mT]');axs[1].set(xlabel='z [mm]（中央ヨーク上面＝0）',ylabel='符号付き d|B|/dz [T/m]',xlim=(20,50))
fig.suptitle('60/80 mm別の3D改善前後：中心軸 x＝y＝0',fontsize=15,y=.97)
fig.text(.11,.035,'破線：共通の2D設計を3D評価。実線：各奥行きで独立に改善した設計。\n局所微分は中央差分h=.1 mm。ROI帯の点線は面積重み付き一次フィットで、局所微分とは別の量。',fontsize=9)
fig.savefig(R/'output/optimized3d_axis_comparison.png',dpi=185);plt.close(fig)
for a in bxs:a.axvline(35,color='#cc4488',ls=':',lw=1);a.grid(alpha=.25);a.set_xlim(20,50);a.legend(fontsize=8.5,ncol=2)
bxs[0].set_ylabel('ROI平均 |B| [mT]');bxs[1].set_ylabel('ROI RMS [ppm]');bxs[2].set(ylabel='ROI RMS [mT]',xlabel='ROI中心高さ z [mm]（中央ヨーク上面＝0）')
fig2.suptitle('各3D改善解のROI高さ走査：15×3 mm楕円、1 mm刻み',fontsize=15,y=.97)
fig2.text(.13,.035,'設計を最適化した高さは35 mmのみ。高さごとに平均と一次平面を再計算。\n両線は各奥行きの別設計。3D ROIは中央断面y＝0であり体積ROIではない。p3/p4感度はJSONに保存。',fontsize=9)
fig2.savefig(R/'output/optimized3d_ROI_height_scan.png',dpi=185);plt.close(fig2)
(R/'output/comparison.json').write_text(json.dumps({'rows':rows,'note':'2D source optimization usedmean>=50mT, whereas user authorized3D optimization withoutthatfloor. Design differences reflect finite-depth physics and differentmean constraints; no global-optimum proof.','independent_validation':summaries},indent=2))
with (R/'output/comparison.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
with (R/'output/final_magnet_parameters.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(parameters[0]));w.writeheader();w.writerows(parameters)
print(json.dumps(rows,indent=2))
