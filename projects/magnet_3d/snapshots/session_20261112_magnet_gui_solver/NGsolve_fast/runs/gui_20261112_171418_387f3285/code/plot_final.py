"""Validated saved samples: field map and axis/height comparison, without FEM."""
from pathlib import Path
import json,math
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.patches import Polygon,Ellipse
R=Path(__file__).resolve().parents[1];O=R/'output';cfg=json.loads((O/'final_config.json').read_text(encoding='utf8'));m=json.loads((O/'final_metrics.json').read_text(encoding='utf8'));initial=json.loads((R/'baseline/fit_result.json').read_text(encoding='utf8'));v=json.loads((R/'results/final_validation.json').read_text(encoding='utf8'))
d=np.load(O/'final_central_plane_map.npz');x=d['x_mm'];z=d['z_mm'];B=d['B_T'];b=np.linalg.norm(B,axis=2)*1000
assert np.isfinite(B).all();center=b[np.argmin(abs(z-35)),np.argmin(abs(x))];assert abs(center-m['center_mT'])<1e-8
plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':['Yu Gothic','Meiryo','DejaVu Sans'],'font.size':11,'axes.unicode_minus':False})
fig=plt.figure(figsize=(11.4,10),layout='constrained');gs=fig.add_gridspec(2,1,height_ratios=[1,.17]);ax=fig.add_subplot(gs[0]);info=fig.add_subplot(gs[1]);info.axis('off')
im=ax.pcolormesh(x,z,b,cmap='turbo',norm=LogNorm(vmin=1,vmax=3000),shading='nearest',rasterized=True)
ax.streamplot(x,z,B[:,:,0],B[:,:,2],color='white',density=2.8,linewidth=.38,arrowsize=.48,integration_direction='both',maxlength=8)
for p in cfg['layout']['solids']:
 pts=np.asarray(p['vertices_mm']);n=p['name'];ax.add_patch(Polygon(pts,closed=True,fill=False,ec='#151515',lw=1.1,zorder=5))
 if n=='steel':continue
 c=pts.mean(axis=0);vec=np.asarray(cfg['magnets'][n]['Br_xyz_T'])[[0,2]];vec/=np.linalg.norm(vec);length=7 if n in ['mag_left','mag_right'] else 2.1
 ax.annotate('',xy=c+length/2*vec,xytext=c-length/2*vec,arrowprops=dict(arrowstyle='-|>',color='#141414',lw=1.35,mutation_scale=10),zorder=6)
ax.add_patch(Ellipse((0,35),15,3,fill=False,ec='#ff2dbb',lw=2.2,zorder=7));ax.annotate('ROI 15 × 3 mm\n中心 z = 35 mm',xy=(7.4,35),xytext=(19,39),color='#ffb7e8',weight='bold',arrowprops={'arrowstyle':'-','color':'#ff87cf'},zorder=8)
ax.axhline(0,color='black',ls=':',lw=.65,alpha=.6);ax.set(xlim=(-52,52),ylim=(-16,59),aspect='equal',xlabel='x [mm]',ylabel='z [mm] — 中央ヨーク上面 = 0')
ax.set_title('20 × 20 mm主磁石・内側18個：3D再最適化（奥行60 mm）\nROI平均 |B| ≥ 28 mT／中央断面 y = 0／独立次数5検証場',fontsize=14,pad=12)
cb=fig.colorbar(im,ax=ax,pad=.02,shrink=.9);cb.set_label('|B| [mT]（対数色軸、1–3000 mT）');cb.set_ticks([1,3,10,30,100,300,1000,3000]);cb.set_ticklabels(['1','3','10','30','100','300','1000','3000'])
text=(f"中心 |B| = {m['center_mT']:.6f} mT    ROI平均 |B| = {m['mean_mT']:.6f} mT\n"
 f"ROI一次フィット gx = {m['gx_T_m']:.6g}, gz = {m['gz_T_m']:.6g} T/m\n"
 f"傾斜除去後 RMS = {m['residual_RMS_ppm']:.2f} ppm    除去前 RMS = {m['total_RMS_ppm']:.2f} ppm\n"
 f"目的 RMS (λ = 0.4) = {m['weighted_RMS_ppm']:.2f} ppm    外角 = {cfg['outer_angle_deg']:.6f}°\n"
 f"最小間隙 = {m['minimum_gap_mm']:.6f} mm    外端残厚 = {cfg['geometry_guard']['outer_remaining_thickness_mm']:.6f} mm\n"
 "RMSはROI平均で規格化。矢印：磁化、白線：断面内(Bx,Bz)。実用終了であり大域最適・厳密KKT未認証。")
