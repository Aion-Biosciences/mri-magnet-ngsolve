"""Retain a converged field after the recorded guard stop, without certifying optimality."""
import json
from pathlib import Path
R=Path(__file__).resolve().parents[1]/'runs/opt_outer5_lower1_depth104_z40_a100_20261103_v1';read=lambda p:json.loads(p.read_text())
assert not (R/'ACTIVE.lock').exists() and not (R/'results/optimization_result.json').exists()
failure=read(R/'validation/stage_optimize.failure.json');assert 'cuDSS requires numerically symmetric values' in failure['traceback']
bad=[p for p in (R/'evaluations').iterdir() if p.is_dir() and not (p/'fit_result.json').exists()]
assert len(bad)==1 and bad[0].name=='eval_0034_78b5bd1303176566_boundary_fd28_0.5'
best=read(R/'results/best_feasible.json');initial=read(R/'results/initial.json');s=read(R/'status.json')
assert Path(best['source_folder']).name=='eval_0033_e68a434a390c8d09_linesearch'
assert best['nonlinear_residual']<1e-12 and best['mean_mT']>=28 and best['minimum_gap_mm']>=.5-1e-8 and best['geometry_guard']['outer_remaining_thickness_mm']>=3-1e-12 and best['J']<initial['J']
meta=[read(p) for p in (bad[0]/'diagnostics/coarse').glob('coarse_*.json')];assert any(q['failed'] and q['matrix_dump_saved'] for q in meta)
term=dict(reason='Numerical symmetry guard failure during boundary sensitivity trial34; converged feasible trial33 retained for independent validation',optimizer_success=False,strict_KKT_certified=False,optimization_ended_with_error=True,failed_candidate=bad[0].name,failed_candidate_accepted=False,precision_relaxed=False,backend_changed=False,iteration_budget=30,root_cause_unresolved=True)
def write(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
write(R/'results/selected_candidate.json',best)
write(R/'results/optimization_result.json',dict(initial=initial,selected=best,termination=term,iterations=s['iteration'],gradient_evaluations=s['gradient_evaluations'],unique_FEM_evaluations=len(list((R/'evaluations').iterdir())),completed_candidate_evaluations=len(list((R/'evaluations').glob('*/fit_result.json')))))
write(R/'validation/optimization_failure_disposition.json',dict(excluded_candidates=[p.name for p in bad],diagnostics=meta,selected_source=best['source_folder'],new_field_solves=0,numerical_code_unchanged=True,failed_candidate_accepted=False))
write(R/'end_to_end.json',dict(complete=False,optimization_ended_with_error=True,best_feasible_preserved=True,independent_validation_pending=True,termination=term))
(R/'validation/stage_optimize.finished_with_error').write_text(failure['utc'])
print(json.dumps({'selected':best['source_folder'],'optimization_converged':False,'independent_validation_pending':True}))
