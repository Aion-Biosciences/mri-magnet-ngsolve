from pathlib import Path
import json,sys,datetime,math,hashlib
import numpy as np
from scipy.optimize import nnls
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'code'))
from outer_geometry import constraints,constraint_jac,LO,HI
def read(p):return json.loads(p.read_text(encoding='utf8'))
def write(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False),encoding='utf8')
c=read(R/'config/case.json');a=read(R/'results/initial_candidate.json');s=read(R/'results/selected_candidate.json');o=read(R/'results/optimization_result.json');vs=read(R/'results/independent_validation.json');x=np.array(s['x_rad']);gap=constraints(c,x);G=constraint_jac(c,x)
active=np.where(gap<1e-4)[0];labels=['polygon_'+str(i) for i in active];rows=list(G[active])
slack=list(gap[active]);mean=s['record']['mean_B_T']/.06-1
if mean<1e-4:labels.append('mean_B_ge_60mT');rows.append(np.array(s['mean_gradient'])/.06);slack.append(mean)
for label,value,sign in [('outer_lower',x[-1]-LO,1),('outer_upper',HI-x[-1],-1)]:
 if value<1e-7:labels.append(label);v=np.zeros(10);v[-1]=sign;rows.append(v);slack.append(value)
g=np.array(s['gradient'])/a['J'];A=np.array(rows).T if rows else np.zeros((10,0));mu=nnls(A,g)[0] if rows else np.zeros(0);lag=g-A@mu
out={'scaled_objective':'J / initial_J; angle coordinates in rad, gap constraints in mm, mean normalized by0.060T','active_constraint_threshold_mm':1e-4,'active_labels':labels,'estimated_nonnegative_multipliers':mu.tolist(),'Lagrangian_gradient_inf':float(max(abs(lag))),'complementarity_max':float(max(abs(mu*np.array(slack)))) if len(mu) else 0.,'strict_KKT_certified':False,'note':'Diagnostic NNLS multiplier estimate from saved adjoints and outer-angle remeshed FD; no new FEM and not a strict convergence certificate.','termination':o['termination']}
write(R/'results/stationarity_diagnostic.json',out)
assert all(v['mean_B_T']>=.06 for v in vs.values())
assert s['J']<=a['J']
assert all(v['layout']['minimum_inner_clearance_mm']>=.5-1e-8 for v in vs.values())
assert all(v['state']['strict_residual_target_met'] or v['state']['roundoff_limited_accepted'] for v in vs.values())
assert all(np.max(abs(np.array(v['angles_rad'])-s['record']['angles_rad']))<1e-12 for v in vs.values())
runs=[read(p) for p in (R/'.progress').glob('*/status.json')]
active_runs=[r for r in runs if r.get('status') in ['running','starting']]
assert not active_runs
summary={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'all_case_monitored_runs_terminal':True,'monitored_run_count':len(runs),'initial_attempt_preserved':(R/'results/initial_attempt/optimization_result.json').exists(),'total_completed_FEM_batches':len(list((R/'batches').glob('*/batch_result.json'))),'recovery_evaluations':o['evaluations'],'selected_outer_deg':s['outer_angle_deg'],'mean_mT':[vs[n]['mean_B_T']*1000 for n in ['cold','fine','outer']],'minimum_gap_mm':s['record']['layout']['minimum_inner_clearance_mm'],'no_EC2_Git_or_3D_actions':True,'routine_PDE_gradient_check':False}
write(R/'results/completion_audit.json',summary)
(R/'delivery/REPRODUCE.txt').write_text('In a fresh separate case, copy code/config and support scripts. Use the same Python3.11.9+NGSolve6.2.2608 environment. First run code/run_ten.py initial, then code/run_scaled.py (scaled optimization and cold/fine/outer validation). The original unscaled exploratory attempt is preserved but superseded; do not replay code/run_ten.py all as the adopted method. All numerical accuracy, physics, feasibility constraints and practical stopping criteria are unchanged by numerical variable scaling. Final field is final_checks/cold/state. Run export_final.py with numerical Python, finish_light.py with plotting Python after audit_final.py. All heavy files are retained locally and indexed by SHA256. Monitor with read_live.py.\n',encoding='utf8')
print(json.dumps({'audit':summary,'stationarity':out}))
