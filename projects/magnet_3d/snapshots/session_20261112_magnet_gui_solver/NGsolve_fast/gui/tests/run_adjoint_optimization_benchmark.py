"""Explicit Windows-host comparison of two complete GUI optimization jobs.

Not collected by pytest. Without --execute this only describes the requested
comparison. Each method uses App.jobs.start, a fresh managed run, the same input
snapshot, and the same stopping/accuracy settings. No reference files are written.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time

for _key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[_key] = '1'

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'gui'))


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def sha_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            digest.update(block)
    return digest.hexdigest()


def reference_hashes():
    return {str(path.relative_to(ROOT/'reference')): sha_file(path)
            for path in sorted((ROOT/'reference').rglob('*')) if path.is_file()}


def source_project(args):
    if args.project:
        project = read(args.project)
        source = dict(kind='explicit_project', path=str(Path(args.project).resolve()),
                      file_sha256=sha_file(args.project))
    else:
        from adjoint_test_projects import cylinder_two_variable_project, prism_two_variable_project
        project = cylinder_two_variable_project() if args.fixture == 'cylinder' else prism_two_variable_project()
        source = dict(kind='synthetic_fixture', fixture=args.fixture,
                      description='Small labelled numerical test; not the original 98-magnet design.')
    from magnet_gui.solver_adapter import export_case
    exported = export_case(project)
    if not exported['initial_rad']:
        raise ValueError('The benchmark requires at least one active angle.')
    return project, exported, source


def collect_job(job, elapsed):
    """Retain every completed evaluation's residual and all recorded gradients."""
    run = ROOT/'runs'/job['id']
    from magnet_gui.schema import project_digest
    summary = dict(job=job, host_wall_s=elapsed, run=str(run.relative_to(ROOT)),
                   exact_input_digest=project_digest(read(run/'project_input.json')),
                   input_file_sha256=sha_file(run/'project_input.json'),
                   execution_settings=read(run/'config/gui_solver.json'),
                   gui_runtime_manifest=read(run/'validation/gui_runtime_manifest.json'),
                   solver_sources_manifest=read(run/'validation/solver_sources.json'))
    fields, gradients, adjoints = [], [], []
    for folder in sorted((run/'results').glob('eval_*')):
        if (folder/'result.json').is_file():
            result = read(folder/'result.json')
            fields.append(dict(evaluation=folder.name, complete=result.get('complete'),
                               nonlinear_relative_residual=result.get('nonlinear_relative_residual'),
                               max_linear_relative_residual=max((row.get('linear', {}).get('actual_relative_residual', 0.)
                                                                for row in result.get('history', [])), default=None),
                               DOF=result.get('DOF'), Newton_updates=result.get('Newton_updates'),
                               CG_iterations=result.get('CG_iterations'), metrics=result.get('metrics'),
                               acceleration=result.get('GUI_acceleration')))
        if (folder/'gradient.json').is_file():
            gradients.append(dict(evaluation=folder.name, **read(folder/'gradient.json')))
        if (folder/'adjoint.json').is_file():
            adjoints.append(dict(evaluation=folder.name, **read(folder/'adjoint.json')))
    summary.update(fields=fields, gradients=gradients, adjoints=adjoints,
                   all_saved_fields_converged=bool(fields) and all(
                       row['complete'] is True and isinstance(row['nonlinear_relative_residual'], (float, int))
                       and math.isfinite(row['nonlinear_relative_residual'])
                       and 0 <= row['nonlinear_relative_residual'] < 1e-12 for row in fields))
    if (run/'output/gui_result.json').is_file():
        saved = read(run/'output/gui_result.json')
        result = saved['result']
        summary.update(optimization=result.get('optimization'), selected_metrics=result['metrics'],
                       selected_nonlinear_relative_residual=result['nonlinear_relative_residual'],
                       saved_state_nonlinear_relative_residual=result.get('saved_state_nonlinear_relative_residual'),
                       evaluations=saved['evaluations'], field_solves=saved.get('field_solves'),
                       storage=saved['manifest'])
    if job['status'] != 'completed' and (run/'logs/solver.log').is_file():
        summary['failure_log_tail'] = (run/'logs/solver.log').read_text(encoding='utf-8')[-8000:]
    return summary


