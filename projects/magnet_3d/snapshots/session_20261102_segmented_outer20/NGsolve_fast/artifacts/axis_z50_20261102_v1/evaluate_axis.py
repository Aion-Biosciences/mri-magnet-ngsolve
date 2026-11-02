"""Read the frozen adopted p4/p5 fields; sample the air axis without any solve."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import json,hashlib,time,sys
from pathlib import Path
import numpy as np
import ngsolve as ng
from scipy.optimize import brentq
P=Path(__file__).resolve().parents[2];R=P/'runs/opt_outer2_lower1_depth62_z50_20261102_v2';O=Path(__file__).resolve().parent
sys.path.insert(0,str(R/'code'))
from forward3d import field
from material_inverse import InverseSteel,MU0
ng.SetNumThreads(1);start=time.perf_counter()
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n',encoding='utf8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
cfg=read(R/'results/endpoint_cold/case3d.json')
# Exact intersection of the y=0 polygon sections with x=0, prior to mesh sampling.
intersections=[];clearances=[]
for s in cfg['layout']['solids']:
 if not s['y_interval_mm'][0]<=0<=s['y_interval_mm'][1]:continue
 poly=np.array(s['vertices_mm']);lo,hi=poly[:,0].min(),poly[:,0].max()
 if lo>0 or hi<0:
  clearances.append(dict(solid=s['name'],horizontal_clearance_mm=min(abs(lo),abs(hi))));continue
 zs=[]
 for a,b in zip(poly,np.roll(poly,-1,axis=0)):
  if a[0]==0:zs.append(float(a[1]))
  if a[0]*b[0]<0:zs.append(float(a[1]+(b[1]-a[1])*(-a[0])/(b[0]-a[0])))
 if zs:intersections.append(dict(solid=s['name'],z_interval_mm=[min(zs),max(zs)]))
assert all(q['z_interval_mm'][1]<1.5 or q['z_interval_mm'][0]>100.5 for q in intersections)
geometry=dict(axis_xyz_mm='(0,0,z)',requested_z_range_mm=[2,100],difference_stencil_checked_range_mm=[1.5,100.5],
 exact_solid_axis_intersections=intersections,nearest_magnet_horizontal_clearance_mm=min(q['horizontal_clearance_mm'] for q in clearances),
 no_material_boundary_crossed_by_derivative=True)
z=np.linspace(2.,100.,1961);datasets={};details={}
for tag,order in [('cold',4),('p5',5)]:
 folder=R/'results'/('endpoint_'+tag);endpoint=read(folder/'endpoint.json');assert endpoint['accepted'] and endpoint['nonlinear_residual']<1e-12
 sources={n:sha(folder/n) for n in ('mesh.vol','potential.sol','case3d.json','endpoint.json')}
 mesh=ng.Mesh(str(folder/'mesh.vol'));fes=ng.H1(mesh,order=order,dirichlet='outer');phi=ng.GridFunction(fes);phi.Load(str(folder/'potential.sol'))
 Bcf=field(mesh,phi,read(folder/'case3d.json'),InverseSteel());materials=list(mesh.GetMaterials());matcf=mesh.MaterialCF({name:i for i,name in enumerate(materials)},default=-1)
 def mapped(t):
  t=np.asarray(t,dtype=float).reshape(-1);return mesh(np.zeros(len(t)),np.zeros(len(t)),t*.001)
 def vectors(t):return np.asarray(Bcf(mapped(t))).reshape(-1,3)
 def magnitude(t):return np.linalg.norm(vectors(t),axis=1)
 def derivative(t,h):
  t=np.asarray(t,dtype=float).reshape(-1)
  return (magnitude(t-2*h)-8*magnitude(t-h)+8*magnitude(t+h)-magnitude(t+2*h))/(12*h*.001)
 with ng.TaskManager():
  B=vectors(z);m=np.linalg.norm(B,axis=1);gs={str(h):derivative(z,h) for h in (.025,.05,.1,.2)}
  testz=np.linspace(1.5,100.5,7921);ids=np.rint(np.asarray(matcf(mapped(testz))).reshape(-1)).astype(int);seen=sorted(set(ids.tolist()))
  assert all(materials[j].startswith('air') for j in seen)
  hessian={};direct=None
  try:
   Hcf=phi.Operator('hesse');H=np.asarray(Hcf(mapped(z))).reshape(-1,3,3)
   dB=-MU0*H[:,:,2];direct=np.einsum('ij,ij->i',B,dB)/m
   checkz=np.array([2.123,13.123,27.123,50.123,79.123,99.123]);mp=mapped(checkz);Hq=np.asarray(Hcf(mp)).reshape(-1,3,3);bq=vectors(checkz)
   gd=np.einsum('ij,ij->i',bq,-MU0*Hq[:,:,2])/np.linalg.norm(bq,axis=1)
   gf=derivative(checkz,1e-4)
   hessian=dict(available=True,same_element_probe_z_mm=checkz.tolist(),direct_T_m=gd.tolist(),FD_h0001_T_m=gf.tolist(),maximum_probe_difference_T_m=float(max(abs(gd-gf))))
  except Exception as e:hessian=dict(available=False,error=str(e))
  roots={}
  for h in (.05,.1,.2):
   g=gs[str(h)];found=[]
   for a,b,ga,gb in zip(z,z[1:],g,g[1:]):
    if ga*gb<0:
     root=float(brentq(lambda zz:float(derivative([zz],h)[0]),a,b,xtol=1e-8))
     if not found or root-found[-1]['z_mm']>.01:
      found.append(dict(z_mm=root,B_mT=float(magnitude([root])[0]*1000),gradient_T_m=float(derivative([root],h)[0])))
   roots[str(h)]=found
  center=dict(z_mm=50.,Bxyz_mT=(vectors([50.])[0]*1000).tolist(),B_mT=float(magnitude([50.])[0]*1000),gradient_T_m_by_h={str(h):float(derivative([50.],h)[0]) for h in (.025,.05,.1,.2)})
  if direct is not None:center['direct_gradient_T_m']=float(direct[np.argmin(abs(z-50))])
  arrays=dict(z_mm=z,B_T=B,magnitude_T=m,**{'gradient_h'+str(h).replace('.','p'):g for h,g in gs.items()})
  if direct is not None:arrays['direct_gradient_T_m']=direct
  np.savez_compressed(O/(tag+'_axis_samples.npz'),**arrays)
  differences={str(h):dict(maximum_T_m=float(max(abs(gs[str(h)]-gs['0.1']))),RMS_T_m=float(np.sqrt(np.mean((gs[str(h)]-gs['0.1'])**2))),p99_T_m=float(np.quantile(abs(gs[str(h)]-gs['0.1']),.99))) for h in (.025,.05,.2)}
  details[tag]=dict(order=order,source=str(folder),source_hashes=sources,DOF=fes.ndof,nonlinear_residual=endpoint['nonlinear_residual'],axis_materials=[materials[j] for j in seen],material_points=len(testz),
   hessian=hessian,step_differences_vs_h01=differences,zero_crossings=roots,center=center,volume_ROI_fit_gradient_T_m={k:endpoint[k] for k in ('gx_T_m','gy_T_m','gz_T_m','gradient_norm_T_m')})
  for n,expected in sources.items():assert sha(folder/n)==expected
  datasets[tag]=(m,gs['0.1'])
  print(json.dumps(dict(stage=tag,center=center,step_differences=differences,roots=roots,hessian=hessian)),flush=True)
comparison=dict(maximum_magnitude_delta_mT=float(max(abs(datasets['cold'][0]-datasets['p5'][0]))*1000),maximum_gradient_delta_T_m=float(max(abs(datasets['cold'][1]-datasets['p5'][1]))),RMS_gradient_delta_T_m=float(np.sqrt(np.mean((datasets['cold'][1]-datasets['p5'][1])**2))))
result=dict(source_run=R.name,selected_candidate=read(R/'results/selected_candidate.json')['source_folder'],geometry=geometry,datasets=details,p4_p5_comparison=comparison,new_FEM_solves=0,new_meshes=0,threads=1,BLAS_threads=1,wall_s=time.perf_counter()-start)
write(O/'axis_evaluation.json',result);print(json.dumps(dict(complete=True,comparison=comparison,wall_s=result['wall_s'])),flush=True)
