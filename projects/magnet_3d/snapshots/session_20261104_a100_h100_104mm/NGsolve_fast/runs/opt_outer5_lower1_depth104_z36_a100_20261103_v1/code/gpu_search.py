"""Original SLSQP policy with GPU fields and cached two-RHS adjoints."""
import os,json,time,shutil,subprocess,sys,threading,hashlib,argparse
from pathlib import Path
import numpy as np
import psutil
from run_optimize_cpu import Search,PracticalStop,save,utc,R
from design3d import build,valid
from persistent_worker import PersistentWorker

WORKER_FILES=['evaluate_gpu_candidate.py','adjoint_runtime.py','accelerated_solver.py','adjoint.py',
    'forward3d.py','geometry3d.py','material_inverse.py','roi_objective.py','design3d.py','design3d_full32.py','outer_geometry.py','case_spec.py',
    'phase_markers.py','setup_runtime.py','cache_bddc.py','libcache_bddc.so',
    'gpu_coarse.py','libgpu_coarse.so','cudss_LICENSE.txt','gpu_assembly.py','gpu_assembly_ext.so',
    'persistent_worker.py','gpu_resident_csr.so']
SETUP_CHOICES=('stock','cached','cudss','gpu-assembly')


def selected_setup(spec,mode='field'):
    choice=spec.get('setup_backend')
    if choice not in SETUP_CHOICES:raise ValueError(f'Explicit supported setup_backend required: {choice!r}')
    adjoint=spec.get('adjoint_setup_backend')
    if adjoint not in SETUP_CHOICES:raise ValueError(f'Explicit supported adjoint_setup_backend required: {adjoint!r}')
    if spec.get('linear_backend','gpu')!='gpu':raise ValueError('This optimizer requires CUDA CG; CPU fallback is forbidden')
    if int(spec['maximum_concurrent_workers'])!=1:raise ValueError('GPU optimization requires one worker')
    if mode not in ('field','gradient','validate-gradient'):raise ValueError(f'Unsupported worker mode: {mode}')
    return choice if mode=='field' else adjoint

def prepare_field(folder,x,spec,template):
    setup_backend=selected_setup(spec)
    adjoint_setup_backend=selected_setup(spec,'gradient')
    for name in WORKER_FILES:
        if not (R/'code'/name).is_file():raise FileNotFoundError(f'Missing worker dependency: {name}')
    folder.mkdir(exist_ok=False)
    for n in ('config','code','results','logs','tmp','cache'):(folder/n).mkdir()
    hashes={}
    for name in WORKER_FILES:
        src=R/'code'/name;dst=folder/'code'/name
        before=hashlib.sha256(src.read_bytes()).hexdigest();shutil.copy2(src,dst)
        after=hashlib.sha256(dst.read_bytes()).hexdigest()
        if before!=after or before!=hashlib.sha256(src.read_bytes()).hexdigest():
            raise RuntimeError(f'Worker source changed during copy: {name}')
        hashes[name]=after
    save(folder/'worker_code_manifest.json',dict(source_run=str(R),files=hashes))
    shutil.copytree(R/'inputs_2d',folder/'inputs_2d')
    save(folder/'config/case3d.json',build(template,x,spec['mean_floor_T']))
    save(folder/'config/geometry_template.json',template)
    save(folder/'request.json',dict(x_rad=list(x),order=spec['order'],scale=spec['scale'],extent=spec['extent'],threads=spec['worker_threads'],
        backend='gpu',setup_backend=setup_backend,adjoint_setup_backend=adjoint_setup_backend,
        BLAS_threads=1,CPU_fallback_allowed=False,persistent_worker_protocol=1,resident_csr=True,residual_reuse=True,
        gradient_policy='on-demand exact final tangent refresh; retain structural caches only'))

