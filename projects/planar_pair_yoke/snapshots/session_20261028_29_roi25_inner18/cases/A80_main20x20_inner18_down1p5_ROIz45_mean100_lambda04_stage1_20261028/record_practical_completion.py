import json,shutil,datetime
from pathlib import Path
R=Path(__file__).resolve().parent
job=json.loads((R/'logs/optimize_base_job.json').read_text());assert job['status']=='completed' and job['exit_code']==0
p=R/'results/optimizer_result.json';o=json.loads(p.read_text());d=json.loads((R/'results/practical_stop_decision.json').read_text())
shutil.copy2(p,R/'reference/optimizer_result_original_guard.json')
o['original_guard_stop_reason']=o['stop_reason'];o['stop_reason']='AGENT_PRACTICAL_STAGNATION: best feasible weighted J plateau; evaluation-boundary stop; not strict KKT convergence'
o['practical_termination']=True;o['practical_stop_decision']=d;o['solver_success']=False
p.write_text(json.dumps(o,indent=2))
s=R/'results/status.json';v=json.loads(s.read_text());v.update(stage='optimizer_completed_practical',stop_reason=o['stop_reason'],practical_termination=True,strict_KKT_passed=False);s.write_text(json.dumps(v,indent=2))
print(json.dumps(dict(iterations=o['callback_iterations'],evaluations=o['objective_evaluations'],mean_mT=o['best_feasible']['mean_B_T']*1e3,weighted_RMS_ppm=o['best_feasible']['weighted_RMS_ppm'],stop_reason=o['stop_reason'])))
