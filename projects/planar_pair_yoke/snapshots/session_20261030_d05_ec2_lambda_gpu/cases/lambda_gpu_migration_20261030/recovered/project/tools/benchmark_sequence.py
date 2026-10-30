"""Run both explicitly authorized full benchmark methods sequentially."""
import argparse,json,subprocess,sys,time
from pathlib import Path
import manage

def main():
    p=argparse.ArgumentParser();p.add_argument('--gpu-run',required=True);p.add_argument('--cpu-run',required=True)
    args=p.parse_args();gpu=manage.checked_run(args.gpu_run);cpu=manage.checked_run(args.cpu_run)
    dest=gpu/'comparison_sequence.json'
    if dest.exists():raise RuntimeError('Sequence already exists')
    record=dict(complete=False,started_utc=manage.now(),gpu_run=args.gpu_run,cpu_run=args.cpu_run,order=['gpu-adjoint','cpu-fd'],concurrent_methods=False)
    manage.write(dest,record)
    for name,method,extra in [(args.gpu_run,'gpu-adjoint',['--resume-after-baseline']),(args.cpu_run,'cpu-fd',[])]:
        record.update(active_method=method);manage.write(dest,record)
        subprocess.run([sys.executable,'-u','-B',str(manage.ROOT/'tools/run_end_to_end.py'),'--name',name,'--method',method]+extra,check=True,cwd=manage.ROOT)
    record.update(complete=True,finished_utc=manage.now(),active_method=None)
    manage.write(dest,record)

if __name__=='__main__':main()