info.text(.02,.98,text,va='top',fontsize=11,linespacing=1.4);fig.savefig(O/'final_3D_depth60_mean28_Bmap.png',dpi=200);plt.close(fig)
a=np.genfromtxt(O/'final_axis.csv',delimiter=',',names=True);scan=np.genfromtxt(O/'final_ROI_height_scan.csv',delimiter=',',names=True)
fig,axs=plt.subplots(2,2,figsize=(12,8.5),layout='constrained');za=a['z_mm']
axs[0,0].plot(za,a['Bnorm_mT'],color='#165f9c',label='最終3D・中心軸 x=y=0')
base=R/'baseline/axis.csv'
if base.exists():
 ba=np.genfromtxt(base,delimiter=',',names=True);axs[0,0].plot(ba['z_mm'],ba['Bnorm_mT'],'--',color='#888888',label='初期3D')
axs[0,0].set(ylabel='|B| [mT]',title='中心軸の磁束密度');axs[0,0].legend(fontsize=9)
axs[0,1].plot(za,a['dBnorm_dz_h010_T_m'],label='中心軸局所微分（h=0.1 mm）');axs[0,1].axhline(m['gz_T_m'],ls='--',color='#b4456a',label='ROI全体の一次フィット gz');axs[0,1].set(ylabel='d|B|/dz [T/m]',title='符号付きz方向勾配');axs[0,1].legend(fontsize=9)
axs[1,0].plot(scan['ROI_center_z_mm'],scan['residual_RMS_ppm'],label='一次傾斜除去後');axs[1,0].plot(scan['ROI_center_z_mm'],scan['total_RMS_ppm'],label='一次傾斜除去前');axs[1,0].set(ylabel='RMS / ROI平均 [ppm]',title='ROIを移動したときの不均一度');axs[1,0].legend(fontsize=9)
axs[1,1].plot(scan['ROI_center_z_mm'],scan['mean_mT'],color='#24744d',label='各高さのROI平均 |B|');axs[1,1].axhline(28,color='#aa4444',ls='--',label='28 mT（制約はz35のみ）');axs[1,1].set(ylabel='ROI平均 |B| [mT]',title='同じ最終設計の高さ別平均磁場');axs[1,1].legend(fontsize=9)
invalid=scan['ROI_center_z_mm'][scan['valid_air_ROI']<.5]
if len(invalid):
 for ax in axs[1,:]:
  for zbad in invalid:ax.axvspan(zbad-.45,zbad+.45,color='gray',alpha=.12,hatch='//')
  ax.text(.02,.98,'灰色範囲：磁石に交差するROIは未評価',transform=ax.transAxes,va='top',fontsize=8)
for i,ax in enumerate(axs.flat):
 ax.set(xlim=(20,50),xlabel='z [mm]' if i<2 else 'ROI中心 z [mm]');ax.grid(alpha=.25)
 if i<2:ax.axvspan(33.5,36.5,color='#e86caa',alpha=.16)
 else:ax.axvline(35,color='#e86caa',ls=':',lw=1.5)
fig.suptitle('奥行60 mm・同じ最終設計の後処理（最適化したROI中心は z=35 mmのみ）',fontsize=14);fig.savefig(O/'final_axis_and_ROI_height.png',dpi=180);plt.close(fig)
(R/'validation/figure_checks.json').write_text(json.dumps(dict(map_center_error_mT=center-m['center_mT'],all_values_finite=True,range_mm=[20,50],field_map_range_mm=[-52,52,-16,59]),indent=2))
print('Saved final field map and axis/height figure')
