import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
import sys,json,csv,math,time
from pathlib import Path
import numpy as np
import ngsolve as ng
R=Path(__file__).resolve().parent;mode=sys.argv[1];ng.SetNumThreads(8);t0=time.monotonic()
def grid(z):
 t,w=np.polynomial.legendre.leggauss(100);rr=np.sqrt((t+1)/2)[:,None];a=2*np.pi*np.arange(400)[None,:]/400
 return np.column_stack(((7.5*rr*np.cos(a)).ravel(),(z+1.5*rr*np.sin(a)).ravel())),np.broadcast_to(w[:,None]/800,(100,400)).ravel()
def measure(vals,pts,w,z):
 b=np.linalg.norm(vals,axis=1);mu=float(w@b);xz=(pts-[0,z])*.001;xz-=w@xz;dev=b-mu;g=np.linalg.solve(xz.T@(w[:,None]*xz),xz.T@(w*dev));s=xz@g;r=dev-s
 out={'z_mm':z,'mean_mT':mu*1000,'gx_T_m':float(g[0]),'gz_T_m':float(g[1])}
 for name,v in [('residual',r),('slope',s),('total',dev)]:
  rms=float(np.sqrt(w@(v*v)));out[name+'_RMS_mT']=rms*1000;out[name+'_RMS_ppm']=rms/mu*1e6
 out['weighted_RMS_ppm']=math.sqrt(out['residual_RMS_ppm']**2+.4*out['slope_RMS_ppm']**2)
 return out
rows=[];quality=[]
for q in (['cold','fine'] if mode=='2d' else ['p4','base']):
 if mode=='2d':
  sys.path.insert(0,str(R/'code'));from solve_initial import B
  P=R/f'independent_checks/{q}/state';mesh=ng.Mesh(str(P/'mesh.vol'));fes=ng.H1(mesh,order=3,dirichlet='outer');u=ng.GridFunction(fes);u.Load(str(P/'solution.sol'));field=B(u)
  def evaluate(p):return np.asarray(field(mesh(p[:,0]*.001,p[:,1]*.001))).reshape(-1,2)
 else:
  V=R/f'verification3d_{mode}';sys.path.insert(0,str(V/'code'));from forward3d import field as makefield,evaluate as eval3;from material_inverse import InverseSteel
  cfg=json.loads((V/'config/case3d.json').read_text());P=V/'runs'/q;mesh=ng.Mesh(str(P/'mesh.vol'));fes=ng.H1(mesh,order=4 if q=='p4' else 3,dirichlet='outer');u=ng.GridFunction(fes);u.Load(str(P/'potential.sol'));field=makefield(mesh,u,cfg,InverseSteel())
  def evaluate(p):return eval3(field,mesh,np.column_stack((p[:,0],p[:,0]*0,p[:,1])))
 out=[]
 for z in range(20,51):
  p,w=grid(z);out.append(measure(evaluate(p),p,w,z))
 if not rows:
  rows=out;z=np.linspace(20,50,301);p=np.column_stack((z*0,z));bv=evaluate(p);der=[]
  for h in [.025,.05,.1,.2]:
   plus=p.copy();minus=p.copy();plus[:,1]+=h;minus[:,1]-=h;der.append((np.linalg.norm(evaluate(plus),axis=1)-np.linalg.norm(evaluate(minus),axis=1))/(2*h*.001))
  np.savez_compressed(R/f'output/axis_{mode}.npz',z_mm=z,B_T=bv,derivatives_T_m=der,half_steps_mm=[.025,.05,.1,.2])
 else:quality=out
with (R/f'output/ROI_height_scan_{mode}.csv').open('w',newline='') as f:
 writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
summary={'mode':mode,'definition':'Fixed15x3mm ellipse areaweighted |B| at each z. Refit mean and affine plane at every height. Design optimized only at z35; this is postprocessing, not reoptimization. 3D reference is y0 central plane, not volumeROI.','adopted':'cold' if mode=='2d' else 'p4','comparison':'fine' if mode=='2d' else 'p3','rows':rows,'comparison_rows':quality,'max_difference_residual_RMS_ppm':max(abs(a['residual_RMS_ppm']-b['residual_RMS_ppm']) for a,b in zip(rows,quality)),'max_difference_mean_mT':max(abs(a['mean_mT']-b['mean_mT']) for a,b in zip(rows,quality)),'elapsed_s':time.monotonic()-t0}
(R/f'output/ROI_height_scan_{mode}.json').write_text(json.dumps(summary,indent=2));print(json.dumps({k:v for k,v in summary.items() if k not in ['rows','comparison_rows']}))
