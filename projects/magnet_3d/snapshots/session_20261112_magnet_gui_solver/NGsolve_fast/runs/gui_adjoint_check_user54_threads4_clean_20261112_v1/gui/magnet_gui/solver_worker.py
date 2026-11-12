"""Isolated managed-run worker, launched only by an explicit GUI action."""
from __future__ import annotations

import os
for _key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[_key] = '1'
import copy
import datetime as dt
import json
import math
from pathlib import Path
import shutil
import sys
import threading
import time
import traceback


class Cancelled(Exception):
    pass


class BudgetReached(Exception):
    pass


def optimizer_array(values):
    """Own C-contiguous float64 storage at the SciPy SLSQP callback boundary.

    A row of the transposed (columns -> Jacobian) matrix is strided. Passing that
    row directly caused SciPy 1.17.1 to choose an ascent step in the recorded
    two-variable regression. Never expose cached arrays or strided views here.
    """
    import numpy as np
    return np.array(values, dtype=float, order='C', copy=True)


def main(run):
    run = Path(run).resolve()
    sys.path[:0] = [str(run/'code'), str(run/'gui')]
    from magnet_gui.jobs import read, write, utc
    import psutil
    write(run/'worker_identity.json', {'backend':read(run/'config/gui_solver.json')['backend'],
                                       'pid':os.getpid(), 'created_time':psutil.Process().create_time()})
    from magnet_gui.solver_adapter import export_case, candidate_project, build_mesh, roi_points, analyze_roi, geometry_key
    from magnet_gui.geometry import check_geometry
    from magnet_gui.solver_output import export_result
    from phase_markers import NoMarkers
    import numpy as np
    import ngsolve as ng
    import accelerated_solver as solver
    project = read(run/'project_input.json')
    settings = read(run/'config/gui_solver.json')
    threads = settings.get('threads', 1)
    if threads not in (1, 2, 4):
        raise ValueError('NGSolve threads must be 1, 2 or 4; BLAS stays single-threaded.')
    ng.SetNumThreads(threads)
    gradient_method = settings.get('gradient_method') or 'finite_difference'
    use_adjoint = settings['mode'] == 'optimize' and gradient_method == 'adjoint'
    exported = export_case(project)
    solver.roi_points = roi_points
    solver.analyze = analyze_roi
    status = dict(status='validating', stage='validating', updated_at=utc(), progress={}, result_id=None)
    shutdown = threading.Event()
    progress = dict(iteration=0, evaluations=0, max_iterations=settings['max_iterations'],
                    adjoint_solves=0, fd_fallback_columns=0, mesh_builds=0, warm_starts=0)
    limits = settings['resource_limits']
    evaluation_started = [None]

    def check_stop():
        if (run/'STOP').exists():
            raise Cancelled('停止要求により終了しました。未収束場は結果に登録しません。')

    def emit(stage, **values):
        check_stop()
        if 'relative_residual' in values:
            progress['nonlinear_residual'] = values['relative_residual']
            progress['newton_iteration'] = values.get('iteration')
        state = 'meshing' if stage in ('meshing', 'mesh_generation') else 'solving' if stage.startswith(('Newton', 'CG')) else stage
        if state not in ('validating', 'meshing', 'solving', 'optimizing', 'exporting'):
            state = status.get('status', 'solving')
        status.update(status=state, stage=stage, updated_at=utc(), progress=copy.deepcopy(progress), message=values.get('message', ''))
        write(run/'worker_status.json', status)
        with (run/'logs/numerical_progress.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(dict(utc=utc(), stage=stage, **values), allow_nan=False)+'\n')

    def heartbeat():
        process = psutil.Process()
        while not shutdown.wait(3):
            rss = process.memory_info().rss
            write(run/'heartbeat.json', {'utc': utc(), 'pid': os.getpid(), 'RSS_bytes': rss,
                                        'note': 'Heartbeat only, not numerical progress.'})
            if evaluation_started[0] is not None:
                reason = None
                if rss > limits['max_worker_RSS_gib']*2**30 or psutil.virtual_memory().available < limits['memory_reserve_gib']*2**30:
                    reason = 'ローカル実行のメモリ保護上限に達しました。'
                elif time.monotonic()-evaluation_started[0] > limits['evaluation_timeout_s']:
                    reason = '1候補の計算時間上限に達しました。'
                if reason:
                    write(run/'worker_status.json', {**status,'status':'failed','error':reason,'message':reason,
                          'finished_at':utc(),'updated_at':utc(),'result_id':None})
                    os._exit(3)  # Stop native work too; never publish its incomplete field.

    monitor = threading.Thread(target=heartbeat, daemon=True)
    monitor.start()
    cache = {}
    selected = None
    evaluations = 0
    field_solves = 0
    live_context = None
    live_key = None
    live_q = None
    selected_dir = run/'results/selected'
    selected_dir.mkdir(exist_ok=True)
    floor = project['constraints']['mean_floor_T']*1000

    class Events:
        markers = NoMarkers()
        def __init__(self, folder):
            self.folder = folder
        def emit(self, stage, **values):
            emit(stage, **values)

    def evaluate(q, require_context=False):
        nonlocal evaluations, field_solves, selected, live_context, live_key, live_q
        check_stop()
        q = np.asarray(q, dtype=float)
        key = q.tobytes()
        if key in cache and (not require_context or live_context is not None and live_q == key):
            return cache[key]
        if evaluations >= settings['max_evaluations']:
            raise BudgetReached()
        evaluations += 1
        progress['evaluations'] = evaluations
        progress.pop('nonlinear_residual', None)
        progress['converged'] = False
        folder = run/'results'/f'eval_{evaluations:04d}'
        folder.mkdir()
        emit('validating', message='現在の候補の干渉・支持条件を確認しています。')
        try:
            p = candidate_project(project, q.tolist())
            cfg = export_case(p)['cfg']
            geometry = check_geometry(p, trusted_source=read(run/'project_source.json'))
            write(folder/'geometry_checks.json', geometry)
            if geometry['status'] != 'passed':
                raise ValueError('候補の幾何条件が未適合です。')
        except ValueError as exc:
            if evaluations == 1:
                raise
            item = {'valid': False, 'J': 1e6+float(np.linalg.norm(q)), 'mean_mT': 0., 'error': str(exc)}
            write(folder/'rejected.json', item)
            cache[key] = item
            return item
        write(folder/'case3d.json', cfg)
        # Existing local memory policy: one worker and a genuine available-memory guard.
        if psutil.virtual_memory().available < limits['memory_before_eval_gib']*2**30:
            raise RuntimeError(f"空きRAMが{limits['memory_before_eval_gib']} GiB未満のため計算を停止しました。")
        evaluation_started[0] = time.monotonic()
        # Reuse only identical physical geometry, ROI, discretization and laws.
        # A changed shape drops the old context before meshing to bound memory.
        current_key = (geometry_key(p), json.dumps(p['materials'], sort_keys=True), cfg['mur'])
        reuse = use_adjoint and live_context is not None and current_key == live_key
        # A newly curved OCC mesh may change slightly on its FIRST native
        # serialization. Solve on the persisted representation itself so the
        # retained 3D field satisfies the same discrete equations after reload.
        mesh_path = folder/'canonical_mesh.vol'
        if reuse:
            mesh, fes = live_context['mesh'], live_context['fes']
            mesh_info = {**live_context['gui_mesh_info'], 'reused_mesh':True}
            progress['warm_starts'] += 1
            emit('solving', message='形状・材料が同一のため、メッシュと準備情報を再利用します。')
        else:
            live_context = None; live_q = None; live_key = None
            import gc
            gc.collect()
            emit('meshing', message='入力形状から3Dメッシュを生成しています。')
            mesh, mesh_info = build_mesh(p, cfg, emit=emit)
            progress['mesh_builds'] += 1
            check_stop()
            mesh.ngmesh.Save(str(mesh_path))
            mesh = ng.Mesh(str(mesh_path))
            if mesh.GetCurveOrder() != exported['numerics']['curve_order']:
                raise RuntimeError('保存メッシュの曲率次数が一致しません。')
            volumes = {name: float(ng.Integrate(1, mesh, definedon=mesh.Materials(name), order=22)) for name in mesh.GetMaterials()}
            errors = {name: abs(volumes.get(name, 0.)/volume-1) for name, volume in mesh_info['expected_volumes_m3'].items()}
            domain_error = abs(sum(volumes.values())/(2*exported['numerics']['extent_mm']*.001)**3-1)
            if max(errors.values()) >= 1e-7 or domain_error >= 1e-7:
                raise RuntimeError('保存された曲面メッシュの材料体積・全領域体積が精度条件を満たしません。')
            mesh_info.update(solved_on_persisted_mesh=True, persisted_material_volume_errors=errors,
                             persisted_total_domain_volume_error=domain_error, reused_mesh=False)
            fes = ng.H1(mesh, order=exported['numerics']['order'], dirichlet='outer')
        write(folder/'mesh_info.json', mesh_info)
        if fes.ndof > 12_000_000:
            raise RuntimeError('自由度がローカル実行の上限12,000,000を超えています。')
        emit('solving', DOF=fes.ndof, message='非線形磁場を計算しています。')
        field_solves += 1
        progress['field_solves'] = field_solves
        context = {} if use_adjoint else None
        with ng.TaskManager():
            phi, result = solver.solve(mesh, fes, cfg, backend=settings['backend'], events=Events(folder), save=False,
                                       setup_backend='gpu-assembly' if settings['backend'] == 'gpu' else 'stock',
                                       initial=live_context['phi'].vec if reuse else None,
                                       reuse_context=live_context if reuse else None, context_out=context)
        if result.get('complete') is not True or not math.isfinite(result['nonlinear_relative_residual']) or result['nonlinear_relative_residual'] >= 1e-12:
            raise RuntimeError('Newton収束条件を満たしていない場は採用できません。')
        metrics = result['metrics']
        if use_adjoint:
            if reuse and 'gui_observation' in live_context:
                context['gui_observation'] = live_context['gui_observation']
            context['gui_mesh_info'] = mesh_info
            live_context, live_key, live_q = context, current_key, key
        result['GUI_acceleration'] = dict(gradient_method=gradient_method if settings['mode']=='optimize' else None,
                                          threads=threads, warm_start=reuse, mesh_reused=reuse)
        metrics['mean_floor_T'] = floor/1000
        write(folder/'result.json', result)
        item = dict(valid=True, J=float(metrics['J']), mean_mT=float(metrics['mean_mT']), label=folder.name,
                    q=q.tolist(), nonlinear_relative_residual=result['nonlinear_relative_residual'])
        cache[key] = item
        feasible = item['mean_mT'] >= floor
        # Keep a single selected native 3D state, rather than every trial's large mesh.
        if selected is None or (feasible and not selected['feasible']) or (feasible == selected['feasible'] and item['J'] < selected['J']):
            selected = {**item, 'feasible': feasible, 'project': p, 'cfg': cfg, 'result': result}
            mesh.ngmesh.Save(str(selected_dir/'mesh.vol'))
            phi.Save(str(selected_dir/'potential.sol'))
            write(selected_dir/'project.json', p)
            write(selected_dir/'case3d.json', cfg)
            write(selected_dir/'result.json', result)
        progress.update(objective=item['J'], mean_mT=item['mean_mT'], nonlinear_residual=result['nonlinear_relative_residual'], converged=True)
        emit('optimizing' if settings['mode'] == 'optimize' else 'exporting', message='この候補の磁場が収束しました。')
        del phi, fes, mesh
        import gc
        gc.collect()
        mesh_path.unlink(missing_ok=True)
        evaluation_started[0] = None
        return item

    try:
        emit('validating')
        if settings['mode'] == 'optimize' and not exported['diagnostics']['optimization_supported']:
            raise ValueError('旧方式の外側角度を先に外側磁石エディタで適用してください。')
        q0 = np.asarray(exported['initial_rad'], dtype=float)
        first = evaluate(q0)
        optimization = dict(success=False, stop_reason='single_analysis', iterations=0,
                            gradient_method='two_rhs_adjoint' if use_adjoint else 'finite_difference_gpu_forward', threads=threads)
        if settings['mode'] == 'optimize':
            from scipy.optimize import minimize
            scale = max(first['J'], 1e-30)
            bounds = np.asarray(exported['bounds_rad'], dtype=float)
            def values(q):
                item = evaluate(q)
                return np.array([item['J']/scale if item['valid'] else item['J'],
                                 item['mean_mT']/floor-1 if floor > 0 else item['mean_mT'],
                                 1. if item['valid'] else -1.])
            jac_cache = {}
            def jacobian(q):
                key = np.asarray(q).tobytes()
                if key in jac_cache:
                    return jac_cache[key]
                base = values(q)
                columns = [None]*len(q)
                needed = list(range(len(q)))
                if use_adjoint:
                    from magnet_gui.solver_adjoint import gradient
                    recovered = evaluate(q, require_context=True)
                    if not recovered['valid'] or live_context is None or live_q != key:
                        raise RuntimeError('現在の角度の収束場がないため、随伴勾配を計算できません。干渉・支持条件を確認してください。')
                    base = values(q)
                    evaluation_started[0] = time.monotonic()
                    emit('optimizing', message='収束場を共有して、目的関数と平均磁場の2本の随伴を計算しています。')
                    with ng.TaskManager():
                        adj = gradient(live_context, project, list(q), emit=emit)
                    progress['adjoint_solves'] += 2
                    needed = [i for i, value in enumerate(adj['gradients_per_variable']['J']) if value is None]
                    write(run/'results'/cache[key]['label']/'adjoint.json', adj)
                    if len(needed) > 2:
                        raise RuntimeError('随伴の形状微分に対応できない変数が3個以上あります。有限差分方式を選ぶか、形状の分岐点を避けてください。')
                    progress['fd_fallback_columns'] += len(needed)
                    for i in range(len(q)):
                        if i not in needed:
                            columns[i] = np.array([adj['gradients_per_variable']['J'][i]/scale,
                                adj['gradients_per_variable']['mean_T'][i]*1000/(floor if floor>0 else 1.), 0.])
                    evaluation_started[0] = None
                for i in needed:
                    step = min(settings['fd_step_rad'], (bounds[i, 1]-bounds[i, 0])/4)
                    trials = []
                    for sign in (1, -1):
                        d = sign*step
                        if not bounds[i, 0] <= q[i]+d <= bounds[i, 1]:
                            continue
                        trial = np.asarray(q).copy(); trial[i] += d
                        value = values(trial)
                        if value[2] > 0:
                            trials.append((d, value))
                    if not trials:
                        raise RuntimeError('角度近傍の幾何条件を満たせず、差分勾配を計算できません。')
                    if len(trials) == 2:
                        derivative = (trials[0][1]-trials[1][1])/(trials[0][0]-trials[1][0])
                    else:
                        derivative = (trials[0][1]-base)/trials[0][0]
                    columns[i] = derivative
                matrix = optimizer_array(np.array(columns).T)
                jac_cache[key] = matrix
                write(run/'results'/cache[key]['label']/'gradient.json',
                      dict(q_rad=list(q), method=gradient_method, scaled_jacobian=matrix.tolist(),
                           full_FEM_difference_columns=needed, objective_scale=scale, mean_floor_mT=floor))
                return matrix
            def callback(q):
                progress['iteration'] += 1
                emit('optimizing', message='SLSQPの反復が終了しました。')
            try:
                optimized = minimize(lambda q: values(q)[0], q0, method='SLSQP', bounds=bounds,
                                     jac=lambda q: optimizer_array(jacobian(q)[0]), callback=callback,
                                     constraints=[{'type': 'ineq', 'fun': lambda q: values(q)[1:], 'jac': lambda q: optimizer_array(jacobian(q)[1:])}],
                                     options={'maxiter': settings['max_iterations'], 'ftol': settings['ftol']})
                final = evaluate(optimized.x)
                optimization = dict(success=bool(optimized.success and final['valid'] and final['mean_mT'] >= floor),
                                    stop_reason='converged' if optimized.success else 'iteration_limit' if optimized.status == 9 else 'not_converged',
                                    message=str(optimized.message), iterations=int(optimized.nit),
                                    gradient_method='two_rhs_adjoint' if use_adjoint else 'finite_difference_gpu_forward', threads=threads,
                                    final_solver_point=optimized.x.tolist(), selected_point=selected['q'])
                optimization['optimizer_success'] = optimization['success']
                if optimization['success'] and not np.array_equal(optimized.x, selected['q']):
                    optimization.update(success=False, stop_reason='selected_best_sample',
                                        message='SLSQPは終了しました。表示する採用場は、途中で得たより良い実行可能点です。この点の停留条件は未確認です。')
            except BudgetReached:
                optimization.update(stop_reason='evaluation_limit', iterations=progress['iteration'])
        check_stop()
        live_context = None
        import gc
        gc.collect()
        emit('exporting', message='3D解・磁場断面・Z方向グラフを保存しています。')
        mesh = ng.Mesh(str(selected_dir/'mesh.vol'))
        fes = ng.H1(mesh, order=exported['numerics']['order'], dirichlet='outer')
        if fes.ndof != selected['result']['DOF'] or mesh.GetCurveOrder() != exported['numerics']['curve_order']:
            raise RuntimeError('採用した3D解の自由度または曲率次数が一致しません。')
        phi = ng.GridFunction(fes); phi.Load(str(selected_dir/'potential.sol'))
        result = selected['result']
        inverse = solver.InverseSteel()
        residual_form = solver.form(mesh, fes, selected['cfg'], inverse)
        residual = phi.vec.CreateVector(); source_residual = phi.vec.CreateVector(); zero = phi.vec.CreateVector(); zero[:] = 0
        residual_form.Apply(phi.vec, residual); residual_form.Apply(zero, source_residual)
        free = np.asarray(fes.FreeDofs(), dtype=bool)
        saved_residual = float(np.linalg.norm(residual.FV().NumPy()[free])/np.linalg.norm(source_residual.FV().NumPy()[free]))
        if not math.isfinite(saved_residual) or saved_residual >= 1e-12:
            raise RuntimeError(f'保存3D解の再読込後の非線形残差が未収束です: {saved_residual}')
        result['saved_state_nonlinear_relative_residual'] = saved_residual
        result['solved_on_persisted_mesh'] = True
        result['optimization'] = optimization
        result['GUI_acceleration_summary'] = {
            name: progress[name] for name in
            ('adjoint_solves', 'fd_fallback_columns', 'mesh_builds', 'warm_starts')
        }
        result['GUI_acceleration_summary'].update(
            gradient_method=gradient_method if settings['mode'] == 'optimize' else None,
            threads=threads, BLAS_threads=1, evaluations=evaluations, field_solves=field_solves)
        result['mean_constraint_passed'] = selected['feasible']
        manifest = export_result(run, selected['project'], mesh, phi, selected['cfg'], result)
        write(run/'output/project.json', selected['project'])
        write(run/'output/gui_result.json', {'result': result, 'manifest': manifest, 'input_hash': exported['project_hash'],
                                          'evaluations': evaluations, 'field_solves':field_solves,
                                          'mode': settings['mode'], 'backend': settings['backend']})
        check_stop()
        # The verified export now owns the native 3D field. Avoid storing a
        # second copy of the same large mesh and potential in the work area.
        write(selected_dir/'field_pointer.json', {'native_field':'../../output/field_state', 'verified':True})
        for filename in ('mesh.vol', 'potential.sol'):
            target = (selected_dir/filename).resolve()
            if target.parent != selected_dir.resolve() or not target.is_relative_to(run):
                raise RuntimeError('一時場の整理先が管理runの外です。')
            target.unlink()
        progress.update(objective=selected['J'], mean_mT=selected['mean_mT'],
                        nonlinear_residual=selected['nonlinear_relative_residual'], selected_evaluation=selected['label'], converged=True)
        status.update(status='completed', stage='completed', message='収束した磁場を保存しました。', finished_at=utc(), updated_at=utc(),
                      progress=progress, result_id=run.name, error=None)
        write(run/'worker_status.json', status)
    except BaseException as exc:
        cancelled = isinstance(exc, Cancelled)
        status.update(status='cancelled' if cancelled else 'failed', stage='cancelled' if cancelled else 'failed',
                      error=str(exc), message=str(exc), result_id=None, finished_at=utc(), updated_at=utc(), progress=progress)
        write(run/'worker_status.json', status)
        if not cancelled:
            traceback.print_exc()
        return 0 if cancelled else 1
    finally:
        shutdown.set(); monitor.join(timeout=5)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
