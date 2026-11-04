"""One fresh-mesh CUDA field or a two-RHS gradient from its converged state."""
import argparse,gc,json,os,time,traceback
from pathlib import Path
import numpy as np
import ngsolve as ng
from accelerated_solver import Events,ROOT,solve
from geometry3d import make_geometry
from forward3d import dump,utc,field,evaluate
from material_inverse import InverseSteel
from adjoint_runtime import gradient
from setup_runtime import CHOICES
from persistent_worker import PROTOCOL,atomic_json,configuration_identity,validate_sources
import psutil

def load_request(args):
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
    if request.get('resident_csr') is not True or request.get('residual_reuse') is not True:
        raise ValueError('Production request must explicitly enable resident CSR and residual reuse')
    if os.environ.get('NGSOLVE_RESIDENT_CSR')!='1':
        raise RuntimeError('Production worker requires NGSOLVE_RESIDENT_CSR=1; silent ablation is forbidden')
    ng.SetNumThreads(request['threads'])
    return request,cfg


def execute(mode,args,context=None):
    start=time.perf_counter();request,cfg=load_request(args)
    setup_backend=request['setup_backend'];adjoint_setup_backend=request['adjoint_setup_backend']
    ev=Events(ROOT/'results'/mode)
    try:
        with ng.TaskManager():
            state=ROOT/'results/field'
            if mode=='field':
                ev.emit('geometry');mesh,geom=make_geometry(cfg,request['extent'],request['scale'],ev.emit)
                mesh.ngmesh.Save(str(ev.folder/'mesh.vol'));dump(ev.folder/'geometry.json',geom)
                fes=ng.H1(mesh,order=request['order'],dirichlet='outer')
                if fes.ndof>2500000:raise RuntimeError('DOF limit exceeded')
                phi,result=solve(mesh,fes,cfg,backend='gpu',events=ev,setup_backend=setup_backend,context_out=context,
                                 reuse_residual=request['residual_reuse'])
                if context is not None:
                    context['source_identity']=configuration_identity(ROOT)
                    context['source_folder']=str(ROOT.resolve())
                    if 'roi_samples' not in context:
                        with np.load(state/'ROI.npz') as saved:
                            context['roi_samples']={key:saved[key] for key in saved.files}
                B=field(mesh,phi,cfg,InverseSteel());center=np.asarray(B(mesh(*(np.asarray(cfg['ROI']['center_xyz_mm'])*.001))))
                zs=np.linspace(20,50,301);pts=np.c_[zs*0,zs*0,zs];axis=evaluate(B,mesh,pts)
                np.savetxt(ev.folder/'axis.csv',np.c_[zs,axis*1000,np.linalg.norm(axis,axis=1)*1000],delimiter=',',header='z_mm,Bx_mT,By_mT,Bz_mT,Bnorm_mT',comments='')
                m=dict(result['metrics']);m.update(center_mT=float(np.linalg.norm(center)*1000),center_Bxyz_mT=(center*1000).tolist(),
                    angles_rad=request['x_rad'],angles_deg=np.rad2deg(request['x_rad']).tolist(),depth_mm=cfg['depth_mm'],
                    DOF=fes.ndof,nonlinear_residual=result['nonlinear_relative_residual'],timing_s=result['timing_s'],
                    total_s=time.perf_counter()-start,Newton_updates=result['Newton_updates'],CG_iterations=result['CG_iterations'],
                    BDDC_refreshes=sum(r['BDDC_refreshed'] for r in result['history']),source_folder=str(ROOT),
                    accuracy={key:request[key] for key in ('order','scale','extent')},mean_floor_T=cfg['mean_floor_T'],
                    mean_margin_mT=m['mean_mT']-cfg['mean_floor_T']*1000,mean_feasible=m['mean_mT']>=cfg['mean_floor_T']*1000-1e-9,
                    minimum_gap_mm=cfg['layout']['minimum_inner_clearance_mm'],geometry_guard=cfg['geometry_guard'],utc=utc(),
                    mesh_timing_s=geom['timing_s'],setup_backend=setup_backend,adjoint_setup_backend=adjoint_setup_backend,setup=result['setup'],
                    CPU_fallback_allowed=False,retained_for_on_demand_gradient=context is not None,
                    residual_reuse=result.get('residual_reuse'),
                    timing_note='Guest timings are diagnostic; use Windows host markers for wall time')
                dump(ROOT/'fit_result.json',m);ev.emit('field_evaluation_complete',mean_mT=m['mean_mT'],J=m['J'])
            else:
                shared=context if context and 'phi' in context else None
                if shared is not None:
                    if shared.get('source_identity')!=configuration_identity(ROOT) or shared.get('source_folder')!=str(ROOT.resolve()):
                        raise RuntimeError('Retained field source/configuration identity mismatch')
                    if shared['cfg_snapshot']!=json.dumps(cfg,sort_keys=True,separators=(',',':'),allow_nan=False):
                        raise RuntimeError('Retained field physical configuration mismatch')
                    mesh,fes,phi,cfg=(shared[k] for k in ('mesh','fes','phi','cfg'))
                    samples=shared['roi_samples']
                    ev.emit('retained_forward_context',exact_final_tangent_refresh_required=True)
                else:
                    ev.emit('saved_state_reload',reason='No live forward context for this requested design')
                    mesh=ng.Mesh(str(state/'mesh.vol'));fes=ng.H1(mesh,order=request['order'],dirichlet='outer')
                    phi=ng.GridFunction(fes);phi.Load(str(state/'potential.sol'))
                    with np.load(state/'ROI.npz') as saved:
                        samples={key:saved[key] for key in saved.files}
                r=gradient(mesh,fes,cfg,phi,backend='gpu',emit=ev.emit,compare_cpu=mode=='validate-gradient',mapped_points=samples,
                           setup_backend=adjoint_setup_backend,markers=ev.markers,shared_context=shared)
                m=json.loads((ROOT/'fit_result.json').read_text())
                delta_J=abs(r['values']['J']-m['J']);delta_mean=abs(r['values']['mean_T']-m['mean_mT']*.001)
                if delta_J>=1e-12 or delta_mean>=1e-12:
                    raise RuntimeError(f'Forward/adjoint objective mismatch: J={delta_J}, mean_T={delta_mean}')
                dump(ROOT/('gradient_validation.json' if mode=='validate-gradient' else 'gradient.json'),r)
                ev.emit('gradient_complete' if r['complete'] else 'partial_adjoint_at_CAD_boundary',seconds=r['total_s'],boundary_fd_columns=r.get('boundary_fd_columns',[]))
    except BaseException:
        dump(ev.folder/'failure.json',dict(error=traceback.format_exc()));raise
    finally:ev.close()


