"""Check a central mixed angle/strength derivative on the new fixed mesh."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import json,time,traceback
from pathlib import Path
import numpy as np
from engine8 import Engine8,emit,update_status
from stable_objective import stable_objective_change
R=Path(__file__).resolve().parents[1]
def read(name):return json.loads((R/name).read_text())
def save(name,q):(R/'results'/name).write_text(json.dumps(q,indent=2),encoding='utf-8')
def main():
    assert not (R/'results/gradient_validation.json').exists(),'Inspect completed validation before restart'
    assert read('results/geometry_validation.json')['passed'] and read('results/initial_ROI_quadrature.json')['passed']
    start=time.perf_counter();engine=Engine8();counts=read('results/initial_counts.json')
    for attr,key in [('requests','requests'),('objective_evaluations','objective_evaluations'),('gradient_evaluations','gradient_evaluations'),
        ('state_solve_calls','nonlinear_state_solve_calls'),('cache_hits','cache_hits'),('newton_updates','total_Newton_updates')]:setattr(engine,attr,counts[key])
    engine.sequence=max(json.loads(s)['evaluation'] for s in (R/'results/evaluations.jsonl').read_text().splitlines())
    engine.g.Load(str(R/'results/initial.sol'));engine.initial_vector=engine.g.vec.FV().NumPy().copy()
    initial=read('results/initial.json');probe=np.array(initial['parameters']);probe[4]=2.95;probe[7]=2.95
    engine.phase='new_geometry_gradient_validation';_,grad,record=engine.evaluate(probe,gradient=True)
    vector=engine.g.vec.FV().NumPy().copy()
    basefield=engine.locations.evaluate_prepared(engine.b,engine.prepared,engine.mesh,engine.revision)
    direction=np.array([-.7,.3,-.5,.4,.2,-.1,-.4,.15]);direction/=np.linalg.norm(direction)
    h=1e-4;rows=[]
    for sign in [1,-1]:
        engine.states.clear();engine.initial_vector=vector.copy()
        _,_,q=engine.evaluate(probe+sign*h*direction,gradient=False)
        field=engine.locations.evaluate_prepared(engine.b,engine.prepared,engine.mesh,engine.revision)
        rows.append(dict(sign=sign,change_J=stable_objective_change(field,basefield,engine.w),evaluation=q['evaluation']))
        save('gradient_progress.json',dict(completed_states=len(rows),planned_states=2,rows=rows))
    fd=(rows[0]['change_J']-rows[1]['change_J'])/(2*h);analytic=float(grad@direction)
    mixed=dict(step=h,implicit=analytic,finite_difference=fd,absolute_error=abs(fd-analytic),
        relative_error=abs(fd-analytic)/max(abs(analytic),1e-15))
    passed=bool(mixed['relative_error']<5e-4 and mixed['absolute_error']<5e-9)
    previous=read('reference/previous_gradient_validation.json');assert previous['passed']
    out=dict(passed=passed,initial=initial,counts=engine.counts(),elapsed_s=time.perf_counter()-start,
        mixed_checks=[mixed],mixed_direction=direction.tolist(),probe_parameters=probe.tolist(),probe_record=record,
        new_FD_states=2,previous_derivative_implementation_unchanged=True,
        prior_full_gradient_verification_reused=True,
        scope='New geometry, new mesh/cache: central mixed derivative across all eight variables. Existing component and zero-source algebra checks reused.',
        new_ROI_quadrature_high_delta_ppm=read('results/initial_ROI_quadrature.json')['high_minus_default_RMS_ppm'])
    save('gradient_validation.json',out);update_status(stage='new_geometry_gradient_verified',gradient_check_passed=passed,optimizer_iteration=0)
    emit('new_geometry_gradient_complete',passed=passed,**mixed,elapsed_s=out['elapsed_s'])
    if not passed:raise RuntimeError('New-geometry gradient check failed; optimizer is not started.')
if __name__=='__main__':
    try:main()
    except BaseException:
        (R/'logs/gradient_failure.log').write_text(traceback.format_exc(),encoding='utf-8');raise

