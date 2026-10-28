"""Saved-field steel statistics; volume-weighted tetrahedral quadrature and central area sampling."""
import os
for k in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS']:os.environ[k]='1'
from pathlib import Path
import sys,json,time,datetime,argparse
import numpy as np
import ngsolve as ng
from forward3d import field,evaluate
from material_inverse import InverseSteel,MU0
R=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--tag',default='p4');p.add_argument('--label',required=True);a=p.parse_args()
S=Path(a.source);D=R/'output/diagnostics'/a.label;D.mkdir(parents=True,exist_ok=False);started=time.monotonic();ng.SetNumThreads(8)
cfg=json.loads((S/'config/case3d.json').read_text());run=S/'runs'/a.tag;result=json.loads((run/'result.json').read_text());assert result['complete'] and result['nonlinear_relative_residual']<1e-12
mesh=ng.Mesh(str(run/'mesh.vol'));fes=ng.H1(mesh,order=result['order'],dirichlet='outer');u=ng.GridFunction(fes);u.Load(str(run/'potential.sol'));inv=InverseSteel();B=field(mesh,u,cfg,inv)
poly=np.array(next(s['vertices_mm'] for s in cfg['layout']['solids'] if s['name']=='steel'));bottom=float(poly[:,1].min());thick=-bottom
def stats(values,weights,points):
    assert len(values)>0 and weights.sum()>0
    w=weights/weights.sum();ix=np.argsort(values);cv=np.cumsum(w[ix]);qs=np.interp([.5,.9,.95,.99,.999],cv,values[ix]);k=int(np.argmax(values))
    return {'weighted_mean_B_T':float(w@values),'percentiles_B_T':dict(zip(['p50','p90','p95','p99','p99p9'],map(float,qs))),
      'sampled_max_B_T':float(values[k]),'sampled_max_position_mm':points[k].tolist(),
      'max_distance_to_cross_section_corner_mm':float(np.linalg.norm(points[k,[0,2]]-poly,axis=1).min()),
      'fraction_above':{str(t):float(w@(values>t)) for t in [1.5,1.67,1.73,1.81,1.91,2.,2.2,2.5]},'sample_count':len(values)}
verts=np.array([[mesh[v].point for v in el.vertices] for el in mesh.Elements(ng.VOL) if el.mat=='steel'])
assert verts.shape[1:]==(4,3)
vol=np.abs(np.linalg.det(np.transpose(verts[:,1:]-verts[:,0,None,:],(0,2,1))))/6
assert abs(vol.sum()/json.loads((run/'geometry.json').read_text())['expected_volumes_m3']['steel']-1)<1e-7
b=.1381966011250105;aa=.5854101966249685;bary=np.full((4,4),b);np.fill_diagonal(bary,aa)
points=np.einsum('ij,kjl->kil',bary,verts).reshape(-1,3)*1000;weights=np.repeat(vol/4,4)
values=np.linalg.norm(evaluate(B,mesh,points),axis=1);thin=abs(points[:,0])>=38
whole=stats(values,weights,points);edge=stats(values[thin],weights[thin],points[thin]);edge['represented_volume_mm3']=float(weights[thin].sum()*1e9)
edge['exact_region_volume_mm3']=float(4*((thick-10)+np.tan(np.pi/6))*60)
edge['volume_sampling_relative_difference']=edge['represented_volume_mm3']/edge['exact_region_volume_mm3']-1
np.savez_compressed(D/'volume_samples.npz',points_mm=points,Bnorm_T=values,weights_m3=weights,thin_region=thin)
# Uniform cell centers, never a difference across material interfaces.
x=np.arange(-40+.025,40,.05);z=np.arange(bottom+.0125,0,.025);X,Z=np.meshgrid(x,z);pts=np.column_stack([X.ravel(),np.zeros(X.size),Z.ravel()]);inside=np.ones(len(pts),bool)
for v0,v1 in zip(poly,np.roll(poly,-1,axis=0)):
    inside &= (v1[0]-v0[0])*(pts[:,2]-v0[1])-(v1[1]-v0[1])*(pts[:,0]-v0[0])>1e-9
insidepts=pts[inside];bb=np.linalg.norm(evaluate(B,mesh,insidepts),axis=1);ww=np.ones(len(bb));thin2=abs(insidepts[:,0])>=38
central=stats(bb,ww,insidepts);centraledge=stats(bb[thin2],ww[thin2],insidepts[thin2]);central['sampled_area_mm2']=float(len(bb)*.05*.025)
grid=np.full(X.size,np.nan);grid[inside]=bb;np.savez_compressed(D/'central_yoke_map.npz',x_mm=x,z_mm=z,Bnorm_T=grid.reshape(X.shape),steel_polygon_mm=poly)
resolution=[]
for xx in [39.95,39.5,39.]:
    top=-(xx-(40-20*np.cos(np.pi/6)))*np.tan(np.pi/6)
    for yy in [.137,23.137]:
        zz=np.linspace(bottom+1e-5,top-1e-5,501)
        try:
            ids=[mesh(xx*.001,yy*.001,v*.001).nr for v in zz]
            changes=np.flatnonzero(np.r_[True,np.diff(ids)!=0,True]);lengths=np.diff(changes)*(zz[1]-zz[0])
            resolution.append({'x_mm':xx,'y_mm':yy,'thickness_mm':top-bottom,'distinct_intersected_tetrahedra':len(set(ids)),'max_sampled_segment_mm':float(lengths.max()),'sample_spacing_mm':float(zz[1]-zz[0])})
        except AttributeError as e:resolution.append({'x_mm':xx,'y_mm':yy,'unavailable':repr(e)})
curve=[]
for bv in [1.16,1.5,1.67,1.73,1.81,1.91,2.,2.2,2.5]:curve.append({'B_T':bv,'H_A_m':float(inv.law.evaluate(bv)),'differential_mu_r':float(1/(MU0*inv.law.evaluate(bv,1)))})
r={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'label':a.label,'source':str(S),'tag':a.tag,'order':result['order'],'DOF':result['DOF'],'central_thickness_mm':thick,'edge_thickness_mm':thick-10,'volume_statistics':whole,'thin_region_volume_statistics':edge,'central_plane_area_statistics':central,'thin_region_central_area_statistics':centraledge,'thin_region_definition':'38 <= |x| <=40 mm, all y; not the whole yoke','mesh_vertical_probe':resolution,'volume_sampling':'Four equal degree-2 barycentric quadrature points per straight steel tetrahedron, weighted by tetrahedron volume; quantiles/thresholds are sampling approximations.','central_area_sampling':'Uniform 0.05 x0.025 mm cell centers inside exact steel polygon, y0; interfaces excluded.','maximum_note':'Sampled maxima near ideal sharp edges are mesh dependent, not a certified supremum or sole saturation criterion.','BH_table_endpoint_T':1.91,'BH_tail':'Original vacuum_c1 with transition0.05T unchanged; extrapolation is a model assumption, not a hard saturation cap.','material_differential_permeability':curve,'elapsed_s':time.monotonic()-started}
t=D/'summary.tmp';t.write_text(json.dumps(r,indent=2));os.replace(t,D/'summary.json');print(json.dumps({k:r[k] for k in ['label','DOF','central_thickness_mm','volume_statistics','thin_region_volume_statistics','mesh_vertical_probe','elapsed_s']}))
