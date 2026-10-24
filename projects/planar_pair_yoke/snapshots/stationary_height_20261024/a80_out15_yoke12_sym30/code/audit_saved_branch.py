"""Audit saved iteration/validation records without solving or evaluating FEM."""
from pathlib import Path
import json
import numpy as np

R = Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((R / name).read_text(encoding='utf-8'))


def main():
    trial = read('config/trial.json')
    best = read('checkpoints/best.json')
    opt = read('results/optimizer_result.json')
    rows = [json.loads(s) for s in (R / 'results/iterations.jsonl').read_text().splitlines() if s.strip()]
    requests = [json.loads(s) for s in (R / 'results/constraint_requests.jsonl').read_text().splitlines() if s.strip()]
    bounds = trial['height_bounds_mm']
    final_cases = {}
    for case in ['base', 'mesh_refined', 'boundary_expanded']:
        v = read(f'results/final_validation_{case}.json')
        nn = v['native_neighborhood']
        left, center, right, below, above = [np.array(p['gradient_T_per_mm']) for p in nn]
        final_cases[case] = dict(
            native_horizontal_sign_change=bool(left[0] < 0 < right[0]),
            native_vertical_peak_sign_change=bool(below[1] > 0 > above[1]),
            neighbor_offset_mm=.2,
            native_neighborhood=nn,
            native_hessian_eigenvalues_T_per_mm2=[
                dict(h_mm=c['h_mm'], values=np.linalg.eigvalsh(c['hessian_T_per_mm2']).tolist())
                for c in v['native_curvature']],
            recovered_root=v['recovery_checks'][0]['local_2d_stationary_xz_mm'],
            root_success=v['recovery_checks'][0]['local_2d_root_success'],
            center_T=v['cold']['B_native_T'])
    feasible_rows = [r for r in rows if r['fitted_constraint_feasible']]
    audit = dict(
        origin_z_mm=trial['initial_z_mm'], final_z_mm=best['z_mm'], bounds_mm=bounds,
        optimizer_callback_count=len(rows), state_evaluations=opt['state_evaluations'],
        all_requested_heights_in_bounds=all(bounds[0]-1e-8 <= r['z_mm'] <= bounds[1]+1e-8 for r in requests),
        callback_heights_mm=[r['z_mm'] for r in rows],
        callback_vertical_curvature_T_per_mm2=[r['hessian_T_per_mm2'][1][1] for r in rows],
        callback_nearest_vertical_root_mm=[r.get('nearest_vertical_root_mm') for r in rows],
        callback_recovered_feasible=[r['fitted_constraint_feasible'] for r in rows],
        all_recovered_feasible_callbacks_have_negative_vertical_curvature=all(r['hessian_T_per_mm2'][1][1] < 0 for r in feasible_rows),
        minimum_callback_center_T=min(r['B_native_T'] for r in rows),
        maximum_callback_strength=max(max(r['strengths']) for r in rows),
        final_strengths_feasible=max(best['strengths']) <= 3.,
        final_selection_post_maxiter_projection=read('results/final_bound_projection.json') if (R/'results/final_bound_projection.json').exists() else None,
        final_cases=final_cases,
        interpretation='Local continuation evidence from the diagnosed A80 high branch, initialized using the exact saved four-layer/24-magnet symmetric final magnetization; fifth-row6 magnets inherit the fourth row, with main15degree geometry and steel unchanged. Callback feasibility is explicit; SLSQP callbacks can be infeasible. The selected final design and any explicit bound correction are recorded separately; optimizer stop status is preserved. Sign reversal and nonzero local curvature distinguish a stationary saddle from small far-field gradients. No global branch uniqueness or continuum certification is claimed.')
    (R / 'results/branch_history_audit.json').write_text(json.dumps(audit, indent=2), encoding='utf-8')
    print(json.dumps({k:audit[k] for k in ['final_z_mm','optimizer_callback_count','state_evaluations','all_requested_heights_in_bounds','final_strengths_feasible']}))


if __name__ == '__main__':
    main()
