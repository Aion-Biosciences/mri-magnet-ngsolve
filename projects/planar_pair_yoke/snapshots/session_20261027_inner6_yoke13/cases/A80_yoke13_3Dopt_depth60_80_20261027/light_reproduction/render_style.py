from pathlib import Path
import json,math,argparse
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.patches import Polygon,Ellipse
from matplotlib.font_manager import FontProperties
R=Path(__file__).resolve().parent
plt.rcParams['font.family']=FontProperties(fname='C:/Windows/Fonts/meiryo.ttc').get_name();plt.rcParams['axes.unicode_minus']=False
def diagram(data,meta,filename,title,subtitle):
 x,z,B=data['x_mm'],data['z_mm'],data['B_T'];mag=np.linalg.norm(B,axis=-1)*1000
 fig,ax=plt.subplots(figsize=(13,8.5));fig.subplots_adjust(left=.07,right=.89,bottom=.12,top=.80)
 m=ax.pcolormesh(x,z,mag,shading='auto',cmap='turbo',norm=LogNorm(1,3000),rasterized=True)
 ax.streamplot(x,z,B[...,0],B[...,-1],color=(1,1,1,.8),linewidth=.36,density=3.4,arrowsize=.45,broken_streamlines=True)
 for solid in meta['layout']['solids']:
  a=np.array(solid['vertices_mm']);ax.add_patch(Polygon(a,closed=True,fill=False,ec='#151d29',lw=1.1,zorder=5))
  if solid['name'].startswith('mag_'):
   center=a.mean(0);name=solid['name'];angle=meta['angles_deg'][int(name.split('_')[-1])] if name.startswith('mag_inner_') else meta['main_angles_deg'][0 if name=='mag_left' else 1]
   d=np.array([math.cos(math.radians(angle)),math.sin(math.radians(angle))]);length=2 if name.startswith('mag_inner_') else 6
   ax.annotate('',xy=center+d*length/2,xytext=center-d*length/2,arrowprops=dict(arrowstyle='-|>',color='black',lw=1.3,mutation_scale=13),zorder=6)
 ax.add_patch(Ellipse((0,35),15,3,fill=False,ec='#ff4fa6',lw=1.8,zorder=7));ax.axhline(0,color='white',ls=':',lw=.6)
 ax.set(xlabel='x [mm]',ylabel='z [mm]（中央ヨーク上面＝0）',xlim=(-47,47),ylim=(-16,55),aspect='equal')
 cb=fig.colorbar(m,ax=ax,pad=.025,fraction=.034);cb.set_label('|B| [mT]・対数色軸');ticks=[1,3,10,30,100,300,1000,3000];cb.set_ticks(ticks);cb.set_ticklabels([str(t) for t in ticks])
 fig.suptitle(title,fontsize=16,y=.975);fig.text(.08,.922,subtitle,fontsize=10.7,va='top')
 fig.text(.08,.045,'ROI：15×3 mm楕円、中心z35 mm。細い流線は実際の(Bx,Bz)。表示色域1～3000 mT。\n全磁石はN40基準強度1。矢印は磁化方向。2Dでは奥行無限、3DのROI統計は中央断面の面積値。',fontsize=9.5)
 fig.savefig(R/'output'/filename,dpi=185);plt.close(fig)
def two():
 meta=json.loads((R/'output/field2d_summary.json').read_text());m=meta['metrics'];g=m['geometry_guard']
 sub=f"中心 {m['center_Bmag_T']*1000:.6f} mT ／ 平均 {m['mean_B_T']*1000:.6f} mT（独立3検証で下限50 mT確認）\n"+f"一次傾斜 gx={m['gx_T_per_m']:.3g}, gz={m['gz_T_per_m']:.6f} T/m  |  傾斜除去後RMS {m['residual_RMS_ppm']:.2f} ／ 除去前RMS {m['RMS_ppm']:.2f} ppm\n"+f"目的RMS (λ=.4) {m['weighted_RMS_ppm']:.2f} ppm  |  外側角 {m['outer_angle_deg']:.6f}°・内側3対角度を同時最適化"
 diagram(np.load(R/'output/field2d_plot.npz'),meta,'four_angle_2d_field_streamlines.png','中央ヨーク厚13 mm：外側角度を含む4変数最適化',sub)
