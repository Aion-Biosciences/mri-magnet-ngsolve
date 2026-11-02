"""Sample frozen saved potentials only: no meshing, solve or optimization."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
import argparse,json,sys,hashlib,time
from pathlib import Path
import numpy as np
import ngsolve as ng
from scipy.optimize import brentq
p=argparse.ArgumentParser();p.add_argument('--case',required=True);args=p.parse_args()
C=Path(__file__).resolve().parent;P=C.parents[1];read=lambda p:json.loads(p.read_text(encoding='utf8'))
info=next(q for q in read(C/'catalog_data.json')['cases'] if q['id']==args.case);R=P/'runs'/info['run'];O=C/'data'/info['id']
sys.path.insert(0,str(R/'code'));from forward3d import field
from material_inverse import InverseSteel,MU0
ng.SetNumThreads(1);start=time.perf_counter();sources=[];axis_new=info['id'] in ['A','B'];details={};features={}
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
write=lambda p,v:p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
for tag,order in ([('cold',4),('p5',5)] if axis_new else [('cold',4)]):
 F=R/'results'/('endpoint_'+tag);cfg=read(F/'case3d.json');endpoint=read(F/'endpoint.json');assert endpoint['accepted'] and endpoint['nonlinear_residual']<1e-12
 hashes={n:sha(F/n) for n in ['mesh.vol','potential.sol','case3d.json','endpoint.json']};sources.append(dict(folder=str(F),hashes=hashes))
 mesh=ng.Mesh(str(F/'mesh.vol'));fes=ng.H1(mesh,order=order,dirichlet='outer');phi=ng.GridFunction(fes);phi.Load(str(F/'potential.sol'));Bcf=field(mesh,phi,cfg,InverseSteel())
 with ng.TaskManager():
  if tag=='cold':
   x,z=np.meshgrid(np.linspace(-55,55,441),np.linspace(-15,75,361));points=np.c_[x.ravel(),np.zeros(x.size),z.ravel()]*.001
   B=np.asarray(Bcf(mesh(*points.T))).reshape(*x.shape,3);assert np.isfinite(B).all()
   np.savez_compressed(O/'global_xz.npz',x_mm=x,z_mm=z,B_T=B,Bmag_mT=np.linalg.norm(B,axis=-1)*1000)
  if axis_new:
   Hcf=phi.Operator('hesse');z=np.linspace(2,100,1961)
   def mp(t):
    t=np.asarray(t,float).reshape(-1);return mesh(t*0,t*0,t*.001)
   def vec(t):return np.asarray(Bcf(mp(t))).reshape(-1,3)
   def evaluate(t):
    mapped=mp(t);b=np.asarray(Bcf(mapped)).reshape(-1,3);H=np.asarray(Hcf(mapped)).reshape(-1,3,3);m=np.linalg.norm(b,axis=1)
    return b,m,np.einsum('ij,ij->i',b,-MU0*H[:,:,2])/m,np.asarray(mapped['nr'],int)
   def diff(t,h):
    t=np.asarray(t,float).reshape(-1);mag=lambda t:np.linalg.norm(vec(t),axis=1)
    return (mag(t-2*h)-8*mag(t-h)+8*mag(t+h)-mag(t+2*h))/(12*h*.001)
   b,m,g,elem=evaluate(z);arrays=dict(z_mm=z,B_T=b,magnitude_T=m,direct_gradient_T_m=g)
   for h in [.025,.05,.1,.2]:arrays['gradient_h'+str(h).replace('.','p')]=diff(z,h)
   np.savez_compressed(O/(tag+'_axis_samples.npz'),**arrays);np.savez_compressed(O/(tag+'_axis_elements.npz'),z_mm=z,element=elem)
   mats=list(mesh.GetMaterials());matcf=mesh.MaterialCF({n:i for i,n in enumerate(mats)},default=-1);seen=sorted(set(np.rint(np.asarray(matcf(mp(np.linspace(1.5,100.5,7921)))).reshape(-1)).astype(int).tolist()));assert all(mats[i].startswith('air') for i in seen)
   intersections=[];clearances=[]
   for solid in cfg['layout']['solids']:
    if not solid['y_interval_mm'][0]<=0<=solid['y_interval_mm'][1]:continue
    poly=np.asarray(solid['vertices_mm']);lo,hi=poly[:,0].min(),poly[:,0].max()
    if lo>0 or hi<0:clearances.append(min(abs(lo),abs(hi)));continue
    zs=[]
    for a,bp in zip(poly,np.roll(poly,-1,axis=0)):
     if a[0]==0:zs.append(float(a[1]))
     if a[0]*bp[0]<0:zs.append(float(a[1]+(bp[1]-a[1])*(-a[0])/(bp[0]-a[0])))
    if zs:intersections.append(dict(solid=solid['name'],z_interval_mm=[min(zs),max(zs)]))
   assert all(q['z_interval_mm'][1]<1.5 or q['z_interval_mm'][0]>100.5 for q in intersections)
   zz=info['roi_z_mm'];bc,mc,gc,_=evaluate([zz]);center=dict(z_mm=zz,B_mT=float(mc[0]*1000),Bxyz_mT=(bc[0]*1000).tolist(),direct_gradient_T_m=float(gc[0]),gradient_T_m_by_h={str(h):float(diff([zz],h)[0]) for h in [.025,.05,.1,.2]})
   probes=np.array([2.123,13.123,27.123,zz+.123,79.123,99.123]);direct=evaluate(probes)[2];fd=diff(probes,1e-4);err=float(np.max(abs(direct-fd)));assert err<.001
   roots=[]
   for i in range(len(z)-1):
    if elem[i]!=elem[i+1] or g[i]*g[i+1]>=0:continue
    zr=brentq(lambda t:float(evaluate([t])[2][0]),z[i],z[i+1],xtol=1e-10);_,mr,gr,er=evaluate([zr])
    if abs(gr[0])<1e-5:roots.append(dict(z_mm=float(zr),B_mT=float(mr[0]*1000),gradient_T_m=float(gr[0]),element=int(er[0]),kind='maximum' if g[i]>0 else 'minimum',status='element-local candidate;nearfield accuracy unverified'))
   features[tag]=roots
   details[tag]=dict(order=order,source=str(F),source_hashes=hashes,center=center,axis_materials=[mats[i] for i in seen],hessian=dict(available=True,maximum_probe_difference_T_m=err),nonlinear_residual=endpoint['nonlinear_residual'],geometry=dict(exact_solid_axis_intersections=intersections,nearest_magnet_horizontal_clearance_mm=min(clearances)))
 for n,v in hashes.items():assert sha(F/n)==v
if axis_new:
 write(O/'axis_evaluation.json',dict(source_run=R.name,datasets=details,new_FEM_solves=0,new_meshes=0,threads=1,BLAS_threads=1))
 write(O/'axis_features.json',dict(element_local_roots=features,root_rule='Only same-element direct-gradient sign changes;material crossings excluded;nearfield roots not accuracy-certified',new_FEM_solves=0))
write(O/'sampling_record.json',dict(source_run=R.name,source_files=sources,global_plane='y0,x[-55,55],z[-15,75]mm',axis_created=axis_new,axis_reused=not axis_new,new_FEM_solves=0,new_meshes=0,original_files_unchanged=True,wall_s=time.perf_counter()-start))
print(json.dumps(dict(case=info['id'],complete=True,axis_created=axis_new,wall_s=time.perf_counter()-start)),flush=True)
