"""One bounded feasibility projection after maxiter; no optimizer or new search.

Preserve the unmodified optimizer output and saved feasible best. Only shorten
the final source vectors to s<=3; retain their angles and candidate height.
Accept the projected design only after the original strict criteria pass.
"""
import os
for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[key] = '1'
from pathlib import Path
import json
import shutil
import time
import numpy as np
from height_engine import HeightEngine, emit, update_status

R = Path(__file__).resolve().parents[1]


def main():
    started = time.perf_counter()
    optimizer = json.loads((R/'results/optimizer_result.json').read_text())
    latest = json.loads((R/'checkpoints/latest.json').read_text())
    oldbest = json.loads((R/'checkpoints/best.json').read_text())
    assert optimizer['total_accepted_callbacks'] == 30
    assert optimizer['height_optimizer']['message'] == 'Iteration limit reached'
    p = np.array(latest['components_xz'])
    strengths = np.hypot(p[:15], p[15:])
    excess = float(max(strengths)-3)
    # This exact run's documented, very small bound violation; no open-ended repair.
    assert 0 < excess < 3e-7
    paths = [('results/optimizer_result.json', 'results/optimizer_result_unmodified.json'),
             ('checkpoints/best.json', 'checkpoints/optimizer_feasible_best_before_projection.json'),
             ('checkpoints/best.sol', 'checkpoints/optimizer_feasible_best_before_projection.sol')]
    for src, dst in paths:
        assert not (R/dst).exists(), 'Do not repeat the correction'
        shutil.copy2(R/src, R/dst)
    factor = np.minimum(1., np.nextafter(3., 0.)/strengths)
    corrected = p * np.r_[factor, factor]
    engine = HeightEngine(initial_solution=R/'checkpoints/latest.sol')
    engine.phase = 'post_optimizer_bound_projection'
    g, _, rec = engine.evaluate31(np.r_[corrected, latest['z_mm']/10.], gradient=False)
    physical = np.all(np.abs(g) <= np.array(engine.trial_config['provisional_physical_gradient_tolerance_T_per_mm']))
    accepted = (max(rec['strengths']) <= 3. and rec['fitted_constraint_feasible']
                and rec['horizontal_monitor_passed'] and rec['hessian_T_per_mm2'][1][1] < 0
                and rec['z_mm'] >= oldbest['z_mm'] and physical)
    rec.update(strength_bounds_feasible=max(rec['strengths']) <= 3.,
               bound_projection_applied=True, roundoff_projection_applied=False,
               final_selection='One post-maxiter radial bound projection, re-solved and checked; not an additional optimizer iteration',
               optimizer_iteration_source=30, original_maximum_strength=float(max(strengths)),
               fitted_constraint_feasible=bool(accepted))
    engine.save_candidate(rec, 'projected_final_candidate')
    if accepted:
        engine.save_candidate(rec, 'best')
    result = dict(performed=True, accepted=bool(accepted), additional_optimizer_iterations=0,
                  additional_state_evaluations=1, source_iteration=30,
                  original_optimizer_success=False, original_stop_reason='Iteration limit reached',
                  original_maximum_strength=float(max(strengths)), maximum_strength_reduction=excess,
                  source_component_maximum_change=float(np.max(abs(corrected-p))),
                  angle_changed=False, target_height_changed=False,
                  physical_tolerances_changed=False, optimization_bounds_changed=False,
                  before_z_mm=latest['z_mm'], before_B_mT=latest['B_native_T']*1000,
                  projected=rec, preserved_old_feasible=oldbest,
                  elapsed_s=time.perf_counter()-started)
    (R/'results/final_bound_projection.json').write_text(json.dumps(result, indent=2))
    update_status(stage='post_optimizer_projection_complete', final_selection_accepted=bool(accepted),
                  final_z_mm=rec['z_mm'] if accepted else oldbest['z_mm'], optimizer_iterations=30)
    emit('post_optimizer_projection_complete', accepted=bool(accepted), z_mm=rec['z_mm'],
         max_strength=max(rec['strengths']), B_mT=rec['B_native_T']*1000,
         recovered_gradient_uT_per_mm=(g*1e6).tolist(), elapsed_s=result['elapsed_s'])
    assert accepted, 'Projection was not feasible; keep the prior saved feasible best'


if __name__ == '__main__':
    main()
