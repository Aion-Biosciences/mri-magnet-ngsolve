"""Keep the converged feasible best after a recorded numerical guard stop."""
import argparse,hashlib,json,os
from pathlib import Path
from datetime import datetime,timezone
p=argparse.ArgumentParser();p.add_argument('--name',required=True);a=p.parse_args()
R=Path(__file__).resolve().parents[1]/'runs'/a.name
read=lambda p:json.loads(p.read_text())
def write(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
assert not (R/'ACTIVE.lock').exists() and not (R/'results/optimization_result.json').exists()
failure=R/'validation/stage_optimize.failure.json';f=read(failure)
assert 'cuDSS requires numerically symmetric values' in f['traceback']
bad=[q for q in sorted((R/'evaluations').glob('*')) if not (q/'fit_result.json').exists()]
assert len(bad)==1 and (bad[0]/'results/field/failure.json').exists()
best=read(R/'results/best_feasible.json');initial=read(R/'results/initial.json');s=read(R/'status.json')
assert best['nonlinear_residual']<1e-12 and best['mean_mT']>=28 and best['minimum_gap_mm']>=.5-1e-8 and best['geometry_guard']['outer_remaining_thickness_mm']>=3-1e-12
assert best['J']<=initial['J']
meta=[read(p) for p in (bad[0]/'diagnostics/coarse').glob('coarse_*.json')];assert any(q['failed'] and q['matrix_dump_saved'] for q in meta)
term=dict(reason=f"Numerical symmetry guard failure in {bad[0].name}; best converged feasible retained",optimizer_success=False,
 strict_KKT_certified=False,optimization_ended_with_error=True,failed_candidate=bad[0].name,failed_candidate_accepted=False,
 precision_relaxed=False,backend_changed=False,iteration_budget=30,root_cause_unresolved=True)
write(R/'results/selected_candidate.json',best)
write(R/'results/optimization_result.json',dict(initial=initial,selected=best,termination=term,iterations=s['iteration'],
 gradient_evaluations=s['gradient_evaluations'],unique_FEM_evaluations=len(list((R/'evaluations').glob('*'))),
 completed_candidate_evaluations=len(list((R/'evaluations').glob('*/fit_result.json')))))
write(R/'validation/optimization_failure_disposition.json',dict(excluded_candidates=[q.name for q in bad],diagnostics=meta,
 selected_source=best['source_folder'],new_field_solves=0,numerical_code_unchanged=True,failed_candidate_accepted=False))
write(R/'end_to_end.json',dict(complete=False,optimization_ended_with_error=True,best_feasible_preserved=True,independent_validation_pending=True,termination=term))
end=R/'validation/stage_optimize.end';assert not end.exists();end.write_text(f['utc']);os.utime(end,ns=(failure.stat().st_atime_ns,failure.stat().st_mtime_ns))
print(json.dumps(dict(selected=best['source_folder'],raw_RMS_ppm=best['total_RMS_ppm'],termination=term,diagnostics=meta)))
