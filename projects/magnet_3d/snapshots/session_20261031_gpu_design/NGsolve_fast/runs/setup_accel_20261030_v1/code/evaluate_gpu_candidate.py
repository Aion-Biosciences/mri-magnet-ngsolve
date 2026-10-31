"""One fresh-mesh CUDA field or a two-RHS gradient from its converged state."""
import argparse,json,time,traceback
from pathlib import Path
import numpy as np
import ngsolve as ng
from accelerated_solver import Events,ROOT,solve
from geometry3d import make_geometry
from forward3d import dump,utc,field,evaluate
from material_inverse import InverseSteel
from adjoint_runtime import gradient
from setup_runtime import CHOICES

def main():
    p=argparse.ArgumentParser();p.add_argument('--mode',choices=['field','gradient','validate-gradient'],default='field')
    p.add_argument('--setup-backend',choices=CHOICES)
    p.add_argument('--adjoint-setup-backend',choices=CHOICES)
    args=p.parse_args();start=time.perf_counter()
    request=json.loads((ROOT/'request.json').read_text());cfg=json.loads((ROOT/'config/case3d.json').read_text())
    setup_backend=request.get('setup_backend')
    adjoint_setup_backend=request.get('adjoint_setup_backend')
    if setup_backend not in CHOICES:raise ValueError('Prepared request must select a supported setup backend')
    if adjoint_setup_backend not in CHOICES:raise ValueError('Prepared request must select a supported adjoint setup backend')
    if args.setup_backend is not None and args.setup_backend!=setup_backend:
        raise ValueError('CLI and saved request setup backends disagree')
    if args.adjoint_setup_backend is not None and args.adjoint_setup_backend!=adjoint_setup_backend:
        raise ValueError('CLI and saved request adjoint setup backends disagree')
    if request.get('backend')!='gpu' or request.get('CPU_fallback_allowed') is not False:
        raise RuntimeError('CUDA CG and explicit no-fallback policy are required')
    if int(request.get('BLAS_threads',0))!=1:raise ValueError('BLAS1 is required')
    ng.SetNumThreads(request['threads'])
    ev=Events(ROOT/'results'/args.mode)
    try:
        with ng.TaskManager():
            state=ROOT/'results/field'
            if args.mode=='field':
                ev.emit('geometry');mesh,geom=make_geometry(cfg,request['extent'],request['scale'],ev.emit)
                mesh.ngmesh.Save(str(ev.folder/'mesh.vol'));dump(ev.folder/'geometry.json',geom)
                fes=ng.H1(mesh,order=request['order'],dirichlet='outer')
                if fes.ndof>2500000:raise RuntimeError('DOF limit exceeded')
                phi,result=solve(mesh,fes,cfg,backend='gpu',events=ev,setup_backend=setup_backend)
                B=field(mesh,phi,cfg,InverseSteel());center=np.asarray(B(mesh(0,0,.035)))
                zs=np.linspace(20,50,301);pts=np.c_[zs*0,zs*0,zs];axis=evaluate(B,mesh,pts)
                np.savetxt(ev.folder/'axis.csv',np.c_[zs,axis*1000,np.linalg.norm(axis,axis=1)*1000],delimiter=',',header='z_mm,Bx_mT,By_mT,Bz_mT,Bnorm_mT',comments='')
                m=dict(result['metrics']);m.update(center_mT=float(np.linalg.norm(center)*1000),center_Bxyz_mT=(center*1000).tolist(),
                    angles10_rad=request['x_rad'],angles10_deg=np.rad2deg(request['x_rad']).tolist(),depth_mm=cfg['depth_mm'],
                    DOF=fes.ndof,nonlinear_residual=result['nonlinear_relative_residual'],timing_s=result['timing_s'],
                    total_s=time.perf_counter()-start,Newton_updates=result['Newton_updates'],CG_iterations=result['CG_iterations'],
                    BDDC_refreshes=sum(r['BDDC_refreshed'] for r in result['history']),source_folder=str(ROOT),
                    accuracy={key:request[key] for key in ('order','scale','extent')},mean_floor_T=cfg['mean_floor_T'],
                    mean_margin_mT=m['mean_mT']-cfg['mean_floor_T']*1000,mean_feasible=m['mean_mT']>=cfg['mean_floor_T']*1000-1e-9,
                    minimum_gap_mm=cfg['layout']['minimum_inner_clearance_mm'],geometry_guard=cfg['geometry_guard'],utc=utc(),
                    mesh_timing_s=geom['timing_s'],setup_backend=setup_backend,adjoint_setup_backend=adjoint_setup_backend,setup=result['setup'],
                    CPU_fallback_allowed=False,timing_note='Guest timings are diagnostic; use Windows host markers for wall time')
                dump(ROOT/'fit_result.json',m);ev.emit('field_evaluation_complete',mean_mT=m['mean_mT'],J=m['J'])
            else:
                mesh=ng.Mesh(str(state/'mesh.vol'));fes=ng.H1(mesh,order=request['order'],dirichlet='outer')
                phi=ng.GridFunction(fes);phi.Load(str(state/'potential.sol'))
                with np.load(state/'ROI.npz') as saved:
                    samples={key:saved[key] for key in saved.files}
                r=gradient(mesh,fes,cfg,phi,backend='gpu',emit=ev.emit,compare_cpu=args.mode=='validate-gradient',mapped_points=samples,
                           setup_backend=adjoint_setup_backend,markers=ev.markers)
                m=json.loads((ROOT/'fit_result.json').read_text())
                delta_J=abs(r['values']['J']-m['J']);delta_mean=abs(r['values']['mean_T']-m['mean_mT']*.001)
                if delta_J>=1e-12 or delta_mean>=1e-12:
                    raise RuntimeError(f'Forward/adjoint objective mismatch: J={delta_J}, mean_T={delta_mean}')
                dump(ROOT/('gradient_validation.json' if args.mode=='validate-gradient' else 'gradient.json'),r)
                ev.emit('gradient_complete',seconds=r['total_s'])
    except BaseException:
        dump(ev.folder/'failure.json',dict(error=traceback.format_exc()));raise
    finally:ev.close()

if __name__=='__main__':main()
