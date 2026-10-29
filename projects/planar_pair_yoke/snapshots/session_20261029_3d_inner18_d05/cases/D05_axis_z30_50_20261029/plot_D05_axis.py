"""D05 saved p5 central-axis samples only; no solve, remesh, or smoothing."""
from pathlib import Path
import json,hashlib,csv,datetime,ast
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.path import Path as MPath

R=Path(__file__).resolve().parent; W=R.parent
catalog=W/'catalog_main20x20_3D_20261029'
case=next(q for q in json.loads((catalog/'cases.json').read_text(encoding='utf8')) if q['id']=='D05')
S=Path(case['source']);cfg=json.loads(Path(case['config_path']).read_text(encoding='utf8'));metrics=json.loads(Path(case['metrics_path']).read_text(encoding='utf8'))
source=S/'output/final_axis.csv';source_hash=hashlib.sha256(source.read_bytes()).hexdigest()
a=np.genfromtxt(source,delimiter=',',names=True);a=a[(a['z_mm']>=30-1e-9)&(a['z_mm']<=50+1e-9)]
z=a['z_mm'];b=a['Bnorm_mT'];g=a['dBnorm_dz_h010_T_m'];g05=a['dBnorm_dz_h005_T_m'];g20=a['dBnorm_dz_h020_T_m']
assert len(a)==201 and np.allclose(np.diff(z),.1) and z[0]==30 and z[-1]==50
assert case['ROI_z_mm']==35 and case['depth_mm']==60 and metrics['accuracy']['order']==5
assert np.isfinite(np.column_stack([z,b,g,g05,g20])).all()
center=a[np.argmin(abs(z-35))];assert abs(center['Bnorm_mT']-metrics['center_mT'])<1e-8
# Include both sides of the largest original central-difference stencil.
points=np.column_stack([np.zeros(203),np.r_[29.8,z,50.2]])
minimum_distance=1e9
for solid in cfg['layout']['solids']:
 p=np.asarray(solid['vertices_mm']);path=MPath(np.vstack([p,p[0]]))
 assert not path.contains_points(points,radius=1e-9).any(),solid['name']
 for u,v in zip(p,np.roll(p,-1,axis=0)):
  t=np.clip((points-u)@(v-u)/np.dot(v-u,v-u),0,1)
  minimum_distance=min(minimum_distance,float(np.linalg.norm(points-(u+t[:,None]*(v-u)),axis=1).min()))
assert minimum_distance>.2
fields=['z_mm','Bx_mT','By_mT','Bz_mT','Bnorm_mT','dBnorm_dz_T_m','dBnorm_dz_h005_T_m','dBnorm_dz_h010_T_m','dBnorm_dz_h020_T_m','in_ROI_z_band']
with (R/'D05_axis_z30_50.csv').open('w',newline='',encoding='utf8') as f:
 w=csv.writer(f);w.writerow(fields)
 for row in a:w.writerow([float(row[n]) for n in a.dtype.names[:5]]+[float(row['dBnorm_dz_h010_T_m'])]+[float(row[n]) for n in a.dtype.names[5:]]+[int(33.5<=row['z_mm']<=36.5)])
