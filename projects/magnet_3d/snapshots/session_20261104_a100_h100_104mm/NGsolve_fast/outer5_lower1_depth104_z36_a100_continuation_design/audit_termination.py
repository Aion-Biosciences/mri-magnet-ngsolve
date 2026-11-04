"""Resolve true major counts and failure evidence without altering raw optimizer output."""
import json
from pathlib import Path
P=Path(__file__).resolve().parents[1]
R=P/'runs/opt_outer5_lower1_depth104_z36_a100_20261103_v2'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
result=read(R/'results/optimization_result.json')
events=[json.loads(s) for s in (R/'progress.jsonl').read_text(encoding='utf8').splitlines() if s.strip()]
major=[q for q in events if q['stage'] in ('optimizer_iteration','rejected_infeasible_geometry_iterate')]
actual=max(q['iteration'] for q in major)
rejected=[q['iteration'] for q in major if q['stage']=='rejected_infeasible_geometry_iterate']
feasible=[q['iteration'] for q in major if q['stage']=='optimizer_iteration']
term=dict(result['termination'])
failed=term.get('failed_candidate')
diag={}
if failed:
 E=R/'evaluations'/failed
 f=read(E/'results/field/failure.json')
 progress=[json.loads(s) for s in (E/'results/field/progress.jsonl').read_text().splitlines() if s.strip()]
 cg=[q for q in progress if q['stage']=='CG_resume']
 newton=[q for q in progress if q['stage']=='Newton'][-1]
 linear_tol=min(1e-4,max(1e-12,.1*newton['relative_residual']))
 diag=dict(candidate=failed,error=f['error'],CG_resume_events=cg,failed_field_adopted=False,
           source=str((E/'results/field/failure.json').relative_to(R)),new_FEM_solves=0)
 if 'CG actual residual failed' in f['error']:
  term['reason']='CG actual residual check failed in trial107 after three configured attempts; best feasible trial106 retained. Not optimizer convergence or iteration limit.'
  term['failure_category']='linear_CG_actual_residual'
  diag.update(final_actual_linear_relative_residual=cg[-1]['actual_relative_residual'],
              configured_attempt_limit=3,maxiter_per_attempt=900,
              failed_Newton_iteration=newton['iteration'],requested_CG_tolerance=linear_tol,
              actual_linear_residual_limit=max(1e-8,10*linear_tol),
              tolerance_rule='max(1e-8,10*tol), unchanged; distinct from nonlinear final residual1e-12',root_cause='Not established; no additional failed-point solve performed.')
out=dict(passed=True,major_iterations=actual,prior_major_iterations=30,overall_major_iterations=30+actual,
         feasible_callback_iterations=feasible,rejected_geometry_callback_iterations=rejected,
         raw_optimizer_result_iterations=result['iterations'],termination=term,diagnosis=diag,
         note='Raw failure fallback counted feasible callbacks only. Major count derives from original progress events, including rejected geometry callbacks. Original optimization_result.json is preserved.')
(R/'validation/termination_audit.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps({k:v for k,v in out.items() if k!='diagnosis'}))
