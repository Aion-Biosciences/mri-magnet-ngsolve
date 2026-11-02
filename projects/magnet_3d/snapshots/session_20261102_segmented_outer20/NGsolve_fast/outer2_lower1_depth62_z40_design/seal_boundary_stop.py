"""Record a failed boundary derivative gate without accepting its gradient."""
import json, os, time
from datetime import datetime, timezone
from pathlib import Path
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer2_lower1_depth62_z40_20261102_v1'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
write=lambda p,v:p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
utc=lambda:datetime.now(timezone.utc).isoformat()
start=time.perf_counter();beg=utc()
assert not (R/'ACTIVE.lock').exists() and not (R/'results/optimization_result.json').exists()
failure=R/'validation/stage_optimize.failure.json';f=read(failure)
assert 'CAD-boundary finite difference not stable at original3% gradient validation gate' in f['traceback']
bad=list((R/'evaluations').glob('*/boundary_fd_failure.json'));assert len(bad)==1
folder=bad[0].parent;diagnosis=read(bad[0]);center=read(folder/'fit_result.json')
assert not read(folder/'gradient.json')['complete']
assert all((q/'fit_result.json').exists() for q in (R/'evaluations').iterdir())
best=read(R/'results/best_feasible.json');initial=read(R/'results/initial.json');status=read(R/'status.json')
assert best['nonlinear_residual']<1e-12 and best['mean_mT']>=28 and best['minimum_gap_mm']>=.5-1e-8
assert best['geometry_guard']['outer_remaining_thickness_mm']>=3-1e-12 and best['J']<=initial['J']
sources=[]
for q in sorted((R/'evaluations').glob('*/fit_result.json')):
 row=read(q)
 if q.parent.name==folder.name or int(q.parent.name.split('_')[1])>151:
  sources.append(dict(source=q.parent.name,J=row['J'],mean_mT=row['mean_mT'],outer_angles_deg=row['angles_deg'][27:],nonlinear_residual=row['nonlinear_residual']))
diagnosis.update(utc=utc(),failed_gradient_candidate=folder.name,stencil_fields=sources,
 absolute_derivative_difference=abs(diagnosis['derivatives']['J']['coarse']-diagnosis['derivatives']['J']['fine']),
 threshold=.03,step_deg=.25,criterion_relaxed=False,field_failure=False,
 interpretation='The remeshed second-order boundary derivative fails h/h2 stability near a small J derivative. Saved fields are converged; this does not establish a solver or assembly defect. No failed derivative used. No further optimization restart or altered stencil was performed.',
 root_cause_unresolved=True)
write(R/'validation/boundary_stop_diagnosis.json',diagnosis)
term=dict(reason='Boundary finite-difference stability guard at iteration28: relative h/h2 J derivative difference 5.63337% exceeds original3%; best converged feasible field retained',
 optimizer_success=False,strict_KKT_certified=False,optimization_ended_with_error=True,
 stop_kind='boundary_gradient_stability_failure',failed_gradient_candidate=folder.name,
 failed_gradient_accepted=False,field_failure=False,precision_relaxed=False,backend_changed=False,
 iteration_budget=30,root_cause_unresolved=True,selected_from_boundary_stencil=True)
write(R/'results/selected_candidate.json',best)
write(R/'results/optimization_result.json',dict(initial=initial,selected=best,termination=term,iterations=status['iteration'],gradient_evaluations=status['gradient_evaluations'],unique_FEM_evaluations=len(list((R/'evaluations').iterdir())),completed_candidate_evaluations=len(list((R/'evaluations').glob('*/fit_result.json')))))
write(R/'validation/optimization_failure_disposition.json',dict(excluded_candidates=[],excluded_gradients=[folder.name],diagnostics=diagnosis,selected_source=best['source_folder'],new_field_solves=0,numerical_code_unchanged=True,failed_gradient_accepted=False))
write(R/'end_to_end.json',dict(complete=False,optimization_ended_with_error=True,best_feasible_preserved=True,independent_validation_pending=True,termination=term))
end=R/'validation/stage_optimize.end';assert not end.exists();end.write_text(f['utc']);os.utime(end,ns=(failure.stat().st_atime_ns,failure.stat().st_mtime_ns))
clock=read(R/'task_timing.json');clock['stages'].append(dict(stage='seal_boundary_stop',attempt=1,started_utc=beg,finished_utc=utc(),wall_s=time.perf_counter()-start,status='completed',exit_code=0));write(R/'task_timing.json',clock)
print(json.dumps(dict(selected=best['source_folder'],diagnosis=diagnosis,termination=term)))
