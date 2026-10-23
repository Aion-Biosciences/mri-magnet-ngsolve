"""Cold nonlinear FEM on a fresh mesh for each body+magnetization angle candidate."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
import argparse,ctypes,hashlib,json,time,traceback
from pathlib import Path
import numpy as np
import ngsolve as ng
from case_spec import read_case,layout,geometry_signature,canonical_degrees,require_initial_solve_release
from mesh_kernel import geometry,B,magnetic_source
from material_law import SteelLaw,MU0
from native_backend import PointLocationCache
from objective import value_and_derivative
from roi_evaluation import quadrature
from telemetry import ROOT,utc,atomic_json,emit,status
from stop_control import check_stop
ng.SetNumThreads(1)

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def fingerprint():
    names=['case_spec.py','mesh_kernel.py','material_law.py','native_backend.py','objective.py','roi_evaluation.py','evaluate_stage2.py']
    return {name:digest(ROOT/'code'/name) for name in names}

def resource_policy():
    priority=None
    if os.name=='nt':
        k=ctypes.windll.kernel32;k.GetCurrentProcess.restype=ctypes.c_void_p
        k.SetPriorityClass.argtypes=[ctypes.c_void_p,ctypes.c_ulong];k.GetPriorityClass.argtypes=[ctypes.c_void_p]
        handle=k.GetCurrentProcess();assert k.SetPriorityClass(handle,0x4000);priority=int(k.GetPriorityClass(handle));assert priority==0x4000
    return {'ngsolve_threads':ng.GetNumThreads(),'environment_threads':{k:os.environ[k] for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')},'windows_priority_class':priority,'BLAS_actual_thread_count_measured':False}

def solve(mesh,config,theta,tag,heights_mm=None,xs_mm=None):
    check_stop()
    heights=config['geometry_mm']['initial_centers_z_mm'] if heights_mm is None else heights_mm
    xs=config['geometry_mm']['initial_centers_x_mm'] if xs_mm is None else xs_mm
    started=time.perf_counter();fes=ng.H1(mesh,order=config['numerics']['order'],dirichlet='outer');u,v=fes.TnT();g=ng.GridFunction(fes);g.vec[:]=0
    law=SteelLaw(config['steel']['selected'],config['steel']['tail'],config['steel']['tail_transition_T'])
    bu,bv=B(u),B(v);magnitude=ng.sqrt(bu*bu+1e-24);mur=config['magnet']['mur']
    names=[q['name'] for q in layout(config,theta,heights,xs)['solids'] if q['name'].startswith('mag_')]
    nu=mesh.MaterialCF({'steel':law.cf(magnitude)/magnitude,**{name:1/(MU0*mur) for name in names}},default=1/MU0)
    params,sx,sz=magnetic_source(mesh,config,theta)
    for i,x in enumerate(xs):
        pt=mesh(x*.001,heights[i]*.001);actual=np.array([sx(pt),sz(pt)]);expected=config['magnet']['Hc_A_m']*np.array([np.cos(np.deg2rad(theta[i])),np.sin(np.deg2rad(theta[i]))])
        assert np.max(abs(actual-expected))<1e-6
    form=ng.BilinearForm(fes,symmetric=True);form+=(MU0*(nu*bu*bv-sx*bv[0]-sz*bv[1]))*ng.dx(bonus_intorder=6)
    free=np.array(fes.FreeDofs(),dtype=bool);res=g.vec.CreateVector();delta=g.vec.CreateVector();trial=g.vec.CreateVector()
    form.Apply(g.vec,res);scale=float(np.linalg.norm(res.FV().NumPy()[free]));assert scale>0 and np.isfinite(scale)
    setup_s=time.perf_counter()-started;start=time.perf_counter();history=[]
    for iteration in range(config['numerics']['max_iterations']):
        check_stop()
        form.Apply(g.vec,res);norm=float(np.linalg.norm(res.FV().NumPy()[free]));relative=norm/scale
        history.append({'iteration':iteration,'relative_residual':relative})
        status(stage='initial_solve' if tag=='initial' else 'diagnostic_solve',evaluation_tag=tag,Newton_iteration=iteration,relative_residual=relative)
        emit('Newton',tag=tag,iteration=iteration,relative_residual=relative)
        if relative<config['numerics']['nonlinear_relative_residual']:break
        form.AssembleLinearization(g.vec);inverse=form.mat.Inverse(fes.FreeDofs(),inverse='sparsecholesky');delta.data=inverse*res
        old=g.vec.FV().NumPy().copy();alpha=1.
        for backtrack in range(20):
            g.vec.FV().NumPy()[:]=old-alpha*delta.FV().NumPy();form.Apply(g.vec,trial)
            trialnorm=float(np.linalg.norm(trial.FV().NumPy()[free]))
            if trialnorm<norm*(1-1e-4*alpha):break
            alpha*=.5
        else:raise RuntimeError('Nonlinear backtracking failed; no inaccurate objective returned')
        history[-1]['step']=alpha
    else:raise RuntimeError('Nonlinear iteration limit; candidate rejected')
    return fes,g,law,{'setup_s':setup_s,'nonlinear_solve_s':time.perf_counter()-start,'cold_start':True,'Newton_updates':len(history)-1,'history':history,'final_relative_residual':relative}

def evaluate(theta_rad,tag,h_factor=.65,L_mm=960.,reuse=True,heights_mm=None,xs_mm=None):
    check_stop()
    if not tag or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in tag):raise ValueError('Simple unique tag required')
    config=read_case();require_initial_solve_release(config);theta=canonical_degrees(np.rad2deg(theta_rad));plan=layout(config,theta,heights_mm,xs_mm)
    heights=plan['inner_centers_z_mm'];xs=plan['inner_centers_x_mm'];signature=geometry_signature(config,theta,heights,xs)
    request={'theta_deg':theta,'heights_mm':list(heights),'xs_mm':list(xs),'h_factor':float(h_factor),'L_mm':float(L_mm),'geometry_signature':signature,'config_sha256':digest(ROOT/'config/case.json'),'code_sha256':fingerprint()}
    dest=ROOT/'evaluations'/tag
    if dest.exists():
        result=dest/'result.json'
        if not reuse or not result.exists():raise RuntimeError('Existing unfinished/explicit-repeat tag; inspect it instead of overwriting')
        saved=json.loads(result.read_text());assert saved['request']==request,'Cached input/code mismatch'
        for name,sha in saved['artifacts_sha256'].items():assert digest(dest/name)==sha
        emit('saved_evaluation_reused',tag=tag);return saved
    lock=ROOT/'results/active_evaluation.lock'
    descriptor=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    os.write(descriptor,json.dumps({'pid':os.getpid(),'tag':tag,'utc':utc()}).encode());os.close(descriptor)
    try:
        dest.mkdir();atomic_json(dest/'request.json',request);policy=resource_policy();started=time.perf_counter()
        status(stage='meshing',evaluation_tag=tag,theta_deg=theta)
        emit('evaluation_start',tag=tag,theta_deg=theta,h_factor=h_factor,L_mm=L_mm)
        t=time.perf_counter();mesh,areas=geometry(config,plan,L_mm*.001,h_factor);mesh_s=time.perf_counter()-t
        mesh.ngmesh.Save(str(dest/'mesh.vol'));revision=digest(dest/'mesh.vol')
        fes,g,law,state=solve(mesh,config,theta,tag,heights,xs)
        t=time.perf_counter();x,z,w=quadrature(config['ROI'],nradius=100,nangle=400);cache=PointLocationCache(max_bytes=128*1024**2)
        # This cache is freshly created for this mesh; no point search or solution vector crosses geometry changes.
        prepared=cache.prepare(mesh,(x,z),revision,.001);field=B(g);values=cache.evaluate_prepared(field,prepared,mesh,revision)
        J,metric=value_and_derivative(values,w);center=np.asarray(field(mesh(0,.018)),dtype=float)
        roi_s=time.perf_counter()-t;g.Save(str(dest/'solution.sol'));np.savez_compressed(dest/'ROI.npz',B=values,x_mm=x,z_mm=z,weights=w)
        result={'tag':tag,'utc':utc(),'request':request,'shape_angles_deg':theta,'magnetization_angles_deg':theta,'heights_mm':list(heights),'xs_mm':list(xs),'minimum_clearance_mm':plan['minimum_clearance_mm'],'pair_clearances_mm':plan['pair_clearances_mm'],'actual_yoke_gaps_mm':plan['actual_yoke_gaps_mm'],'strengths':[1.]*4,
            **metric,'center_Bx_Bz_T':center.tolist(),'center_Bmag_T':float(np.linalg.norm(center)),
            'sampled_p2p_mean_ppm':float(np.ptp(np.linalg.norm(values,axis=-1))/metric['mean_B_T']*1e6),
            'p2p_is_quadrature_sampled_not_certified':True,'mesh':{'ndof':fes.ndof,'ne':mesh.ne,'areas_m2':areas,'sha256':revision},
            'timing_s':{'mesh':mesh_s,**{k:state[k] for k in ('setup_s','nonlinear_solve_s')},'ROI':roi_s,'total':time.perf_counter()-started},
            'state_solve':state,'resource_policy':policy,'cache_statistics':cache.stats,'new_mesh_and_point_cache':True,
            'optimizer_iterations':0,'optimization_started':False,'fixed_mesh_magnetization_sensitivity_used':False,
            'artifacts_sha256':{name:digest(dest/name) for name in ('mesh.vol','solution.sol','ROI.npz')}}
        atomic_json(dest/'result.json',result)
        with (ROOT/'results/evaluations.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(result)+'\n');f.flush()
        from live_csv import append_record
        append_record(ROOT/'results/evaluations.csv',result,['tag','utc','shape_angles_deg','mean_B_T','RMS_ppm','center_Bmag_T','timing_s'])
        best=ROOT/'checkpoints/best_evaluated.json'
        if not best.exists() or result['relative_variance']<json.loads(best.read_text())['relative_variance']:atomic_json(best,result)
        if tag=='initial':atomic_json(ROOT/'results/initial.json',result)
        status(stage='initial_complete' if tag=='initial' else 'diagnostic_complete',evaluation_tag=tag,RMS_ppm=metric['RMS_ppm'],mean_mT=metric['mean_B_T']*1000,center_mT=result['center_Bmag_T']*1000,total_s=result['timing_s']['total'])
        emit('evaluation_complete',tag=tag,RMS_ppm=metric['RMS_ppm'],mean_mT=metric['mean_B_T']*1000,center_Bx_Bz_mT=(center*1000).tolist(),center_mT=result['center_Bmag_T']*1000,timing_s=result['timing_s'])
        return result
    except BaseException as exc:
        (dest/'failure.log').write_text(traceback.format_exc(),encoding='utf-8');status(stage='evaluation_failed',evaluation_tag=tag,error=str(exc));emit('candidate_rejected',tag=tag,error=str(exc));raise
    finally:lock.unlink()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--tag',required=True);parser.add_argument('--theta-deg',nargs=4,type=float);parser.add_argument('--heights-mm',nargs=4,type=float);parser.add_argument('--xs-mm',nargs=4,type=float);parser.add_argument('--h-factor',type=float,default=.65);parser.add_argument('--L-mm',type=float,default=960.);args=parser.parse_args()
    theta=args.theta_deg if args.theta_deg is not None else read_case()['angles']['initial_deg_left_to_right']
    evaluate(np.deg2rad(theta),args.tag,h_factor=args.h_factor,L_mm=args.L_mm,heights_mm=args.heights_mm,xs_mm=args.xs_mm)
if __name__=='__main__':main()