def three():
 meta=json.loads((R/'output/field2d_summary.json').read_text());summaries={}
 fig,ax=plt.subplots(2,1,sharex=True,figsize=(11,8.5));fig.subplots_adjust(left=.11,right=.96,bottom=.18,top=.88,hspace=.13)
 for a in ax:a.axvspan(33.5,36.5,color='#ef91c4',alpha=.20,label='ROI参照帯 33.5～36.5 mm');a.axvline(35,color='#cf377e',ls=':',lw=1);a.grid(alpha=.25)
 if (R/'output/axis_2d.npz').exists():
  a=np.load(R/'output/axis_2d.npz');z=a['z_mm'];ax[0].plot(z,np.linalg.norm(a['B_T'],axis=1)*1000,color='#333333',lw=1.5,label='2D 無限奥行：中心軸 |B|');ax[1].plot(z,a['derivatives_T_m'][2],color='#333333',lw=1.5,label='2D 無限奥行：局所 d|B|/dz')
 for depth,color in [(60,'#175b9a'),(80,'#d55b25')]:
  V=R/f'verification3d_{depth}';s=json.loads((V/'output/summary3d.json').read_text());m=s['cases']['p4'];summaries[str(depth)]=s
  sub=f"中心 {m['center_mT']:.6f} mT ／ 中央断面ROI平均 {m['mean_mT']:.6f} mT（3Dでは50 mTを必須としない）\n"+f"断面一次フィット gx={m['gx_T_m']:.3g}, gz={m['gz_T_m']:.6f} T/m  |  除去後RMS {m['residual_RMS_ppm']:.2f} ／ 除去前RMS {m['total_RMS_ppm']:.2f} ppm\n"+f"目的RMS (λ=.4) {m['weighted_RMS_ppm']:.2f} ppm  |  同一の最終2D設計を押出し・3D再最適化なし・p4採用"
  diagram(np.load(V/'output/field3d_plot.npz'),meta,f'four_angle_3d_depth{depth}_streamlines.png',f'有限奥行き{depth} mm：3D中央断面 y＝0 の磁束密度と流線',sub)
  d=np.load(V/'output/axis_3d.npz');z=d['z_mm'];b=np.linalg.norm(d['B_T'],axis=1)*1000;grad=d['derivatives_T_m'];roi=(z>=33.5)&(z<=36.5)
  ax[0].plot(z,b,color=color,lw=1.8,label=f'奥行き{depth} mm：中心軸 |B|')
  ax[0].plot(z[roi],m['mean_mT']+m['gz_T_m']*(z[roi]-35),color=color,ls='--',lw=1.2,label=f'{depth} mm：断面ROI一次フィット')
  ax[1].plot(z,grad[2],color=color,lw=1.8,label=f'奥行き{depth} mm：局所 d|B|/dz')
  ax[1].hlines(m['gz_T_m'],33.5,36.5,color=color,ls='--',lw=2,label=f'{depth} mm：断面ROI gz={m["gz_T_m"]:.4f}')
 ax[0].set_ylabel('|B| [mT]');ax[0].legend(fontsize=8.7,loc='best')
 ax[1].set(xlabel='z [mm]（中央ヨーク上面＝0）',ylabel='符号付き d|B|/dz [T/m]',xlim=(20,50));ax[1].legend(fontsize=8.7,loc='best')
 fig.suptitle('同一最終設計の3D検証：奥行き60 mm／80 mmの中心軸比較',fontsize=15,y=.965)
 errors=' ／ '.join(f"{d} mm：{summaries[str(d)]['gradient_step_comparison']['h0p05_vs_h0p1_max_abs_T_m']:.3g} T/m" for d in [60,80])
 fig.text(.11,.045,'x=0, y=0。局所微分は中央差分 h=0.1 mm。断面ROIフィット係数gzとは別の量。\n差分幅h=0.05/0.1 mmの最大差：'+errors,fontsize=9)
 fig.savefig(R/'output/four_angle_3d_depth60_80_axis_comparison.png',dpi=185);plt.close(fig)
 (R/'output/dual_depth_summary.json').write_text(json.dumps(summaries,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('mode',choices=['2d','3d']);a=p.parse_args();two() if a.mode=='2d' else three()
