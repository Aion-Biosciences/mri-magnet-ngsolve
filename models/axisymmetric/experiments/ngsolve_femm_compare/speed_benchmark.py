"""Measure isolated forward solves and concurrent load; never stop other work."""
from pathlib import Path
import os,json,time,subprocess,shutil,statistics,platform,sys
import psutil
BASE=Path(__file__).parent;OUT=BASE/'speed';OUT.mkdir(exist_ok=True)

def monitor(proc,timeout=1800):
    target=psutil.Process(proc.pid);system=[];seen={};peak=0;maxthreads={};last=0;t0=time.perf_counter();psutil.cpu_percent(None);observer0=sum(psutil.Process().cpu_times()[:2]);procs=[target]
    while proc.poll() is None:
        now=time.perf_counter()
        if now-t0>timeout:raise RuntimeError(f'Measurement timeout; own PID {proc.pid} remains recorded')
        if now-last>1:
            try:procs=[target]+target.children(recursive=True)
            except psutil.Error:procs=[]
        rss=0;ids={p.pid for p in procs}
        for p in procs:
            try:
                rss+=p.memory_info().rss;name=p.name();maxthreads[name]=max(maxthreads.get(name,0),p.num_threads());c=p.cpu_times();seen[p.pid]={'name':name,'cpu_s':c.user+c.system}
            except psutil.Error:pass
        peak=max(peak,rss)
        if now-last>1:
            competing=[]
            for p in psutil.process_iter(['pid','name']):
                if p.pid in ids or p.pid==os.getpid():continue
                name=(p.info['name'] or '').lower()
                if any(k in name for k in ['python','femm','fkn','class','spice','ngsolve']):
                    try:c=p.cpu_times();mem=p.memory_info();competing.append({'pid':p.pid,'name':p.info['name'],'cpu_s':c.user+c.system,'rss':mem.rss})
                    except psutil.Error:pass
            system.append({'elapsed_s':now-t0,'system_cpu_percent':psutil.cpu_percent(None),'available_memory':psutil.virtual_memory().available,'competing_processes':competing});last=now
        time.sleep(.5)
    return {'wall_s':time.perf_counter()-t0,'returncode':proc.returncode,'peak_tree_rss_bytes':peak,'observed_max_threads_by_executable':maxthreads,'observed_process_cpu':seen,'system_load':system,'observer_cpu_s':sum(psutil.Process().cpu_times()[:2])-observer0,'poll_resolution_s':.5}

class Attached:
    def __init__(self,pid):self.pid=pid;self.returncode=None
    def poll(self):
        if not psutil.pid_exists(self.pid):self.returncode=0
        return self.returncode

