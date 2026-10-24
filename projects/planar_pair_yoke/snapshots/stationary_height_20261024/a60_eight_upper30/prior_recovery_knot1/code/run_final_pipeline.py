"""Sequential final checks only; optimizer is not restarted."""
from pathlib import Path
import subprocess,sys,time,json,datetime
R=Path(__file__).resolve().parents[1]
start=time.perf_counter()
for name,args in [('prepare_initial.py',['--case','mesh_refined']),('final_checks.py',['--case','base']),('final_checks.py',['--case','mesh_refined']),('make_trial_report.py',[]),('finalize_report17.py',[])]:
    print(json.dumps(dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),event='pipeline_stage',script=name,args=args)),flush=True)
    subprocess.run([sys.executable,'-B','-X','utf8',str(R/'code'/name),*args],check=True,cwd=R)
print(json.dumps(dict(event='final_pipeline_finished',elapsed_s=time.perf_counter()-start)),flush=True)