def compare(records, expected_digest):
    if len(records) != 2 or any(row['job']['status'] != 'completed' for row in records):
        return dict(comparable_completed_pair=False, reason='Both methods did not finish with a saved converged field.')
    fd, adj = records
    common_settings = ('max_iterations', 'max_evaluations', 'fd_step_rad', 'ftol', 'threads', 'BLAS_threads', 'resource_limits')
    same_settings = all(fd['execution_settings'][key] == adj['execution_settings'][key] for key in common_settings)
    same_input = fd['exact_input_digest'] == adj['exact_input_digest'] == expected_digest
    same_code = (fd['gui_runtime_manifest'] == adj['gui_runtime_manifest']
                 and fd['solver_sources_manifest'] == adj['solver_sources_manifest'])
    initial = {}
    for key in ('J', 'mean_mT'):
        initial[key+'_absolute_difference'] = abs(fd['fields'][0]['metrics'][key]-adj['fields'][0]['metrics'][key])
    quality = {}
    for key in ('J', 'mean_mT', 'total_RMS_ppm', 'residual_RMS_ppm'):
        if key in fd['selected_metrics'] and key in adj['selected_metrics']:
            a, b = fd['selected_metrics'][key], adj['selected_metrics'][key]
            quality[key] = dict(finite_difference=a, adjoint=b, absolute_difference=abs(a-b),
                                relative_difference=abs(a-b)/abs(a) if a else None)
    a = fd.get('optimization', {}).get('selected_point')
    b = adj.get('optimization', {}).get('selected_point')
    angle_difference = max(abs(x-y) for x, y in zip(a, b)) if a is not None and b is not None and len(a) == len(b) else None
    trustworthy = same_input and same_settings and same_code and all(row['all_saved_fields_converged'] for row in records)
    return dict(comparable_completed_pair=trustworthy, exact_input_identical=same_input,
                numerical_and_stopping_settings_identical=same_settings,
                runtime_code_identical=same_code,
                both_optimizer_successful=all(row.get('optimization', {}).get('success') is True for row in records),
                stop_reasons={row['job']['gradient_method']:row.get('optimization', {}).get('stop_reason') for row in records},
                host_wall_time_ratio_FD_over_adjoint=fd['host_wall_s']/adj['host_wall_s'] if trustworthy else None,
                time_ratio_scope='Descriptive measured time to each recorded stop condition, including preparation, field solves, gradients, export and process shutdown; inspect quality and stop reasons before claiming equivalent optimized outcomes.',
                initial_metrics=initial, final_quality=quality, max_selected_angle_difference_rad=angle_difference,
                full_field_numerical_equivalence_certified=False,
                note='A small fixed-input gradient/field validation is separate. Different optimization endpoints are not a GPU numerical-error measurement.')