def femm_repeat(k):
    dest=OUT/f'femm_repeat_{k}';dest.mkdir(exist_ok=True)
    if (dest/'measurement.json').exists():return json.loads((dest/'measurement.json').read_text())
    source=BASE/'diagnosis/femm_steel_graded_L3840_h0.125_n7_H40'
    old=str(source).replace('\\','/');new=str(dest).replace('\\','/')
    lua=(source/'run.lua').read_text().replace(old,new);shutil.copy2(source/'points.txt',dest/'points.txt')
    mark=lambda name:f'f=openfile("{new}/{name}","w");write(f,"1");closefile(f)'
    lua=lua.replace('mi_analyze(1)',mark('before_mesh')+'\nmi_createmesh()\n'+mark('after_mesh')+'\nmi_analyze(1)')
    lua=lua.replace('mo_smooth("on")','mo_smooth("on")\n'+mark('after_load'))
    lua=lua.replace('closefile(fi);closefile(fo)','closefile(fi);closefile(fo)\n'+mark('after_roi'))
    (dest/'run.lua').write_text(lua,encoding='ascii')
    si=subprocess.STARTUPINFO();si.dwFlags|=subprocess.STARTF_USESHOWWINDOW;si.wShowWindow=0
    resumed=False
    if (dest/'process.json').exists():
        saved=json.loads((dest/'process.json').read_text());started=saved['start_epoch'];proc=Attached(saved['pid']);resumed=True
    else:
        started=time.time();proc=subprocess.Popen([r'C:\femm42\bin\femm.exe',f'-lua-script={new}/run.lua','-windowhide'],cwd=dest,startupinfo=si,creationflags=0x00004000)
        (dest/'process.json').write_text(json.dumps({'pid':proc.pid,'start_epoch':started}))
    if proc.poll() is None:result=monitor(proc)
    else:result={'returncode':0,'peak_tree_rss_bytes':None,'system_load':[]}
    result['wall_s']=time.time()-started;result['resumed_observer']=resumed;stamp=lambda n:(dest/n).stat().st_mtime
    if result['returncode'] or not (dest/'after_roi').exists():raise RuntimeError(f'FEMM benchmark failed: {dest}')
    result['phases_s']={'startup_geometry':stamp('before_mesh')-started,'mesh':stamp('after_mesh')-stamp('before_mesh'),'assembly_nonlinear_and_mesh_check':stamp('after_solve')-stamp('after_mesh'),'load_solution':stamp('after_load')-stamp('after_solve'),'roi_192_read_evaluate_csv':stamp('after_roi')-stamp('after_load'),'tail':started+result['wall_s']-stamp('after_roi')}
    import numpy as np
    import axisym as a
    pts=np.genfromtxt(BASE/'inputs/D80_H40_flat/femm_192.csv',names=True,delimiter=',');f=np.genfromtxt(dest/'field.csv',names=True,delimiter=',');axis=np.genfromtxt(dest/'axis.csv',names=True,delimiter=',')
    result['metrics'],resid=a.fit_metrics(pts,f['Br_T'],f['Bz_T'],abs(axis[-1]['Bz_T']),40)
    ref=np.load(BASE/'results/D80_H40_flat_finite_L3.84_h0.25/field_192.npz');w=pts['weight_mm3']/pts['weight_mm3'].sum();result['residual_difference_rms_ppm']=float(np.sqrt(w@((resid-ref['residual_ppm'])**2)))
    result['nodes_elements']=(dest/'mesh.txt').read_text();result['repeat']=k;result['degree']=1;result['nonlinear_iterations']='not exposed by native FEMM CLI or saved answer';result['thread_note']='Native fkn observed thread count; NGSolve explicitly SetNumThreads(1), BLAS/OMP 1.'
    (dest/'measurement.json').write_text(json.dumps(result,indent=2));print(json.dumps({'femm_repeat':k,'wall_s':result['wall_s'],'phases':result['phases_s'],'peak_MiB':(result['peak_tree_rss_bytes'] or 0)/2**20}),flush=True)
    return result

if __name__=='__main__':
    # Avoid overlap with our last boundary check, leaving all external applications alone.
    waitfile=BASE/'diagnosis/femm_steel_iabc_L192_h0.125_n7_H40_air0.5/process.json'
    if waitfile.exists():
        pid=json.loads(waitfile.read_text())['pid']
        while psutil.pid_exists(pid):
            try:
                if not any('femm_steel_iabc_L192_h0.125_n7_H40_air0.5' in v for v in psutil.Process(pid).cmdline()):break
            except psutil.Error:break
            time.sleep(.5)
    (OUT/'machine.json').write_text(json.dumps({'host':platform.node(),'platform':platform.platform(),'processor':platform.processor(),'logical_cpus':psutil.cpu_count(),'physical_cores':psutil.cpu_count(logical=False),'ram_bytes':psutil.virtual_memory().total,'python':sys.version,'psutil':psutil.__version__,'priority':'Below Normal; no affinity changes','measurement_policy':'2 independent FEMM repeats, 3 NGSolve repeats; all ROI n192; same finite rectangle L3.84m, exact same flat geometry/materials; unrelated applications continue.'},indent=2))
    proc=subprocess.Popen([sys.executable,str(BASE/'speed_ng_worker.py')],cwd=BASE,stdout=(OUT/'ng_stdout.txt').open('w'),stderr=(OUT/'ng_stderr.txt').open('w'),creationflags=0x00004000)
    measurement=monitor(proc);(OUT/'ng_process_measurement.json').write_text(json.dumps(measurement,indent=2));assert proc.returncode==0
    for k in [1,2,3]:femm_repeat(k)
