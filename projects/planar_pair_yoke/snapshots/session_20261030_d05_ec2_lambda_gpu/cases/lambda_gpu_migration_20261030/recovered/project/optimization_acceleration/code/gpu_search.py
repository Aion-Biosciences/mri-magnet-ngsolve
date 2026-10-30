"""Original SLSQP policy with GPU fields and cached two-RHS adjoints."""
import os,json,time,shutil,subprocess,sys,threading
from pathlib import Path
import numpy as np
import psutil
from run_optimize_cpu import Search,PracticalStop,save,utc,R
from design3d import build,valid

WORKER_FILES=['evaluate_gpu_candidate.py','adjoint_runtime.py','accelerated_solver.py','adjoint.py',
    'forward3d.py','geometry3d.py','material_inverse.py','roi_objective.py','design3d.py','outer_geometry.py','case_spec.py']

def prepare_field(folder,x,spec,template):
    folder.mkdir(exist_ok=False)
    for n in ('config','code','results','logs','tmp','cache'):(folder/n).mkdir()
    for name in WORKER_FILES:shutil.copy2(R/'code'/name,folder/'code'/name)
    shutil.copytree(R/'inputs_2d',folder/'inputs_2d')
    save(folder/'config/case3d.json',build(template,x,spec['mean_floor_T']))
    save(folder/'config/geometry_template.json',template)
    save(folder/'request.json',dict(x_rad=list(x),order=4,scale=1.3,extent=480.,threads=spec['worker_threads'],backend='gpu'))

def worker(folder,mode,spec,on_start=lambda p:None,on_finish=lambda:None):
    env=dict(os.environ);env.update(TMPDIR=str(folder/'tmp'),XDG_CACHE_HOME=str(folder/'cache'),PYTHONDONTWRITEBYTECODE='1')
    start=time.monotonic();peak=0
    with (folder/f'logs/{mode}.log').open('x') as log:
        p=subprocess.Popen([sys.executable,'-u','-B',str(folder/'code/evaluate_gpu_candidate.py'),'--mode',mode],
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
    def monitor(self):
        while not self.stop.wait(5):
            with self.lock:workers=dict(self.active);stage=self.stage;last=self.last_numerical
            states=[]
            for label,v in workers.items():
                p=Path(v['folder'])/'results'/v['mode']/'status.json'
                try:states.append(dict(label=label,pid=v['pid'],status=json.loads(p.read_text()) if p.exists() else None))
                except (OSError,json.JSONDecodeError):pass
            save(R/'heartbeat.json',dict(heartbeat_utc=utc(),stage=stage,last_numerical_event_utc=last,elapsed_s=time.monotonic()-self.started,
                workers=states,available_memory_bytes=psutil.virtual_memory().available,note='Heartbeat is not numerical progress'))
    def launch(self,folder,mode):
        def start(p):
            with self.lock:self.active[folder.name]=dict(pid=p.pid,folder=str(folder),mode=mode)
        def finish():
            with self.lock:self.active.pop(folder.name,None)
        return worker(folder,mode,self.spec,start,finish)
    def evaluate(self,x,label,settings=None):
        if settings:raise NotImplementedError('Independent final validation uses the validation driver')
        x=np.asarray(x,float);key=self.key(x)
        if not valid(self.template,x):raise ValueError('Invalid polygon geometry rejected before FEM')
        with self.lock:
            if key in self.cache:return self.cache[key]
        if (R/'STOP').exists():raise PracticalStop('Explicit stop before a new evaluation')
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
        self.emit('evaluation_complete',label=label,mean_mT=row['mean_mT'],weighted_RMS_ppm=row['weighted_RMS_ppm'],minimum_gap_mm=row['minimum_gap_mm'],wall_s=seconds)
        return row
    def gradient(self,x):
        key=self.key(x)
        if key in self.derivatives:return self.derivatives[key]
        center=self.evaluate(x,'center');folder=Path(center['source_folder'])
        self.emit('adjoint_gradient',center_mean_mT=center['mean_mT'],center_weighted_RMS_ppm=center['weighted_RMS_ppm'])
        if not (folder/'gradient.json').exists():self.launch(folder,'gradient')
        r=json.loads((folder/'gradient.json').read_text());assert r['complete']
        assert np.max(np.abs(np.asarray(r['angles10_rad'])-x))<1e-11
        g=np.asarray(r['gradients_per_radian']['J']);gm=np.asarray(r['gradients_per_radian']['mean_T'])
        self.calls+=1;self.derivatives[key]=(g,gm)
        save(R/'results/last_gradient.json',dict(utc=utc(),x_rad=list(x),center=center,gradient_J_per_rad=g.tolist(),gradient_mean_T_per_rad=gm.tolist(),
            method='Two RHS implicit adjoint, local ALE shape derivative on current fresh mesh',details=str(folder/'gradient.json')))
        self.emit('gradient_complete',center_mean_mT=center['mean_mT'],center_weighted_RMS_ppm=center['weighted_RMS_ppm'])
        return g,gm

def main():
    s=GPUSearch()
    try:s.optimize()
    except BaseException as e:
        import traceback
        save(R/'results/failure.json',dict(utc=utc(),error=repr(e),traceback=traceback.format_exc()));s.emit('failed',error=repr(e));raise
    finally:s.close()

if __name__=='__main__':main()
