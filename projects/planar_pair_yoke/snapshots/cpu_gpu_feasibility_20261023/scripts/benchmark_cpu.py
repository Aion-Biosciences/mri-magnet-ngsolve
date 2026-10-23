"""Sequential, isolated measurements. Does not execute an optimizer or modify originals."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
import argparse,json,time,threading,hashlib,shutil,sys,traceback,ctypes
from contextlib import nullcontext
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CASE=ROOT/'case_copy'
SOURCE=ROOT.parent/'A60_stage2_angle_x_height12_ROI10x2_opt30_20261022'
sys.path.insert(0,str(CASE/'code'))
import psutil
import numpy as np
import ngsolve as ng
from mesh_kernel import geometry
from case_spec import read_case,layout
from profile_evaluator import ProfiledEvaluator
from evaluate_stage2 import resource_policy
from objective import value_and_derivative

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def save(path,data):path.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n',encoding='utf-8')
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def stamp():return datetime.now(timezone.utc).isoformat()

def blas_threads():
    found=[]
    site=Path(np.__file__).resolve().parent.parent
    for folder in [site/'numpy.libs',site/'scipy.libs']:
        for dll in folder.glob('*openblas*.dll'):
            lib=ctypes.CDLL(str(dll))
            for name in ['scipy_openblas_get_num_threads64_','scipy_openblas_get_num_threads','openblas_get_num_threads64_','openblas_get_num_threads']:
                try:fn=getattr(lib,name)
                except AttributeError:continue
                fn.restype=ctypes.c_int;fn.argtypes=[]
                found.append({'library':str(dll),'getter':name,'threads':int(fn())});break
    return found

class Memory:
    def __init__(self):self.proc=psutil.Process();self.stop=threading.Event();self.samples=[]
    def _run(self):
        while not self.stop.wait(.1):
            m=self.proc.memory_info();self.samples.append((m.rss,getattr(m,'private',0),self.proc.num_threads()))
    def __enter__(self):self.thread=threading.Thread(target=self._run,daemon=True);self.thread.start();return self
    def __exit__(self,*args):self.stop.set();self.thread.join()
    def result(self):
        m=self.proc.memory_info()
        return {'native_peak_working_set_bytes':getattr(m,'peak_wset',None),'native_peak_pagefile_commit_bytes':getattr(m,'peak_pagefile',None),'sampled_peak_rss_bytes':max((x[0] for x in self.samples),default=m.rss),'sampled_peak_private_bytes':max((x[1] for x in self.samples),default=getattr(m,'private',0)),'sample_interval_s':.1,'samples':len(self.samples),'max_process_threads_observed':max((x[2] for x in self.samples),default=self.proc.num_threads()),'current_rss_bytes':m.rss,'current_private_bytes':getattr(m,'private',None)}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--tag',required=True);parser.add_argument('--scale',choices=['coarse','production'],default='coarse');parser.add_argument('--threads',type=int,default=1);parser.add_argument('--task-manager',action='store_true');parser.add_argument('--repeats',type=int,default=2);args=parser.parse_args()
    assert args.threads in [1,2,4,8] and args.repeats in [1,2,3]
    assert args.tag.replace('_','').isalnum()
    out=ROOT/'results'/args.tag;out.mkdir(exist_ok=False)
    if psutil.virtual_memory().available<6*1024**3:raise RuntimeError('Less than 6 GiB RAM available; benchmark not started')
    ng.SetNumThreads(args.threads);policy=resource_policy();cfg=read_case()
    final=read(SOURCE/'checkpoints/accepted_030/checkpoint.json');prev=read(SOURCE/'checkpoints/accepted_029/checkpoint.json')
    target=np.asarray(final['design_physical']);create_mesh_s=None;mesh_copy_s=0.
    meshes=ROOT/'results/benchmark_meshes';meshes.mkdir(exist_ok=True)
    solution=None
    if args.scale=='coarse':
        base=target.copy();meshpath=meshes/'coarse_h2p6.vol'
        if not meshpath.exists():
            assert args.threads==1 and not args.task_manager,'Create the common coarse mesh under the baseline policy first'
            t=time.perf_counter();mesh,areas=geometry(cfg,layout(cfg,np.rad2deg(base[:4]),base[4:8]*1000,base[8:]*1000),.960,2.6);create_mesh_s=time.perf_counter()-t;mesh.ngmesh.Save(str(meshpath));del mesh
            save(meshes/'coarse.json',{'mesh_creation_s':create_mesh_s,'sha256':digest(meshpath),'h_factor':2.6,'physical_design':base.tolist(),'areas_m2':areas,'threads':args.threads})
    else:
        base=np.asarray(final['base_design_physical']);assert final['mesh_sha256']==prev['mesh_sha256']
        t=time.perf_counter();meshpath=meshes/'production_epoch7.vol'
        if not meshpath.exists():shutil.copyfile(Path(final['mesh_path']),meshpath)
        assert digest(meshpath)==final['mesh_sha256']
        solution=meshes/'previous_accepted029.sol'
        if not solution.exists():shutil.copyfile(SOURCE/'checkpoints/accepted_029/solution.sol',solution)
        assert digest(solution)==prev['solution_sha256'];mesh_copy_s=time.perf_counter()-t
    result={'tag':args.tag,'started_utc':stamp(),'scale':args.scale,'NGSolve_threads':args.threads,'TaskManager':args.task_manager,'BLAS_environment_threads':1,'BLAS_runtime_threads':blas_threads(),'CPU_affinity':psutil.Process().cpu_affinity(),'policy':policy,'repeats':args.repeats,'warmup':'Imports/form and evaluation-operator setup precede timed evaluations. No excluded nonlinear warm-up; coarse repeats each start from zero. Production starts from the same saved previous accepted solution; no prior tangent predictor is restored.','mesh_path':str(meshpath.relative_to(ROOT)),'mesh_sha256':digest(meshpath),'mesh_creation_s':create_mesh_s,'mesh_copy_s':mesh_copy_s,'records':[],'optimization_iterations_started':0,'benchmark_code_sha256':{p.name:digest(p) for p in [Path(__file__),Path(__file__).with_name('profile_evaluator.py')]}}
    save(out/'request.json',result)
    try:
        with Memory() as memory:
            with ng.TaskManager() if args.task_manager else nullcontext():
                result['active_NGSolve_threads']=ng.GetNumThreads()
                t=time.perf_counter();ev=ProfiledEvaluator(meshpath,solution,base,epoch=900,h_factor=2.6 if args.scale=='coarse' else .65)
                result['setup']={'total_s':time.perf_counter()-t,'mesh_load_s':ev.mesh_s,'ROI_operator_s':ev.operator_s,'map_setup_s':ev.map_setup_s,'profile_seconds':dict(ev.seconds),'ndof':ev.fes.ndof,'elements':ev.mesh.ne,'ROI_points':len(ev.weights),'operator_nnz':ev.G.nnz}
                ref=None
                if args.scale=='production':
                    ref=ng.GridFunction(ev.fes);ref.Load(str(SOURCE/'checkpoints/accepted_030/solution.sol'))
                    reference_vectors=(ev.G@ref.vec.FV().NumPy()).reshape((-1,2))
                for i in range(args.repeats):
                    if solution:ev.u.Load(str(solution))
                    ev.predictor=None;before=dict(ev.seconds);counts=dict(ev.calls);system0=psutil.cpu_times();cpu0=psutil.Process().cpu_times();t=time.perf_counter()
                    state=ev.solve_state(target,label=args.tag,cold=args.scale=='coarse')
                    tr=time.perf_counter();J,metrics,vectors=ev.metrics();roi_s=time.perf_counter()-tr
                    grad,gradient_timing,_=ev.gradient(vectors,tangents=True);elapsed=time.perf_counter()-t;cpu1=psutil.Process().cpu_times();system1=psutil.cpu_times()
                    profile={k:v-before.get(k,0) for k,v in ev.seconds.items() if v-before.get(k,0)>0};calls={k:v-counts.get(k,0) for k,v in ev.calls.items() if v-counts.get(k,0)>0}
                    scale=np.array([1.]*4+[.001]*8);scaled=grad*scale;tg=np.array(gradient_timing['tangent_grad'])*scale
                    rec={'repeat':i+1,'utc':stamp(),'evaluation_wall_s':elapsed,'process_CPU_s':cpu1.user+cpu1.system-cpu0.user-cpu0.system,'state':state,'ROI_s':roi_s,'gradient_timing':gradient_timing,'profile_seconds':profile,'profile_calls':calls,'metrics':metrics,'gradient_per_rad_then_m':grad.tolist(),'scaled_tangent_adjoint_relative_L2':float(np.linalg.norm(tg-scaled)/np.linalg.norm(scaled))}
                    system_busy=system1.user+system1.system-system0.user-system0.system
                    other=max(0.,system_busy-rec['process_CPU_s'])/elapsed
                    rec['concurrent_load']={'system_busy_cpu_seconds':system_busy,'own_cpu_seconds':rec['process_CPU_s'],'mean_system_busy_logical_cores':system_busy/elapsed,'mean_other_busy_logical_cores_estimate':other,'mean_system_busy_percent':100*system_busy/elapsed/psutil.cpu_count(),'method':'Delta host user+system CPU time minus this process CPU time, divided by wall time; includes other software and system work; process identities not collected. No CPU affinity pinning.','screening_other_busy_cores_threshold':2.,'background_load_screen_passed':other<=2.}
                    if ref is not None:
                        _,refmetrics=value_and_derivative(reference_vectors,ev.weights);delta=vectors-reference_vectors
                        rec['saved_reference_comparison']={'RMS_difference_ppm':metrics['RMS_ppm']-refmetrics['RMS_ppm'],'max_abs_Bx_Bz_difference_T':np.max(abs(delta),axis=0).tolist(),'B_vector_relative_L2':float(np.linalg.norm(delta)/np.linalg.norm(reference_vectors)),'scaled_gradient_relative_L2':float(np.linalg.norm((grad-np.array(final['record']['gradient_per_rad_then_m']))*scale)/np.linalg.norm(np.array(final['record']['gradient_per_rad_then_m'])*scale)),'saved_optimizer_RMS_ppm':final['record']['RMS_ppm']}
                    t=time.perf_counter();np.savez_compressed(out/f'ROI_{i+1}.npz',B=vectors,weights=ev.weights,gradient=grad);ev.u.Save(str(out/f'solution_{i+1}.sol'));rec['field_solution_output_s']=time.perf_counter()-t
                    result['records'].append(rec);result['memory']=memory.result();save(out/'result.json',result)
                    print(json.dumps({'event':'benchmark_evaluation','tag':args.tag,'repeat':i+1,'wall_s':elapsed,'Newton_updates':state['Newton_updates'],'residual':state['final_relative_residual'],'RMS_ppm':metrics['RMS_ppm'],'tangent_adjoint_relative_L2':rec['scaled_tangent_adjoint_relative_L2'],'peak_rss_GiB':result['memory']['sampled_peak_rss_bytes']/1024**3}),flush=True)
        result['memory']=memory.result();result['completed_utc']=stamp();result['complete']=True;save(out/'result.json',result)
        print(json.dumps({'event':'benchmark_complete','tag':args.tag,'ndof':result['setup']['ndof'],'elements':result['setup']['elements'],'setup_s':result['setup']['total_s']}),flush=True)
    except BaseException as exc:
        result['failed_utc']=stamp();result['error']=str(exc);save(out/'failure.json',result);(out/'failure.log').write_text(traceback.format_exc(),encoding='utf-8');raise

if __name__=='__main__':main()
