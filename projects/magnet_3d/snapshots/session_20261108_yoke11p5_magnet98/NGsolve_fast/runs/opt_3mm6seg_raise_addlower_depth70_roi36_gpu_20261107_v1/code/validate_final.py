"""Independent cold, p5, outer-domain and ellipsoid quadrature checks."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import argparse,json,time,traceback
from pathlib import Path
import numpy as np
import ngsolve as ng
from netgen.occ import OCCGeometry
from cylinder_design import build
from geometry3d import make_geometry,cad
from accelerated_solver import solve,Events
from forward3d import dump,field,utc
from roi_objective import roi_points,analyze
ROOT=Path(__file__).resolve().parents[1]

def main(stage):
    best=json.loads((ROOT/'best_feasible.json').read_text());q=np.array(best['q']);cfg=build(q)
    source=ROOT/'results'/best['label'];spec=json.loads((ROOT/'config/experiment.json').read_text())
    assert json.loads((source/'case3d.json').read_text())['layout']==cfg['layout']
    order=5 if stage=='p5' else 4
    if stage=='outer':
        mesh,geometry=make_geometry(cfg,720.,spec['scale'],curve_order=7,emit=lambda name,**kw:print(json.dumps(dict(stage=name,**kw)),flush=True))
    else:
        mesh=ng.Mesh(str(source/'mesh.vol'));mesh.ngmesh.SetGeometry(OCCGeometry(str(source/'geometry.brep')));mesh.Curve(7)
        _,_,geometry=cad(cfg)
    fes=ng.H1(mesh,order=order,dirichlet='outer');out=ROOT/'results'/('final_'+stage)
    if stage=='cold':
        xyz=np.array([v.point for v in mesh.vertices]);ids=np.array([[v.nr for v in e.vertices] for e in mesh.Elements(ng.VOL)])
        pts=xyz[ids];jac=(pts[:,1:]-pts[:,0,None,:]).transpose(0,2,1);sv=np.linalg.svd(jac,compute_uv=False);ratio=sv[:,0]/sv[:,-1]
        quality=dict(elements=mesh.ne,maximum_vertex_jacobian_condition=float(ratio.max()),percentiles=np.percentile(ratio,[50,95,99,99.9]).tolist(),minimum_vertex_singular_length_mm=float(sv[:,-1].min()*1000),scope='Vertex geometry; not global matrix condition')
        dump(ROOT/'validation/final_mesh_quality.json',quality)
        del xyz,ids,pts,jac,sv,ratio
    ev=Events(out);ctx={}
    try:
        dump(out/'case3d.json',cfg);dump(out/'geometry_checks.json',geometry)
        mesh.ngmesh.Save(str(out/'mesh.vol'));mesh.ngmesh.GetGeometry().shape.WriteBrep(str(out/'geometry.brep'))
        _,r=solve(mesh,fes,cfg,backend='gpu',setup_backend='gpu-assembly',events=ev,context_out=ctx,save=True)
    finally:ev.close()
    assert r['complete'] and r['nonlinear_relative_residual']<1e-12
    a,b=r['metrics'],best['result']['metrics']
    delta=dict(J_relative=abs(a['J']/b['J']-1),mean_mT=abs(a['mean_mT']-b['mean_mT']),gradient_norm_T_m=abs(a['gradient_norm_T_m']-b['gradient_norm_T_m']))
    limits=dict(zip(delta,{'cold':(1e-7,1e-6,1e-7),'p5':(.005,.05,.005),'outer':(.01,.1,.01)}[stage]))
    passed=all(delta[k]<limits[k] for k in delta) and a['mean_mT']>=28 and geometry['minimum_noncontact_gap_mm']>=.5-1e-7 and geometry['remaining_yoke_mm']>=3-1e-9
    rec=dict(stage=stage,passed=passed,selected_label=best['label'],delta=delta,limits=limits,metrics=a,geometry=geometry,nonlinear_relative_residual=r['nonlinear_relative_residual'],independent_zero_initial_field=True,order=order,extent_mm=720 if stage=='outer' else spec['extent_mm'])
    dump(ROOT/'validation'/f'final_{stage}.json',rec)
    if stage=='p5':
        rows={}
        for resolution in ([16,20,40],[24,30,60],[32,40,80]):
            p,w=roi_points(cfg,resolution);x=p*.001
            B=np.asarray(field(mesh,ctx['phi'],cfg,ctx['inv'])(mesh(x[:,0],x[:,1],x[:,2]))).reshape(-1,3)
            rows[str(resolution)]=analyze(B,w,p,cfg['objective'])
        first,last=list(rows.values())[0],list(rows.values())[-1]
        err=dict(mean_T=abs(first['mean_mT']-last['mean_mT'])/1000,residual_RMS_relative=abs(first['residual_RMS_mT']/last['residual_RMS_mT']-1),gradient_vector_T_m=float(np.linalg.norm([first[k]-last[k] for k in ('gx_T_m','gy_T_m','gz_T_m')])))
        ok=err['mean_T']<1e-7 and err['residual_RMS_relative']<1e-3 and err['gradient_vector_T_m']<1e-4
        dump(ROOT/'validation/final_ROI_quadrature.json',dict(passed=ok,errors=err,metrics=rows));passed=passed and ok
    print(json.dumps(dict(event='independent_validation',**rec)),flush=True)
    assert passed,rec

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['cold','p5','outer']);args=p.parse_args();__import__('runtime_threads').configure_ngsolve()
    rec=dict(start_utc=utc(),stage=args.stage);start=time.monotonic()
    try:
        with ng.TaskManager():main(args.stage)
        rec['success']=True
    except BaseException:
        rec.update(success=False,error=traceback.format_exc());raise
    finally:
        rec.update(end_utc=utc(),wall_s=time.monotonic()-start);dump(ROOT/'logs'/f'final_{args.stage}_timing.json',rec)
