"""Preserve a known-converged best after the recorded cuDSS guard stop.

No new solve, no restart, no numerical tolerance/backend changes. Failed
candidate and traceback remain untouched and explicitly excluded from results.
"""
import argparse,json,hashlib
from pathlib import Path
from datetime import datetime,timezone
p=argparse.ArgumentParser();p.add_argument('--name',required=True);a=p.parse_args()
R=Path(__file__).resolve().parents[1]/'runs'/a.name
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n',encoding='utf8')
assert not (R/'ACTIVE.lock').exists()
assert not (R/'results/optimization_result.json').exists()
failure=R/'validation/stage_optimize.failure.json';f=read(failure)
assert 'cuDSS requires numerically symmetric values' in f['traceback']
bad=R/'evaluations/eval_0028_2e50aeccaf702fa3_linesearch'
assert (bad/'results/field/failure.json').exists() and not (bad/'fit_result.json').exists()
best=read(R/'results/best_feasible.json');initial=read(R/'results/initial.json')
assert best['nonlinear_residual']<1e-12 and best['mean_mT']>=28.
assert best['minimum_gap_mm']>=.5-1e-8
assert best['geometry_guard']['outer_remaining_thickness_mm']>=3.
assert best['J']<=initial['J'] and len(best['angles_rad'])==28
status=read(R/'status.json');assert status['iteration']==28
now=datetime.now(timezone.utc).isoformat()
termination=dict(reason='Numerical guard failure at trial28: cuDSS coarse matrix symmetry check; converged best27 retained',
    optimizer_success=False,strict_KKT_certified=False,optimization_ended_with_error=True,
    error_type='cuDSS requires numerically symmetric values',failed_candidate=bad.name,
    failed_candidate_accepted=False,precision_relaxed=False,backend_changed=False,
    allowed_iteration_budget=30,attempted_major_iteration=28,last_completed_trial=27,
    cause_certainty='The 1e-12 relative coarse-matrix symmetry guard fired. Root numerical cause not established.',
    permission_denial=False)
write(R/'results/selected_candidate.json',best)
write(R/'results/optimization_result.json',dict(initial=initial,selected=best,termination=termination,
    iterations=28,completed_candidate_evaluations=27,gradient_evaluations=status['gradient_evaluations'],
    unique_FEM_evaluations=28,scope='Best converged feasible retained after numerical stop; not convergence or iteration-limit termination'))
write(R/'validation/optimization_failure_disposition.json',dict(utc=now,
    selected_source=best['source_folder'],selected_J=best['J'],termination=termination,
    excluded_candidates=[bad.name],failure_sha256=hashlib.sha256(failure.read_bytes()).hexdigest(),
    new_field_solves=0,unchanged_numerical_code=True,independent_validation_pending=True))
write(R/'end_to_end.json',dict(complete=False,optimization_ended_with_error=True,
    best_feasible_preserved=True,independent_validation_pending=True,termination=termination,selected=best))
# Marker is evidence of stop, not successful completion. Use original failure
# host mtime to avoid including subsequent diagnosis in optimization wall time.
end=R/'validation/stage_optimize.end';assert not end.exists();end.write_text(f['utc'])
import os
os.utime(end,ns=(failure.stat().st_atime_ns,failure.stat().st_mtime_ns))
print(json.dumps(dict(selected_J=best['J'],termination=termination)))