def serve(args):
    session=Path(args.serve).resolve()
    if not session.is_relative_to((ROOT/'ipc').resolve()):
        raise ValueError('Worker command directory must be inside this prepared candidate')
    control=json.loads((session/'session.json').read_text())
    identity=configuration_identity(ROOT)
    if control.get('protocol')!=PROTOCOL or control.get('session')!=session.name or control.get('identity')!=identity:
        raise RuntimeError('Worker session/source identity mismatch')
    validate_sources(ROOT);load_request(args)
    context={};sequence=0;idle_started=time.monotonic()
    atomic_json(session/'ready.json',dict(protocol=PROTOCOL,session=session.name,identity=identity,pid=os.getpid()))
    try:
        while True:
            path=session/'commands'/f'{sequence+1:06d}.json'
            if not path.exists():
                limits=control['limits']
                if not psutil.pid_exists(control['parent_pid']):raise RuntimeError('Worker controller exited')
                if (psutil.Process().memory_info().rss>limits['max_worker_RSS_gib']*2**30 or
                    psutil.virtual_memory().available<limits['memory_reserve_gib']*2**30 or
                    time.monotonic()-idle_started>limits['evaluation_timeout_s']):
                    raise RuntimeError('Idle retained worker resource/time guard')
                time.sleep(.1);continue
            command=json.loads(path.read_text());sequence+=1
            expected=dict(protocol=PROTOCOL,session=session.name,identity=identity,sequence=sequence)
            if any(command.get(k)!=v for k,v in expected.items()) or configuration_identity(ROOT)!=identity:
                raise RuntimeError('Worker command/source identity mismatch')
            mode=command.get('mode')
            if mode not in ('field','gradient','validate-gradient','close'):raise ValueError('Unsupported worker command')
            try:
                if mode=='close':context.clear();gc.collect()
                else:execute(mode,args,context)
                atomic_json(session/'receipts'/path.name,dict(**command,complete=True,pid=os.getpid(),
                    retained_field=bool(context),shared_context_used=bool(context) and mode in ('gradient','validate-gradient')))
                if mode=='close':break
                idle_started=time.monotonic()
            except BaseException:
                atomic_json(session/'receipts'/path.name,dict(**command,complete=False,error=traceback.format_exc()))
                raise
    except BaseException:
        atomic_json(session/'fatal.json',dict(error=traceback.format_exc(),pid=os.getpid()))
        raise
    finally:
        context.clear();gc.collect()


def main():
    p=argparse.ArgumentParser();p.add_argument('--mode',choices=['field','gradient','validate-gradient'],default='field')
    p.add_argument('--setup-backend',choices=CHOICES)
    p.add_argument('--adjoint-setup-backend',choices=CHOICES)
    p.add_argument('--serve',type=Path)
    args=p.parse_args()
    if args.serve is not None:serve(args)
    else:execute(args.mode,args)

if __name__=='__main__':main()