def worker(folder,mode,spec,on_start=lambda p:None,on_finish=lambda:None):
    setup_backend=selected_setup(spec)
    adjoint_setup_backend=selected_setup(spec,'gradient')
    request=json.loads((folder/'request.json').read_text())
    if request.get('setup_backend')!=setup_backend or request.get('adjoint_setup_backend')!=adjoint_setup_backend or request.get('backend')!='gpu':
        raise RuntimeError('Worker request and experiment backend disagree')
    env=dict(os.environ);env.update(TMPDIR=str(folder/'tmp'),XDG_CACHE_HOME=str(folder/'cache'),PYTHONDONTWRITEBYTECODE='1',
        NGSOLVE_SETUP_BACKEND=selected_setup(spec,mode),NGSOLVE_RESIDENT_CSR='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
    start=time.monotonic();peak=0
    with (folder/f'logs/{mode}.log').open('x') as log:
        p=subprocess.Popen([sys.executable,'-u','-B',str(folder/'code/evaluate_gpu_candidate.py'),'--mode',mode,
                            '--setup-backend',setup_backend,'--adjoint-setup-backend',adjoint_setup_backend],
            cwd=folder,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
        on_start(p)
        try:
            while p.poll() is None:
                try:peak=max(peak,psutil.Process(p.pid).memory_info().rss)
                except psutil.NoSuchProcess:pass
                if time.monotonic()-start>spec['evaluation_timeout_s'] or peak>spec['max_worker_RSS_gib']*2**30 or psutil.virtual_memory().available<spec['memory_reserve_gib']*2**30:
                    p.terminate();p.wait(timeout=30);raise RuntimeError(f'Worker resource guard: {folder}/{mode}')
                time.sleep(.5)
        finally:on_finish()
    if p.returncode:raise RuntimeError(f'Unconverged/failed {mode}: {folder}')
    return time.monotonic()-start,peak

def baseline():
    spec=json.loads((R/'config/experiment.json').read_text());template=json.loads((R/'config/geometry_template.json').read_text())
    folder=R/'baseline';prepare_field(folder,spec['initial_x_rad'],spec,template)
    seconds,peak=worker(folder,'field',spec)
    row=json.loads((folder/'fit_result.json').read_text());assert row['mean_feasible'] and row['nonlinear_residual']<1e-12
    row.update(wall_s=seconds,peak_RSS_bytes=peak);save(folder/'fit_result.json',row)
    spec.update(initial_J=row['J'],initial_mean_mT=row['mean_mT']);save(R/'config/experiment.json',spec)
    shutil.copy2(folder/'results/field/axis.csv',folder/'axis.csv')
    return row

class GPUSearch(Search):
    def __init__(self):
        spec=json.loads((R/'config/experiment.json').read_text())
        selected_setup(spec)
        if selected_setup(spec)!=selected_setup(spec,'gradient'):
            raise ValueError('Persistent structural reuse requires identical explicit forward/adjoint setup backends')
        self.retained_worker=None
        super().__init__()
    def monitor(self):
        while not self.stop.wait(5):
            with self.lock:workers=dict(self.active);stage=self.stage;last=self.last_numerical
            states=[]
            for label,v in workers.items():
                p=Path(v['folder'])/'results'/v['mode']/'status.json'
                try:states.append(dict(label=label,pid=v['pid'],retained_idle=v.get('retained_idle',False),status=json.loads(p.read_text()) if p.exists() else None))
                except (OSError,json.JSONDecodeError):pass
            save(R/'heartbeat.json',dict(heartbeat_utc=utc(),stage=stage,last_numerical_event_utc=last,elapsed_s=time.monotonic()-self.started,
                workers=states,available_memory_bytes=psutil.virtual_memory().available,note='Heartbeat is not numerical progress'))
    def launch(self,folder,mode):
        folder=Path(folder).resolve()
        request=json.loads((folder/'request.json').read_text())
        if (request.get('setup_backend')!=selected_setup(self.spec) or
            request.get('adjoint_setup_backend')!=selected_setup(self.spec,'gradient') or request.get('backend')!='gpu'):
            raise RuntimeError('Worker request and experiment backends disagree')
        if self.retained_worker is not None and self.retained_worker.folder!=folder:
            self.close_retained_worker()
        def start(p):
            with self.lock:self.active[folder.name]=dict(pid=p.pid,folder=str(folder),mode=mode)
        def finish():
            with self.lock:self.active.pop(folder.name,None)
        if self.retained_worker is None:
            self.retained_worker=PersistentWorker(folder,self.spec,start,finish)
        with self.lock:
            self.active[folder.name].update(mode=mode,retained_idle=False)
        try:
            result=self.retained_worker.run(mode)
        except BaseException:
            self.retained_worker.abort();self.retained_worker=None
            raise
        with self.lock:self.active[folder.name]['retained_idle']=True
        return result
    def close_retained_worker(self):
        previous=self.retained_worker;self.retained_worker=None
        if previous is not None:previous.close()
    def close(self):
        try:self.close_retained_worker()
        finally:super().close()
    def evaluate(self,x,label,settings=None):
        if settings:raise NotImplementedError('Independent final validation uses the validation driver')
        x=np.asarray(x,float);key=self.key(x)
        if not valid(self.template,x):raise ValueError('Invalid polygon geometry rejected before FEM')
        with self.lock:
            if key in self.cache:return self.cache[key]
        if (R/'STOP').exists():raise PracticalStop('Explicit stop before a new evaluation')
        self.close_retained_worker()
        if psutil.virtual_memory().available<self.spec['memory_before_eval_gib']*2**30:raise RuntimeError('Insufficient memory')
        with self.lock:
            self.counter+=1;folder=R/'evaluations'/f'eval_{self.counter:04d}_{key}_{label}'
        prepare_field(folder,x,self.spec,self.template)
        seconds,peak=self.launch(folder,'field')
        row=json.loads((folder/'fit_result.json').read_text());row.update(wall_s=seconds,peak_RSS_bytes=peak,label=label)
        save(folder/'fit_result.json',row)
        with self.lock:
            self.cache[key]=row
            if self.feasible(row) and row['J']<self.best['J']:
                self.best=row;save(R/'results/best_feasible.json',row)
        self.emit('evaluation_complete',label=label,mean_mT=row['mean_mT'],objective_score_ppm=row['objective_score_ppm'],minimum_gap_mm=row['minimum_gap_mm'],wall_s=seconds)
        return row
    def gradient(self,x):
        key=self.key(x)
        if key in self.derivatives:return self.derivatives[key]
        center=self.evaluate(x,'center');folder=Path(center['source_folder'])
        self.emit('adjoint_gradient',center_mean_mT=center['mean_mT'],center_objective_score_ppm=center['objective_score_ppm'])
        if not (folder/'gradient.json').exists():self.launch(folder,'gradient')
        r=json.loads((folder/'gradient.json').read_text())
        if not r['complete']:
            pending=r.get('boundary_fd_columns',[]);assert pending,'Incomplete adjoint with no diagnosed CAD boundary'
            if not (folder/'partial_adjoint.json').exists():save(folder/'partial_adjoint.json',r)
            records=[]
            for j in pending:
                h=np.deg2rad(self.spec['FD_step_deg']);rows={}
                for factor in (.5,1.,2.):
                    point=np.array(x,float);point[j]-=factor*h
                    if not valid(self.template,point):raise RuntimeError('No feasible inward CAD-boundary difference stencil')
                    rows[factor]=self.evaluate(point,f'boundary_fd{j}_{factor}')
                derivatives={}
                for key,metric,unit in [('J','J',1.),('mean_T','mean_mT',.001)]:
                    coarse=(3*center[metric]-4*rows[1.][metric]+rows[2.][metric])*unit/(2*h)
                    fine=(3*center[metric]-4*rows[.5][metric]+rows[1.][metric])*unit/h
                    error=abs(coarse-fine)/max(abs(fine),1e-12)
                    derivatives[key]=dict(coarse=coarse,fine=fine,relative_step_difference=error)
                    if error>=.03:
                        save(folder/'boundary_fd_failure.json',dict(variable=j,derivatives=derivatives))
                        raise RuntimeError('CAD-boundary finite difference not stable at original3% gradient validation gate')
                    r['gradients_per_radian'][key][j]=float(fine)
                records.append(dict(variable=j,h_deg=self.spec['FD_step_deg'],derivatives=derivatives,
                    stencil_sources={str(k):q['source_folder'] for k,q in rows.items()}))
            r.update(complete=True,boundary_fd_validation=records,
                method='Implicit adjoint except CAD topology-boundary outer columns: inward second-order remeshed differences with h/h2 stability check')
            save(folder/'gradient.json',r)
        assert r['complete']
        if r.get('setup',{}).get('backend')!=selected_setup(self.spec,'gradient'):
            raise RuntimeError('Stored gradient was generated by a different setup backend')
        assert np.max(np.abs(np.asarray(r['angles_rad'])-x))<1e-11
        g=np.asarray(r['gradients_per_radian']['J']);gm=np.asarray(r['gradients_per_radian']['mean_T'])
        self.calls+=1;self.derivatives[key]=(g,gm)
        save(R/'results/last_gradient.json',dict(utc=utc(),x_rad=list(x),center=center,gradient_J_per_rad=g.tolist(),gradient_mean_T_per_rad=gm.tolist(),
            method='Two RHS implicit adjoint, local ALE shape derivative on current fresh mesh',details=str(folder/'gradient.json')))
        self.emit('gradient_complete',center_mean_mT=center['mean_mT'],center_objective_score_ppm=center['objective_score_ppm'])
        return g,gm

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--setup-backend',choices=SETUP_CHOICES)
    parser.add_argument('--adjoint-setup-backend',choices=SETUP_CHOICES)
    args=parser.parse_args()
    spec=json.loads((R/'config/experiment.json').read_text());choice=selected_setup(spec)
    if args.setup_backend is not None and args.setup_backend!=choice:
        raise ValueError('CLI setup backend must match the prepared experiment; prepare a new run to change it')
    if args.adjoint_setup_backend is not None and args.adjoint_setup_backend!=selected_setup(spec,'gradient'):
        raise ValueError('CLI adjoint setup backend must match the prepared experiment; prepare a new run to change it')
    s=GPUSearch()
    try:s.optimize()
    except BaseException as e:
        import traceback
        save(R/'results/failure.json',dict(utc=utc(),error=repr(e),traceback=traceback.format_exc()));s.emit('failed',error=repr(e));raise
    finally:s.close()

if __name__=='__main__':main()
