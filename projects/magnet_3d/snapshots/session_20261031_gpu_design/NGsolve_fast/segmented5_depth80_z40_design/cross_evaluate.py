"""Cross-observe saved converged fields at both ROI locations; no field solve."""
import argparse,copy,csv,json,sys
from pathlib import Path
import numpy as np
import ngsolve as ng
ap=argparse.ArgumentParser();ap.add_argument('--name',required=True);a=ap.parse_args()
R=Path(__file__).resolve().parents[1]/'runs'/a.name;old=R.parent/'opt_segment5_depth80_20261031_v1'
sys.path.insert(0,str(R/'code'))
from roi_objective import roi_points,analyze
from forward3d import field,dump
from material_inverse import InverseSteel
ng.SetNumThreads(1);rows=[]
read=lambda p:json.loads(p.read_text())
for design,root in [('z35_design',old),('z40_design',R)]:
 for order,case in [(4,'cold'),(5,'p5')]:
  folder=root/'results'/('endpoint_'+case);cfg=read(folder/'case3d.json')
  mesh=ng.Mesh(str(folder/'mesh.vol'));fes=ng.H1(mesh,order=order,dirichlet='outer')
  phi=ng.GridFunction(fes);phi.Load(str(folder/'potential.sol'))
  with ng.TaskManager():
   Bcf=field(mesh,phi,cfg,InverseSteel())
   for z in (35.,40.):
    qcfg=copy.deepcopy(cfg);qcfg['ROI']['center_xyz_mm']=[0,0,z];qcfg['ROI']['center_mm']=[0,z]
    variants=[]
    for resolution in ([24,32,64],[32,48,96]):
     pts,w=roi_points(qcfg,resolution);mp=mesh(*(pts*.001).T)
     B=np.asarray(Bcf(mp)).reshape(-1,3);metrics=analyze(B,w,pts,cfg['objective'])
     variants.append(metrics)
     if resolution==[24,32,64]:np.savez_compressed(R/'output'/f'cross_{design}_p{order}_z{int(z)}.npz',points_mm=pts,weights=w,B_T=B)
    base,fine=variants;delta=dict(mean_T=abs(base['mean_mT']-fine['mean_mT'])*.001,
       residual_relative=abs(base['residual_variance_normalized']/fine['residual_variance_normalized']-1),
       gradient_vector_T_m=float(np.linalg.norm([base[k]-fine[k] for k in ('gx_T_m','gy_T_m','gz_T_m')])))
    passed=delta['mean_T']<1e-6 and delta['residual_relative']<1e-3 and delta['gradient_vector_T_m']<1e-4
    row=dict(design=design,ROI_z_mm=z,order=order,extent_mm=480,quadrature_passed=passed,**base)
    rows.append(row);dump(R/'output/cross_ROI_progress.json',dict(rows=rows))
    print(json.dumps(dict(design=design,ROI_z_mm=z,order=order,J=base['J'],mean_mT=base['mean_mT'],quadrature=delta,passed=passed)),flush=True)
checks=[]
for design in ('z35_design','z40_design'):
 for z in (35.,40.):
  p4,p5=[next(q for q in rows if q['design']==design and q['ROI_z_mm']==z and q['order']==p) for p in (4,5)]
  delta=dict(relative_J=abs(p4['J']/p5['J']-1),mean_mT=abs(p4['mean_mT']-p5['mean_mT']),gradient_norm_T_m=abs(p4['gradient_norm_T_m']-p5['gradient_norm_T_m']))
  limits=dict(relative_J=.005,mean_mT=.05,gradient_norm_T_m=.005)
  checks.append(dict(design=design,ROI_z_mm=z,differences=delta,limits=limits,passed=all(delta[k]<limits[k] for k in delta)))
effects=[]
for order in (4,5):
 lookup={(q['design'],q['ROI_z_mm']):q for q in rows if q['order']==order}
 a,b,c,d=[lookup[key] for key in [('z35_design',35.),('z35_design',40.),('z40_design',35.),('z40_design',40.)]]
 effects.append(dict(order=order,ROI_shift_fixed_old_design_J_percent=100*(b['J']/a['J']-1),
  design_improvement_at_z40_J_percent=100*(1-d['J']/b['J']),design_improvement_at_z35_J_percent=100*(1-c['J']/a['J'])))
keys=['design','ROI_z_mm','order','extent_mm','mean_mT','total_RMS_ppm','residual_RMS_ppm','gx_T_m','gy_T_m','gz_T_m','gradient_norm_T_m','J','gradient_weight','quadrature_passed']
with (R/'output/cross_ROI_comparison.csv').open('w',newline='') as f:
 writer=csv.DictWriter(f,fieldnames=keys,extrasaction='ignore');writer.writeheader();writer.writerows(rows)
dump(R/'output/cross_ROI_comparison.json',dict(rows=rows,p4_p5_checks=checks,effects=effects,new_field_solves=0,
 cross_evaluation_accuracy_passed=all(q['passed'] for q in checks) and all(q['quadrature_passed'] for q in rows),
 caveat='Each saved mesh was refined around its native ROI. Cross-ROI p4/p5 and quadrature checks are reported separately; no new mesh or field solve.'))
print(json.dumps(dict(stage='cross_ROI_complete',checks=checks,effects=effects)),flush=True)
