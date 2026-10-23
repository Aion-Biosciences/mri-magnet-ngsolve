"""Sequential CPU resource trials; only FD pair runs two independent processes."""
import os,time,sys,subprocess,json
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
PY=sys.executable;SCRIPT=ROOT/'code/angle_shape.py'
def start(tag,threads,mode,model,delta):
    f=(ROOT/'logs'/f'{tag}.log').open('x',encoding='utf-8')
    cmd=[PY,'-B','-u','-X','utf8',str(SCRIPT),'--tag',tag,'--threads',str(threads),'--mode',mode,'--model',model,'--delta',*[str(x) for x in delta]]
    p=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    return p,f
def finish(p,f,tag):
    rc=p.wait();f.close()
    if rc:raise RuntimeError(f'{tag} exit={rc}')
    return json.loads((ROOT/'results'/tag/'result.json').read_text())
def main():
    production=json.loads((ROOT/'results/production_cold_8/result.json').read_text());g=np.array(production['gradient']['gradient_per_rad']);delta=-.001*g/np.linalg.norm(g)
    results={}
    # Same nearby physical angle vector; both load exactly the same baseline phi.
    for nt in [8,1]:
        tag=f'production_nearby_{nt}';t=time.perf_counter();p,f=start(tag,nt,'benchmark','depth60_boundary480_p4',delta);r=finish(p,f,tag)
        results[tag]={'external_wall_s':time.perf_counter()-t,'result':r};print(json.dumps({'event':'CPU_thread_trial_complete','tag':tag,'wall_s':results[tag]['external_wall_s'],'forward_s':r['base']['wall_s'],'gradient_s':r['gradient']['wall_s'],'CV_ppm':r['base']['CV_ppm']}),flush=True)
        (ROOT/'results/CPU_limited_comparison.json').write_text(json.dumps(results,indent=2))
    serial=[];t=time.perf_counter()
    for sign in [1,-1]:
        tag=f'FD_serial8_{"plus" if sign==1 else "minus"}';p,f=start(tag,8,'evaluate','depth60_coarse_p2',[sign*.00025,0,0,0]);serial.append(finish(p,f,tag))
    serial_s=time.perf_counter()-t
    jobs=[];t=time.perf_counter()
    for sign in [1,-1]:
        tag=f'FD_parallel4_{"plus" if sign==1 else "minus"}';p,f=start(tag,4,'evaluate','depth60_coarse_p2',[sign*.00025,0,0,0]);jobs.append((p,f,tag))
    parallel=[finish(*j) for j in jobs];parallel_s=time.perf_counter()-t
    pair={'serial_2x8threads_wall_s':serial_s,'parallel_2process_x4threads_wall_s':parallel_s,'speedup':serial_s/parallel_s,'serial':serial,'parallel':parallel,'scope':'One central FD component pair on p2, ext160. Both include new process startup, mesh load/FES/ROI/basis preparation, warm-nearby solve and output. Total NGSolve thread budget 8 in both. No extrapolation to p4 throughput.'}
    (ROOT/'results/FD_process_comparison.json').write_text(json.dumps(pair,indent=2));print(json.dumps({k:v for k,v in pair.items() if k not in ['serial','parallel']}),flush=True)
if __name__=='__main__':main()
