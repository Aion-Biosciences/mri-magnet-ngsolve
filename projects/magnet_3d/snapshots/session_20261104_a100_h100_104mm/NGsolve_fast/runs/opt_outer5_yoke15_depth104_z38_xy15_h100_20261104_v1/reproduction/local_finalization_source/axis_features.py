"""Exact element-local derivative and root diagnostics; load saved fields only."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import sys,json
from pathlib import Path
import numpy as np,ngsolve as ng
from scipy.optimize import brentq
O=Path(__file__).resolve().parent;P=O.parents[1];R=P/'runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1'
sys.path.insert(0,str(R/'code'))
from forward3d import field
from material_inverse import InverseSteel,MU0
ng.SetNumThreads(1);read=lambda p:json.loads(p.read_text());result={}
for tag,order in [('cold',4),('p5',5)]:
 F=R/'results'/('endpoint_'+tag);mesh=ng.Mesh(str(F/'mesh.vol'));fes=ng.H1(mesh,order=order,dirichlet='outer');phi=ng.GridFunction(fes);phi.Load(str(F/'potential.sol'))
 Bcf=field(mesh,phi,read(F/'case3d.json'),InverseSteel());Hcf=phi.Operator('hesse')
 def evaluate(t):
  t=np.asarray(t,dtype=float).reshape(-1);mp=mesh(t*0,t*0,t*.001);b=np.asarray(Bcf(mp)).reshape(-1,3);H=np.asarray(Hcf(mp)).reshape(-1,3,3);m=np.linalg.norm(b,axis=1)
  return m,np.einsum('ij,ij->i',b,-MU0*H[:,:,2])/m,np.asarray(mp['nr'],int)
 with ng.TaskManager():
  data=dict(np.load(O/(tag+'_axis_samples.npz')));z=data['z_mm'];mag,g,element=evaluate(z);np.savez_compressed(O/(tag+'_axis_elements.npz'),z_mm=z,element=element)
  roots=[]
  for i in range(len(z)-1):
   if element[i]!=element[i+1] or g[i]*g[i+1]>=0:continue
   q=float(brentq(lambda v:float(evaluate([v])[1][0]),z[i],z[i+1],xtol=1e-10));m,gq,nq=evaluate([q])
   if abs(gq[0])>1e-5:continue
   roots.append(dict(z_mm=q,B_mT=float(m[0]*1000),gradient_T_m=float(gq[0]),element=int(nq[0]),kind='maximum' if g[i]>0 else 'minimum',status='element_local_stationary_point; near-region accuracy not certified'))
  result[tag]=roots
paired=[]
for a in result['cold']:
 candidates=[b for b in result['p5'] if b['kind']==a['kind']]
 if not candidates:continue
 b=min(candidates,key=lambda q:abs(q['z_mm']-a['z_mm']))
 paired.append(dict(p4=a,p5=b,position_delta_mm=abs(a['z_mm']-b['z_mm']),field_delta_mT=abs(a['B_mT']-b['B_mT']),matched_within_05mm=abs(a['z_mm']-b['z_mm'])<.5))
report=dict(element_local_roots=result,p4_to_p5_pairs=paired,root_rule='Only sign changes within one finite element; discontinuous sign jumps are excluded. Near-magnet roots remain uncertified.',new_FEM_solves=0)
(O/'axis_features.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