extrema=dict(B_max=dict(z_mm=float(z[b.argmax()]),B_mT=float(b.max())),B_min=dict(z_mm=float(z[b.argmin()]),B_mT=float(b.min())),gradient_most_negative=dict(z_mm=float(z[g.argmin()]),gradient_T_m=float(g.min())),gradient_least_negative=dict(z_mm=float(z[g.argmax()]),gradient_T_m=float(g.max())))
summary=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),catalog_id='D05',source_case=case['source'],source_axis=str(source),source_axis_sha256=source_hash,source_config_sha256=hashlib.sha256(Path(case['config_path']).read_bytes()).hexdigest(),field_order=5,field_nonlinear_residual=metrics['nonlinear_residual'],coordinate_origin='Central yoke top z=0; center axis x=0,y=0 (mid-depth plane).',ROI_center_z_mm=35,ROI_size_mm=[15,3],ROI_z_band_mm=[33.5,36.5],depth_mm=60,range_mm=[30,50],sample_interval_mm=.1,samples=201,derivative='[|B|(x=0,y=0,z+h)-|B|(x=0,y=0,z-h)]/(2h), h=0.1mm, direct saved p5 field evaluation. Unit T/m = mT/mm.',stencil_halfwidths_mm=[.05,.1,.2],no_one_sided_endpoint_difference=True,original_derivative_evaluation_extent_mm=[19.8,50.2],no_additional_postprocessing_interpolation_extrapolation_or_smoothing=True,minimum_distance_of_axis_and_stencils_to_material_mm=minimum_distance,step_dependence=dict(h005_h010_max_T_m=float(abs(g05-g).max()),h005_h010_RMS_T_m=float(np.sqrt(np.mean((g05-g)**2))),h010_h020_max_T_m=float(abs(g20-g).max()),h005_h010_max_relative_percent=float(np.max(abs((g05-g)/g))*100)),B_strictly_decreasing_on_samples=bool(np.all(np.diff(b)<0)),gradient_sign_changes=int(np.sum(g[:-1]*g[1:]<0)),sampled_extrema=extrema,points={str(k):{n:float(a[np.argmin(abs(z-k))][n]) for n in a.dtype.names} for k in [30,35,50]},ROI_area_mean_mT=metrics['mean_mT'],ROI_affine_gz_T_m=metrics['gz_T_m'],center_B_check_error_mT=float(center['Bnorm_mT']-metrics['center_mT']),new_FEM_solves=0,notes=['All curves are raw saved evaluations; p5 finite-element interpolation and mesh errors remain.','Gradient extrema positions are sampled at0.1mm and are not an independently refined extremum.','The central-axis local derivative differs from the area-weighted ROI affine-fit gz.','Original source data are unchanged.'])
(R/'verification.json').write_bytes(json.dumps(summary,indent=2,ensure_ascii=False).encode('utf8'))
(R/'source_case.json').write_bytes(json.dumps(case,indent=2,ensure_ascii=False).encode('utf8'))
plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':['Yu Gothic','Meiryo','DejaVu Sans'],'font.size':11,'axes.unicode_minus':False,'axes.spines.top':False,'axes.spines.right':False})
fig,axs=plt.subplots(2,1,figsize=(10.5,8.5),sharex=True)
fig.subplots_adjust(left=.11,right=.97,bottom=.17,top=.87,hspace=.20)
fig.suptitle('D05｜中心軸の磁束密度と z 方向勾配',fontsize=18,y=.97,weight='bold')
fig.text(.5,.92,'3次元・奥行60 mm ／ 中心軸 x = 0, y = 0 ／ 独立5次検証場',ha='center',fontsize=11,color='#444444')
blue='#1765a5';pink='#c43f83';orange='#c66b18'
for ax in axs:
 ax.axvspan(33.5,36.5,color=pink,alpha=.10,label='ROIの z 範囲：33.5～36.5 mm')
 ax.axvline(35,color=pink,lw=1.1,ls='--')
 ax.set_xlim(30,50);ax.set_xticks(np.arange(30,51,2));ax.grid(alpha=.20)
axs[0].plot(z,b,color=blue,lw=2,label='中心軸 |B|')
axs[0].scatter([30,35,50],[b[0],center['Bnorm_mT'],b[-1]],c=blue,s=23,zorder=5)
axs[0].set(ylabel='|B| [mT]',ylim=(36,66))
axs[0].annotate(f"ROI中心 z=35 mm\n{center['Bnorm_mT']:.6f} mT",xy=(35,center['Bnorm_mT']),xytext=(38,59),arrowprops={'arrowstyle':'-','color':pink},color=pink,fontsize=11)
axs[0].annotate(f"{b[0]:.4f}",xy=(30,b[0]),xytext=(8,6),textcoords='offset points',color=blue,fontsize=10)
axs[0].annotate(f"{b[-1]:.4f}",xy=(50,b[-1]),xytext=(-8,10),textcoords='offset points',ha='right',color=blue,fontsize=10)
axs[0].legend(loc='lower left',fontsize=9,framealpha=.95)
axs[1].plot(z,g,color=blue,lw=2,label='中心軸の局所微分 d|B|/dz（h=0.1 mm）')
axs[1].plot(z,g05,color=orange,lw=.9,ls=':',label='差分幅の確認（h=0.05 mm、ほぼ重なる）')
axs[1].hlines(metrics['gz_T_m'],33.5,36.5,color=pink,lw=1.8,ls='--',label='参考：ROI面積の一次fit gz（局所微分とは別）')
imax=int(g.argmax());axs[1].scatter([35,z[imax]],[center['dBnorm_dz_h010_T_m'],g[imax]],s=24,c=[pink,blue],zorder=5)
axs[1].annotate(f"最も緩い勾配：約 z={z[imax]:.1f} mm\n{g[imax]:.6f} T/m",xy=(z[imax],g[imax]),xytext=(40.1,-2.25),arrowprops={'arrowstyle':'-','color':blue},fontsize=10,color=blue)
axs[1].set(ylabel='d|B|/dz [T/m]',xlabel='z [mm] — 中央ヨーク上面を z = 0 とする',ylim=(-4.7,.12))
axs[1].legend(loc='lower right',fontsize=8.6,framealpha=.95)
fig.text(.11,.105,f"ROI中心：局所微分 {center['dBnorm_dz_h010_T_m']:.6f} T/m ／ ROI全体の一次fit gz {metrics['gz_T_m']:.6f} T/m",fontsize=10)
fig.text(.11,.069,'評価間隔0.1 mm。中央差分の半幅 h=0.1 mm（両端も中央差分）。1 T/m = 1 mT/mm。',fontsize=9.5,color='#444444')
fig.text(.11,.039,f"h=0.05 mmとの最大差 {np.max(abs(g05-g)):.6f} T/m。平滑化・外挿・追加のFEM求解なし。",fontsize=9.5,color='#444444')
fig.savefig(R/'D05_axis_z30_50.png',dpi=240);plt.close(fig)
assert hashlib.sha256(source.read_bytes()).hexdigest()==source_hash
print(json.dumps(summary,indent=2,ensure_ascii=True))
