from pathlib import Path
import json,csv,math
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.patches import Polygon,Ellipse
from matplotlib.font_manager import FontProperties
R=Path(__file__).resolve().parent;O=R/'output'
m=json.loads((R/'results/initial_metrics.json').read_text());c=json.loads((R/'config/case.json').read_text());g=json.loads((R/'preview/geometry_config.json').read_text(encoding='utf8'))
assert m['initial_only'] and not m['optimization_performed'] and m['mean_field_lower_bound_T'] is None
a=np.load(O/'initial_field_map.npz');x,z,v=a['x_mm'],a['z_mm'],a['BxBz_T'];mag=np.linalg.norm(v,axis=-1)*1e3
plt.rcParams.update({'font.family':FontProperties(fname='C:/Windows/Fonts/meiryo.ttc').get_name(),'axes.unicode_minus':False})
fig,ax=plt.subplots(figsize=(13.2,9.3));fig.subplots_adjust(left=.075,right=.90,bottom=.18,top=.77)
im=ax.pcolormesh(x,z,mag,cmap='turbo',norm=LogNorm(1,3000),shading='auto',rasterized=True)
ax.streamplot(x[0,:],z[:,0],v[...,0],v[...,1],density=3.4,color=(1,1,1,.75),linewidth=.37,arrowsize=.45)
for s in g['solids']:
 p=np.array(s['vertices_mm']);ax.add_patch(Polygon(p,closed=True,fill=False,ec='#111c27',lw=1.15,zorder=5))
 if s['kind']!='steel':
  angle=math.radians(s['magnetization_direction_deg']);vv=np.array([math.cos(angle),math.sin(angle)]);center=p.mean(0);length=7 if s['kind']=='main' else (2.0 if s['side_mm']==5 else 1.2)
  ax.annotate('',xy=center+vv*length/2,xytext=center-vv*length/2,arrowprops={'arrowstyle':'-|>','color':'#101a24','lw':1.2,'mutation_scale':12},zorder=6)
ax.add_patch(Ellipse((0,40),15,3,fill=False,ec='#ff4ba0',lw=2,zorder=8));ax.plot(0,40,'+',color='#ff4ba0',ms=7,zorder=8)
ax.axhline(0,color='white',lw=.8,ls=':');ax.text(44,1.1,'ヨーク上面 z = 0',color='white',ha='right',fontsize=9)
ax.set(xlabel='x [mm]',ylabel='z [mm]（中央ヨーク上面基準）',xlim=(-48,48),ylim=(-12,52),aspect='equal')
cb=fig.colorbar(im,ax=ax,pad=.023,fraction=.035);cb.set_label('|B| [mT]（対数色軸）');cb.set_ticks([1,3,10,30,100,300,1000,3000]);cb.set_ticklabels(['1','3','10','30','100','300','1000','3000'])
fig.suptitle('20 × 20 mm主磁石・内側18個：1.5 mm下降後の初期磁場',fontsize=17,y=.975)
fig.text(.08,.930,'全内側：左向き・強度1 ／ 2D奥行無限 ／ 初期cold求解1回・未最適化・平均場下限未設定',fontsize=11.5)
fig.text(.08,.881,f"ROI中心 |B| = {m['center_Bmag_T']*1e3:.6f} mT　　ROI平均 |B| = {m['mean_B_T']*1e3:.6f} mT\nROI一次フィット gx = {m['gx_T_per_m']:.3g}、gz = {m['gz_T_per_m']:.6f} T/m　（中心の局所勾配とは別）",fontsize=11.5)
fig.text(.08,.815,f"傾斜除去後RMS {m['residual_RMS_ppm']:.2f} ppm（{m['residual_RMS_T']*1e3:.6f} mT） ／ 除去前 {m['RMS_ppm']:.2f} ppm（{m['RMS_T']*1e3:.6f} mT）\n参考：λ=.4 重み付きRMS {m['weighted_RMS_ppm']:.2f} ppm",fontsize=10.7)
fig.text(.08,.086,'ROI：全幅15 × 全高3 mmの楕円、中心z40 mm。RMSは面積重み付き平均 |B| で規格化。\n主磁石15°・ヨーク中央厚10 mm・N40／既存B–H則。内側の位置・形状は固定、磁化は全て初期値。',fontsize=10)
fig.text(.08,.038,f"p3／{m['ndof']:,} DOF　非線形相対残差 {m['state_solve']['final_relative_residual']:.3e}。今回は初期場のみで、メッシュ・外境界感度は未評価。",fontsize=9.7,color='#485565')
fig.savefig(O/'main20x20_inner18_down1p5_initial_field.png',dpi=190,facecolor='white');plt.close(fig)
row={'center_mT':m['center_Bmag_T']*1e3,'mean_mT':m['mean_B_T']*1e3,'gx_T_per_m':m['gx_T_per_m'],'gz_T_per_m':m['gz_T_per_m'],'gradient_norm_T_per_m':m['gradient_norm_T_per_m'],'residual_RMS_ppm':m['residual_RMS_ppm'],'total_RMS_ppm':m['RMS_ppm'],'weighted_RMS_lambda04_ppm':m['weighted_RMS_ppm'],'residual_RMS_mT':m['residual_RMS_T']*1e3,'total_RMS_mT':m['RMS_T']*1e3,'mean_floor_T':'UNSET','optimized':False}
with (O/'initial_metrics.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(row));w.writeheader();w.writerow(row)
print(json.dumps(row))
