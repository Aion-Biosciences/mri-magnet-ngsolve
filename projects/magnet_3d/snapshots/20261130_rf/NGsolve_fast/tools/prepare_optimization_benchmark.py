"""Prepare the two full benchmark methods; default is a lightweight dry-run."""
import argparse,json,shutil,hashlib
from pathlib import Path
import manage

def main():
    p=argparse.ArgumentParser();p.add_argument('--prepare',action='store_true');p.add_argument('--gpu-name');p.add_argument('--cpu-name')
    args=p.parse_args()
    if not args.prepare:
        print(json.dumps(dict(action='dry-run',new_solves=0,installations=0,
            usage='--prepare --gpu-name UNIQUE_GPU_NAME --cpu-name UNIQUE_CPU_NAME',CPU_workers=2,NGSolve_threads_per_worker=8,GPU_workers=1)));return
    if not args.gpu_name or not args.cpu_name or args.gpu_name==args.cpu_name:raise ValueError('Two distinct new run names required')
    for name in (args.gpu_name,args.cpu_name):
        if manage.checked_run(name).exists():raise ValueError('Existing runs cannot be overwritten')
    for name,workers,method in [(args.gpu_name,1,'gpu-adjoint'),(args.cpu_name,2,'cpu-fd')]:
        info=manage.prepare(name,'local');run=Path(info['run'])
        if method=='gpu-adjoint':
            for source in (manage.ROOT/'acceleration').rglob('*'):
                if source.is_file():
                    dest=run/source.relative_to(manage.ROOT/'acceleration');dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,dest)
            shutil.copy2(run/'code/run_optimize.py',run/'code/run_optimize_cpu.py')
            for source in (manage.ROOT/'optimization_acceleration/code').glob('*.py'):shutil.copy2(source,run/'code'/source.name)
            (run/'code/run_optimize.py').write_text("from gpu_search import main\nif __name__=='__main__':main()\n")
        else:
            path=run/'code/forward3d.py';code=path.read_text()
            assert "self.proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if os.name=='nt' else 5)" in code
            code=code.replace("self.proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if os.name=='nt' else 5)","self.proc.nice(psutil.NORMAL_PRIORITY_CLASS if os.name=='nt' else 0)")
            path.write_text(code.replace("'priority':'nice5 on Linux'","'priority':'nice0 on Linux (paired benchmark)'"))
        spec=manage.read(run/'config/experiment.json')
        spec.update(worker_threads=8,maximum_concurrent_workers=workers,memory_before_eval_gib=16,memory_reserve_gib=8,max_worker_RSS_gib=24,evaluation_timeout_s=1200)
        manage.write(run/'config/experiment.json',spec)
        manage.write(run/'benchmark_settings.json',dict(method=method,threads_per_worker=8,maximum_workers=workers,BLAS_threads=1,
            process_priority='Linux nice0',scope='Original initial point, SLSQP25 plus10 on iteration limit; original practical stagnation and ftol1e-5; p4/scale1.3/extent480; fresh mesh and cold field each candidate'))
        manifest={f.relative_to(run).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in (run/'code').glob('*.py')}
        manage.write(run/'validation/code_manifest.json',manifest)
        print(json.dumps(info))

if __name__=='__main__':main()