def execute(args, project, exported, source):
    if os.name != 'nt':
        raise RuntimeError('Use Windows Python: this benchmark uses the Windows host clock.')
    report = Path(args.report).resolve()
    if report.parent != (ROOT/'gui/validation').resolve() or report.suffix != '.json':
        raise ValueError('Choose a new JSON report directly in gui/validation.')
    report.parent.mkdir(exist_ok=True)
    # Reserve only this new result. Later updates are restricted to that owned path.
    with report.open('x', encoding='utf-8') as stream:
        stream.write('{}\n')
    from magnet_gui.server import App
    from magnet_gui.jobs import write, read as read_state
    from magnet_gui.schema import project_digest
    evidence = dict(scope='Two serialized optimization jobs through the actual GUI job pipeline',
                    created_at_UTC=datetime.now(timezone.utc).isoformat(),
                    project_source=source, exact_input_digest=project_digest(project),
                    initial_rad=exported['initial_rad'], bounds_rad=exported['bounds_rad'], numerics=exported['numerics'],
                    methods=['finite_difference', 'adjoint'], threads=args.threads, BLAS_threads=1,
                    max_iterations=args.max_iterations, driver_sha256=sha_file(__file__), jobs=[], complete=False,
                    clock='Windows time.perf_counter; starts before App.jobs.start, stops after terminal worker and host process exit record')
    before = reference_hashes()
    app = None
    running = None
    try:
        write(report, evidence)
        for method in evidence['methods']:
            # Give both methods fresh host-side geometry caches. Availability is
            # the same preflight that the GUI performs before enabling its button.
            app = App(ROOT)
            availability = app.jobs.availability()
            if not availability['optimize']['available']:
                raise RuntimeError(availability['optimize']['reason'])
            evidence['device'] = availability.get('device')
            started = time.perf_counter()
            job = app.jobs.start(copy.deepcopy(project), 'optimize',
                                 dict(max_iterations=args.max_iterations, gradient_method=method, threads=args.threads))
            running = job['id']
            print(json.dumps(dict(started=running, method=method, threads=args.threads)), flush=True)
            last = None
            while True:
                state = app.jobs.get(running)
                progress = state.get('progress', {})
                marker = (state['status'], state.get('stage'), progress.get('iteration'), progress.get('evaluations'))
                if marker != last:
                    print(json.dumps(dict(id=running, status=state['status'], stage=state.get('stage'), progress=progress)), flush=True)
                    last = marker
                host_path = ROOT/'runs'/running/'host_execution.json'
                # A terminal numerical status can precede process cleanup/export shutdown.
                if state['status'] in ('completed', 'failed', 'cancelled') and read_state(host_path, {}).get('finished_at'):
                    elapsed = time.perf_counter()-started
                    break
                time.sleep(.2)
            record = collect_job(state, elapsed)
            evidence['jobs'].append(record)
            running = None
            write(report, evidence)
            if state['status'] != 'completed':
                break
        evidence['comparison'] = compare(evidence['jobs'], evidence['exact_input_digest'])
        evidence['complete'] = bool(evidence['comparison']['comparable_completed_pair'])
    except BaseException as exc:
        evidence['error'] = str(exc) or type(exc).__name__
        if running:
            app.jobs.cancel(running)
            evidence['cancellation_requested_for'] = running
        raise
    finally:
        after = reference_hashes()
        evidence['reference_files'] = len(before)
        evidence['reference_unchanged'] = before == after
        evidence['reference_hash_changes'] = [name for name in sorted(before.keys() | after.keys()) if before.get(name) != after.get(name)]
        evidence['finished_at_UTC'] = datetime.now(timezone.utc).isoformat()
        write(report, evidence)
    print(json.dumps(dict(report=str(report), complete=evidence['complete'], comparison=evidence.get('comparison')), ensure_ascii=True), flush=True)
    return 0 if evidence['complete'] and evidence['reference_unchanged'] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--fixture', choices=('cylinder', 'prism'), default='cylinder')
    parser.add_argument('--project', type=Path, help='Use this exact project JSON instead of the synthetic fixture.')
    parser.add_argument('--report', type=Path, help='New JSON path directly in gui/validation; required with --execute.')
    parser.add_argument('--threads', type=int, choices=(1, 2, 4), default=1)
    parser.add_argument('--max-iterations', type=int, default=25)
    args = parser.parse_args()
    if not 1 <= args.max_iterations <= 100:
        parser.error('--max-iterations must be between 1 and 100')
    if args.execute and args.report is None:
        parser.error('--execute requires a new --report path')
    project, exported, source = source_project(args)
    if not args.execute:
        from magnet_gui.schema import project_digest
        print(json.dumps(dict(mode='dry-run', methods=['finite_difference', 'adjoint'], source=source,
                              exact_input_digest=project_digest(project), numerics=exported['numerics'],
                              active_variables=len(exported['initial_rad']), threads=args.threads,
                              max_iterations=args.max_iterations, new_FEM_solves=0), ensure_ascii=True, indent=2))
        return 0
    return execute(args, project, exported, source)


if __name__ == '__main__':
    raise SystemExit(main())
