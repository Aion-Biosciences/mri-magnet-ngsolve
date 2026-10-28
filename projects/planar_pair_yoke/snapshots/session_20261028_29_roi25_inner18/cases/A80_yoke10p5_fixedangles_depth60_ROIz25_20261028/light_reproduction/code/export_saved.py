import os
for k in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS']:os.environ[k]='1'
import json
from pathlib import Path
import numpy as np
import ngsolve as ng
from material_inverse import InverseSteel
from forward3d import field,evaluate
R=Path(__file__).resolve().parents[1];cfg=json.loads((R/'config/case3d.json').read_text());rows={}
for name in ['base','coarse_p4','p4','outer']:
 d=R/'runs'/name;r=json.loads((d/'result.json').read_text());roi=np.load(d/'ROI.npz');B=roi['B_T'];w=roi['weights'];b=np.linalg.norm(B,axis=1);mu=float(w@b);xy=roi['points_mm'][:,[0,2]]*.001;xy-=w@xy;v=b-mu;g=np.linalg.solve(xy.T@(w[:,None]*xy),xy.T@(w*v));s=xy@g;res=v-s
 rows[name]={'DOF':r['DOF'],'order':r['order'],'extent_mm':r['extent_mm'],'center_mT':r['center_Bnorm_mT'],'mean_mT':mu*1000,'mean_field_lower_bound_T':None,'residual_RMS_ppm':float(np.sqrt(w@(res*res))/mu*1e6),'slope_RMS_ppm':float(np.sqrt(w@(s*s))/mu*1e6),'total_RMS_ppm':float(np.sqrt(w@(v*v))/mu*1e6),'weighted_RMS_ppm':float(np.sqrt(w@(res*res+.4*s*s))/mu*1e6),'gx_T_m':float(g[0]),'gz_T_m':float(g[1]),'nonlinear_residual':r['nonlinear_relative_residual'],'timing_s':r['Python_entry_total_s']}
d=R/'runs/p4';mesh=ng.Mesh(str(d/'mesh.vol'));fes=ng.H1(mesh,order=4,dirichlet='outer');phi=ng.GridFunction(fes);phi.Load(str(d/'potential.sol'));B=field(mesh,phi,cfg,InverseSteel());ng.SetNumThreads(8)
x=np.linspace(-47,47,801);z=np.linspace(-16,55,601);X,Z=np.meshgrid(x,z)
values=evaluate(B,mesh,np.column_stack((X.ravel(),np.zeros(X.size),Z.ravel()))).reshape(len(z),len(x),3)
np.savez_compressed(R/'output/field3d_plot.npz',x_mm=x,z_mm=z,B_T=values)
roi_z=float(cfg['ROI']['center_mm'][1]);z=np.linspace(roi_z-15,roi_z+15,301);pts=np.column_stack((z*0,z*0,z));bv=evaluate(B,mesh,pts);derivatives=[]
for h in [.025,.05,.1,.2]:
 plus=pts.copy();minus=pts.copy();plus[:,2]+=h;minus[:,2]-=h
 derivatives.append((np.linalg.norm(evaluate(B,mesh,plus),axis=1)-np.linalg.norm(evaluate(B,mesh,minus),axis=1))/(2*h*.001))
der=np.array(derivatives)
np.savetxt(R/'output/axis_3d_z10_40.csv',np.column_stack((z,bv*1000,np.linalg.norm(bv,axis=1)*1000,der.T)),delimiter=',',header='z_mm,Bx_mT,By_mT,Bz_mT,Bnorm_mT,dBdz_h0p025_T_m,dBdz_h0p05_T_m,dBdz_h0p1_T_m,dBdz_h0p2_T_m',comments='')
np.savez_compressed(R/'output/axis_3d.npz',z_mm=z,B_T=bv,derivatives_T_m=der,half_steps_mm=[.025,.05,.1,.2])
summary=dict(cases=rows,adopted='p4',ROI_definition='Area statistics on reference ellipse at central plane y0 only; no volumeROI and fixed-angle yoke-thickness sensitivity; no reoptimization.',axis_gradient='Signed local finite difference d|B|/dz; not ROI planar-fit gz',axis_half_step_mm=.1,gradient_step_comparison={'h0p05_vs_h0p1_max_abs_T_m':float(abs(der[1]-der[2]).max()),'h0p05_vs_h0p1_RMS_T_m':float(np.sqrt(np.mean((der[1]-der[2])**2))),'h0p1_vs_h0p2_max_abs_T_m':float(abs(der[2]-der[3]).max())},p4_minus_p3_mean_mT=rows['p4']['mean_mT']-rows['base']['mean_mT'],outer_minus_base_p3_mean_mT=rows['outer']['mean_mT']-rows['base']['mean_mT'])
band=abs(z-roi_z)<=1.5
summary['gradient_step_comparison']['ROI_h0p05_vs_h0p1_max_abs_T_m']=float(abs(der[1,band]-der[2,band]).max())
summary['gradient_step_comparison']['ROI_h0p05_vs_h0p1_RMS_T_m']=float(np.sqrt(np.mean((der[1,band]-der[2,band])**2)))
mag=np.linalg.norm(bv,axis=1);k=int(np.argmin(mag))
summary['axis_minimum_sample']={'z_mm':float(z[k]),'Bnorm_mT':float(mag[k]*1000),'spacing_mm':.1,'note':'Sampled minimum only; no extrapolation or smoothness guarantee at a field zero.'}
(R/'output/summary3d.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
