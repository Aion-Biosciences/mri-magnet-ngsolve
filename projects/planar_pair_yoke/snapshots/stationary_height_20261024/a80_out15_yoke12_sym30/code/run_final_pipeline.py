"""Sequential final-only verification; never starts an optimizer."""
import subprocess,sys,json,time,datetime
from pathlib import Path
R=Path(__file__).resolve().parents[1]
def main():
    opt=json.loads((R/'results/optimizer_result.json').read_text());best=json.loads((R/'checkpoints/best.json').read_text())
    assert opt['total_accepted_callbacks']<=30 and best['fitted_constraint_feasible']
    jobs=[['final_checks.py','--case','base'],['prepare_initial.py','--case','mesh_refined'],['final_checks.py','--case','mesh_refined'],['prepare_initial.py','--case','boundary_expanded'],['final_checks.py','--case','boundary_expanded']]
    for job in jobs:
        start=time.perf_counter();print(json.dumps(dict(event='final_pipeline_start',job=job,utc=datetime.datetime.now(datetime.timezone.utc).isoformat())),flush=True)
        subprocess.run([sys.executable,'-B','-X','utf8',str(R/'code'/job[0]),*job[1:]],cwd=R,check=True)
        with (R/'results/final_pipeline.jsonl').open('a') as f:f.write(json.dumps(dict(job=job,total_process_s=time.perf_counter()-start,completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))+'\n')
    print(json.dumps(dict(event='all_final_checks_completed')),flush=True)
if __name__=='__main__':main()
