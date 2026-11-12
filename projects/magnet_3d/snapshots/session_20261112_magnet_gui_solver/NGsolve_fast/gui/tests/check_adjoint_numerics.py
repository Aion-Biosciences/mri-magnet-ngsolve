"""Explicit, bounded GPU adjoint validation; never collected by pytest.

Run only inside a fresh tools/manage.py prepared run. At most two selected
columns and two steps are compared by independently remeshed nonlinear FEM.
The residual/ALE check is separate from remeshing noise and performs no solve.
Windows should wrap this process with its own wall-clock measurement.
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import gc
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
import threading
import time
import traceback

for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[key] = '1'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False), encoding='utf-8')


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--label', default='adjoint_numerics')
    parser.add_argument('--columns', default='0', help='One or two indices, not an exhaustive FD gradient')
    parser.add_argument('--steps', default='0.0001,0.00005')
    parser.add_argument('--source-state', type=Path, help='Read-only existing field_state folder; verify on its exact mesh')
    parser.add_argument('--threads', type=int, choices=(1, 2, 4), default=1)
    parser.add_argument('--full-gradient', action='store_true')
    parser.add_argument('--skip-remesh-fd', action='store_true', help='Only field/adjoint/residual checks for thread timings')
    parser.add_argument('--skip-ale', action='store_true')
    parser.add_argument('--deformed-field-check', action='store_true',
                        help='Small synthetic designs only: cold CPU nonlinear checks on the same deformed mesh')
    args = parser.parse_args()
    run = args.run.resolve()
    if run.parent.name != 'runs' or not (run/'config/experiment.json').is_file() or not (run/'project_input.json').is_file():
        raise ValueError('A managed prepared run with a pinned GUI project is required')
    if not re.fullmatch('[A-Za-z0-9_-]+', args.label):
        raise ValueError('Simple new validation label required')
    folder = run/'validation'/args.label
    folder.mkdir(exist_ok=False)
    columns = [int(value) for value in args.columns.split(',')]
    steps = [float(value) for value in args.steps.split(',')]
    if not 1 <= len(columns) <= 2 or len(set(columns)) != len(columns):
        raise ValueError('Select one or two distinct FD columns')
    if not 1 <= len(steps) <= 2 or any(not math.isfinite(h) or not 0 < h <= .01 for h in steps):
        raise ValueError('Select one or two finite positive steps no larger than .01 rad')
    sys.path[:0] = [str(run/'code'), str(run/'gui')]
    import numpy as np
    import ngsolve as ng
    import psutil
    import accelerated_solver as solver
    from forward3d import field
    from phase_markers import NoMarkers
    from magnet_gui.solver_adapter import export_case, candidate_project, build_mesh, roi_points, analyze_roi
    from magnet_gui.solver_adjoint import gradient, residual_shape
    from magnet_gui.solver_motion import GeometryMotion, NonDifferentiableGeometry
    from magnet_gui.geometry import check_geometry
    ng.SetNumThreads(args.threads)
    solver.roi_points, solver.analyze = roi_points, analyze_roi
    project = read(run/'project_input.json')
    if args.deformed_field_check and not project.get('metadata', {}).get('synthetic_validation'):
        raise ValueError('Deformed full-field checks are restricted to labelled small synthetic designs')
    exported = export_case(project)
    q = np.asarray(exported['initial_rad'])
    if any(not 0 <= j < len(q) for j in columns):
        raise ValueError('Selected column outside active design variables')
    report = dict(status='running', started_at=utc(), script_sha256=digest(Path(__file__)),
                  project_hash=exported['project_hash'], threads=args.threads, BLAS_threads=1,
                  selected_columns=columns, steps_rad=steps, full_gradient=args.full_gradient,
                  field_solves=0, maximum_new_FD_solves=2*len(columns)*len(steps),
                  maximum_deformed_field_solves=2*len(columns)*len(steps) if args.deformed_field_check else 0,
                  acceptance_limits=dict(native_field_relative_l2=1e-8, native_ROI_vector_max_T=1e-10,
                     residual_ALE_relative=1e-5, remesh_gradient_relative=.03,
                     remesh_gradient_absolute_J=1e-7, remesh_gradient_absolute_mean_T=1e-8,
                     deformed_field_relative=.001, deformed_field_absolute_J=1e-8,
                     deformed_field_absolute_mean_T=1e-10),
                  note='Remesh finite differences measure the existing GUI method; ALE residual differentiation is checked separately.')
    write(folder/'report.json', report)
    started = time.perf_counter()
    stage_start = [time.monotonic()]
    shutdown = threading.Event()

    def watchdog():
        process = psutil.Process()
        while not shutdown.wait(3):
            memory = psutil.virtual_memory()
            rss = process.memory_info().rss
            write(folder/'heartbeat.json', dict(utc=utc(), RSS_bytes=rss,
                  note='Process heartbeat only, not numerical progress'))
            if rss > 24*2**30 or memory.available < 8*2**30 or time.monotonic()-stage_start[0] > 1200:
                write(folder/'failure.json', dict(error='Validation memory/time protection limit', utc=utc()))
                os._exit(3)
    watcher = threading.Thread(target=watchdog, daemon=True)
    watcher.start()

    def emit(stage, **values):
        record = dict(utc=utc(), stage=stage, **values)
        with (folder/'progress.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(record, allow_nan=False)+'\n')
        print(json.dumps(record), flush=True)

    class Events:
        markers = NoMarkers()
        def __init__(self, target):
            self.folder = target
        def emit(self, stage, **values):
            emit(stage, **values)

    def current_mesh(p, cfg, destination):
        geometry = check_geometry(p, trusted_source=read(run/'project_source.json') if (run/'project_source.json').is_file() else None)
        write(destination/'geometry.json', geometry)
        if geometry['status'] != 'passed':
            raise RuntimeError('Validation candidate violates unchanged geometry constraints')
        mesh, info = build_mesh(p, cfg, emit=emit)
        mesh.ngmesh.Save(str(destination/'mesh.vol'))
        mesh = ng.Mesh(str(destination/'mesh.vol'))
        if mesh.GetCurveOrder() != exported['numerics']['curve_order']:
            raise RuntimeError('Persisted mesh curve order changed')
        volumes = {name: float(ng.Integrate(1, mesh, definedon=mesh.Materials(name), order=22)) for name in mesh.GetMaterials()}
        errors = {name: abs(volumes.get(name, 0.)/value-1) for name, value in info['expected_volumes_m3'].items()}
        domain_error = abs(sum(volumes.values())/(2*exported['numerics']['extent_mm']*.001)**3-1)
        if max(errors.values()) >= 1e-7 or domain_error >= 1e-7:
            raise RuntimeError('Persisted mesh volume accuracy failed')
        info.update(persisted_material_volume_errors=errors, persisted_total_domain_volume_error=domain_error)
        write(destination/'mesh_info.json', info)
        return mesh

    def solve(p, label, supplied_mesh=None, keep_context=False):
        stage_start[0] = time.monotonic()
        if psutil.virtual_memory().available < 16*2**30:
            raise RuntimeError('Validation requires at least 16 GiB available host RAM')
        destination = folder/label
        destination.mkdir(exist_ok=False)
        cfg = export_case(p)['cfg']
        write(destination/'case3d.json', cfg)
        mesh = supplied_mesh if supplied_mesh is not None else current_mesh(p, cfg, destination)
        fes = ng.H1(mesh, order=exported['numerics']['order'], dirichlet='outer')
        if fes.ndof > 12_000_000:
            raise RuntimeError('Local validation DOF limit exceeded')
        ctx = {}
        before = time.perf_counter()
        with ng.TaskManager():
            phi, result = solver.solve(mesh, fes, cfg, backend='gpu', initial=None, save=False,
                                       setup_backend='gpu-assembly', context_out=ctx, events=Events(destination))
        if not result['complete'] or result['nonlinear_relative_residual'] >= 1e-12:
            raise RuntimeError('Unconverged validation field rejected')
        report['field_solves'] += 1
        result['driver_solve_call_s'] = time.perf_counter()-before
        write(destination/'result.json', result)
        phi.Save(str(destination/'potential.sol'))
        if supplied_mesh is not None:
            mesh.ngmesh.Save(str(destination/'mesh.vol'))
        if keep_context:
            return ctx, result
        values = dict(J=result['metrics']['J'], mean_T=result['metrics']['mean_mT']/1000)
        del ctx, phi, fes, mesh
        gc.collect()
        return values, result

    try:
        source_mesh_hash = None
        source_state = args.source_state.resolve() if args.source_state else None
        native_mesh = None
        if source_state:
            saved_cfg = read(source_state/'case3d.json')
            for key in ('layout', 'magnets', 'ROI', 'objective', 'constraints', 'mur', 'gui_materials', 'gui_numerics'):
                if saved_cfg[key] != exported['cfg'][key]:
                    raise ValueError(f'Saved state physical condition differs: {key}')
            metadata = read(source_state/'metadata.json')
            if metadata['space']['order'] != exported['numerics']['order']:
                raise ValueError('Saved state FE order differs')
            source_mesh_hash = digest(source_state/'mesh.vol')
            native_mesh = ng.Mesh(str(source_state/'mesh.vol'))
            if native_mesh.GetCurveOrder() != exported['numerics']['curve_order']:
                raise ValueError('Saved state curve order differs')
        ctx, forward = solve(project, 'base', native_mesh, True)
        report['base_forward'] = {key: forward[key] for key in ('DOF', 'Newton_updates', 'CG_iterations', 'nonlinear_relative_residual', 'metrics', 'driver_solve_call_s')}
        if source_state:
            saved_phi = ng.GridFunction(ctx['fes'])
            saved_phi.Load(str(source_state/'potential.sol'))
            delta = saved_phi.vec.FV().NumPy()-ctx['phi'].vec.FV().NumPy()
            samples = ctx['roi_samples']
            xyz = samples['points_mm']*.001
            mapped = ctx['mesh'](xyz[:, 0], xyz[:, 1], xyz[:, 2])
            for key in ('x', 'y', 'z', 'nr', 'VorB', 'facetnr', 'eb'):
                mapped[key] = samples['mapped_'+key]
            saved_B = np.asarray(field(ctx['mesh'], saved_phi, ctx['cfg'], ctx['inv'])(mapped)).reshape(-1, 3)
            comparison = dict(phi_relative_l2=float(np.linalg.norm(delta)/np.linalg.norm(ctx['phi'].vec.FV().NumPy())),
                              ROI_vector_max_T=float(np.linalg.norm(saved_B-samples['B_T'], axis=1).max()))
            comparison['passed'] = (comparison['phi_relative_l2'] < report['acceptance_limits']['native_field_relative_l2']
                                    and comparison['ROI_vector_max_T'] < report['acceptance_limits']['native_ROI_vector_max_T'])
            report['saved_field_comparison'] = comparison
            del saved_phi, saved_B, delta
        stage_start[0] = time.monotonic()
        with ng.TaskManager():
            adjoint = gradient(ctx, project, q, only_columns=None if args.full_gradient else columns, emit=emit)
        write(folder/'adjoint.json', adjoint)
        report['adjoint'] = adjoint
        write(folder/'report.json', report)
        if adjoint['fallback_columns']:
            raise RuntimeError('Selected validation sensitivity has an unsupported/nonsmooth geometry branch')
        if not args.skip_ale:
            mesh, fes, cfg, phi = (ctx[key] for key in ('mesh', 'fes', 'cfg', 'phi'))
            free = np.asarray(fes.FreeDofs(), bool)
            with ng.TaskManager():
                motion = GeometryMotion(mesh, project, q, ctx['gui_observation'].elements)
                checks = []
                for j in columns:
                    stage_start[0] = time.monotonic()
                    velocity = motion.make(j)
                    db = motion.dbr(j)
                    dbr = mesh.MaterialCF({name: ng.CF(tuple(value)) for name, value in db.items()}, default=ng.CF((0, 0, 0)))
                    exact = residual_shape(mesh, fes, cfg, ctx['inv'], phi, velocity, dbr).FV().NumPy().copy()
                    for h in (1e-4, 1e-5):
                        residuals = []
                        for sign in (-1, 1):
                            deform = None
                            if hasattr(velocity, 'vec'):
                                deform = ng.GridFunction(motion.vector)
                                deform.vec.data = sign*h*velocity.vec
                            moved = copy.deepcopy(cfg)
                            for name, value in db.items():
                                moved['magnets'][name]['Br_xyz_T'] = (np.asarray(cfg['magnets'][name]['Br_xyz_T'])+sign*h*np.asarray(value)).tolist()
                            try:
                                if deform is not None:
                                    mesh.SetDeformation(deform)
                                residual = phi.vec.CreateVector()
                                solver.form(mesh, fes, moved, ctx['inv']).Apply(phi.vec, residual)
                                residuals.append(residual.FV().NumPy().copy())
                            finally:
                                if deform is not None:
                                    mesh.UnsetDeformation()
                        finite_difference = (residuals[1]-residuals[0])/(2*h)
                        relative = float(np.linalg.norm((finite_difference-exact)[free])/max(np.linalg.norm(exact[free]), 1e-30))
                        row = dict(column=j, step_rad=h, relative_error=relative,
                                   passed=relative < report['acceptance_limits']['residual_ALE_relative'])
                        checks.append(row)
                        emit('residual_ALE_checked', **row)
                report['residual_ALE_checks'] = checks
            del motion, velocity, exact, residuals, finite_difference, deform
        if args.deformed_field_check:
            mesh, fes, cfg, phi = (ctx[key] for key in ('mesh', 'fes', 'cfg', 'phi'))
            checks = []
            with ng.TaskManager():
                motion = GeometryMotion(mesh, project, q, ctx['gui_observation'].elements)
                for j in columns:
                    velocity = motion.make(j)
                    for index, h in enumerate(steps):
                        values = []
                        for sign, tag in ((-1, 'minus'), (1, 'plus')):
                            stage_start[0] = time.monotonic()
                            trial = q.copy(); trial[j] += sign*h
                            trial_project = candidate_project(project, trial)
                            changed = export_case(trial_project)['cfg']
                            # Only the exact generated Br is taken from the trial
                            # CAD. Geometry follows x+h*V on the same FE topology;
                            # this is a consistency/Taylor check, not remeshing.
                            destination = folder/f'deformed_{j}_{index}_{tag}'
                            destination.mkdir(exist_ok=False)
                            write(destination/'case3d.json', changed)
                            deform = None
                            if hasattr(velocity, 'vec'):
                                deform = ng.GridFunction(motion.vector)
                                deform.vec.data = sign*h*velocity.vec
                                np.save(destination/'deformation_coefficients.npy', deform.vec.FV().NumPy())
                            try:
                                if deform is not None:
                                    mesh.SetDeformation(deform)
                                # Independent native assembly avoids assuming
                                # the GPU geometry cache follows SetDeformation.
                                trial_phi, result = solver.solve(mesh, fes, changed, backend='cpu',
                                    initial=None, save=False, setup_backend='stock', events=Events(destination))
                                if not result['complete'] or result['nonlinear_relative_residual'] >= 1e-12:
                                    raise RuntimeError('Unconverged deformed field rejected')
                                report['field_solves'] += 1
                                write(destination/'result.json', result)
                                trial_phi.Save(str(destination/'reference_mesh_coefficients.sol'))
                                write(destination/'reconstruction.json', dict(
                                    base_mesh='../base/mesh.vol',
                                    deformation='deformation_coefficients.npy' if deform is not None else None,
                                    purpose='Same-topology linearized ALE validation, not a published result field'))
                                values.append(dict(J=result['metrics']['J'], mean_T=result['metrics']['mean_mT']/1000))
                            finally:
                                if deform is not None:
                                    mesh.UnsetDeformation()
                            del trial_phi
                        comparisons = {}
                        for name in ('J', 'mean_T'):
                            exact = adjoint['gradients_per_variable'][name][j]
                            fd = (values[1][name]-values[0][name])/(2*h)
                            error = abs(exact-fd)
                            absolute_limit = report['acceptance_limits']['deformed_field_absolute_'+name]
                            limit = absolute_limit+report['acceptance_limits']['deformed_field_relative']*max(abs(exact), abs(fd))
                            comparisons[name] = dict(adjoint=exact, finite_difference=fd, absolute_error=error,
                                relative_error=error/max(abs(exact), abs(fd), 1e-30), acceptance_absolute=limit, passed=error <= limit,
                                forward_Taylor_remainder=values[1][name]-adjoint['values'][name]-h*exact,
                                backward_Taylor_remainder=values[0][name]-adjoint['values'][name]+h*exact)
                        row = dict(column=j, step_rad=h, comparisons=comparisons, values=values,
                                   nonlinear_backend='cpu_stock', same_FE_topology=True,
                                   geometry_path='x+h*V; actual generated Br at q+h',
                                   interpretation='Checks the adjoint derivative of the same discrete model; independent remesh comparisons remain separate')
                        checks.append(row)
                        report['deformed_field_checks'] = checks
                        write(folder/'report.json', report)
                        emit('deformed_field_checked', column=j, step_rad=h, comparisons=comparisons)
            del motion, velocity, deform
        # Release the large GPU/BDDC state before independent remesh FD solves.
        base_values = adjoint['values']
        del ctx, native_mesh
        if not args.skip_ale or args.deformed_field_check:
            del mesh, fes, phi
        gc.collect()
        remesh = []
        if not args.skip_remesh_fd:
            for j in columns:
                bounds = exported['bounds_rad'][j]
                for index, h in enumerate(steps):
                    if not bounds[0] <= q[j]-h < q[j]+h <= bounds[1]:
                        raise ValueError('Selected central FD crosses a variable bound; choose an interior column')
                    values = []
                    for sign, tag in ((-1, 'minus'), (1, 'plus')):
                        trial = q.copy()
                        trial[j] += sign*h
                        value, _ = solve(candidate_project(project, trial), f'fd_{j}_{index}_{tag}')
                        values.append(value)
                    comparisons = {}
                    for name in ('J', 'mean_T'):
                        exact = adjoint['gradients_per_variable'][name][j]
                        fd = (values[1][name]-values[0][name])/(2*h)
                        error = abs(exact-fd)
                        absolute_limit = report['acceptance_limits']['remesh_gradient_absolute_'+name]
                        limit = absolute_limit + report['acceptance_limits']['remesh_gradient_relative']*max(abs(exact), abs(fd))
                        comparisons[name] = dict(adjoint=exact, finite_difference=fd, absolute_error=error,
                            relative_error=error/max(abs(exact), abs(fd), 1e-30), acceptance_absolute=limit, passed=error <= limit)
                    remesh.append(dict(column=j, step_rad=h, comparisons=comparisons, values=values))
                    report['remesh_FD_checks'] = remesh
                    write(folder/'report.json', report)
                    emit('remesh_FD_checked', column=j, step_rad=h, comparisons=comparisons)
        if source_state and digest(source_state/'mesh.vol') != source_mesh_hash:
            raise RuntimeError('Read-only native mesh changed')
        checks = [report.get('saved_field_comparison', {}).get('passed', True)]
        checks.extend(row['passed'] for row in report.get('residual_ALE_checks', []) if row['step_rad'] == 1e-5)
        checks.extend(item['passed'] for row in remesh for item in row['comparisons'].values())
        checks.extend(item['passed'] for row in report.get('deformed_field_checks', []) for item in row['comparisons'].values())
        report.update(status='passed' if all(checks) else 'failed', complete=True, finished_at=utc(),
                      driver_elapsed_s=time.perf_counter()-started,
                      speedup_claim='None: this is a bounded numerical check, not an optimization benchmark')
        write(folder/'report.json', report)
        return 0 if all(checks) else 1
    except BaseException as exc:
        report.update(status='failed', complete=False, error=str(exc), finished_at=utc(), driver_elapsed_s=time.perf_counter()-started)
        write(folder/'report.json', report)
        traceback.print_exc()
        return 1
    finally:
        shutdown.set()
        watcher.join(timeout=5)


if __name__ == '__main__':
    raise SystemExit(main())
