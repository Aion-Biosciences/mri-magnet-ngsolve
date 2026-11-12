"""Explicit small outer-magnet hybrid check through the standard GUI pipeline.

Default is a geometry-only dry run. --execute and a new --report JSON path in
gui/validation are both required to start one GPU optimization iteration. This
checks the inner adjoint / outer finite-difference routing, not mathematical
accuracy of an adjoint derivative on the moving circular yoke. --recheck reads
an existing report and its saved histories without launching any computation.
"""
from __future__ import annotations

import argparse
import ast
import copy
from datetime import datetime, timezone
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
from run_adjoint_optimization_benchmark import collect_job, read, reference_hashes, sha_file


def fallback_budget(worker_path):
    """Read the unchanged per-gradient FD cap from the frozen worker source."""
    tree = ast.parse(worker_path.read_text(encoding='utf-8'))
    budgets = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.If) or not isinstance(node.test, ast.Compare):
            continue
        check = node.test
        if (len(check.ops) == 1 and isinstance(check.ops[0], ast.Gt)
                and isinstance(check.left, ast.Call) and isinstance(check.left.func, ast.Name)
                and check.left.func.id == 'len' and len(check.left.args) == 1
                and isinstance(check.left.args[0], ast.Name) and check.left.args[0].id == 'needed'
                and len(check.comparators) == 1 and isinstance(check.comparators[0], ast.Constant)
                and any(isinstance(child, ast.Raise) for statement in node.body for child in ast.walk(statement))):
            budgets.append(check.comparators[0].value)
    if budgets != [2]:
        raise ValueError(f'Expected unchanged FD fallback budget 2, found {budgets!r}')
    return budgets[0]


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def residual_ok(value, threshold):
    return finite(value) and 0 <= value < threshold


def check_newton_linear(stats):
    """Match LinearBackend.solve's existing adaptive true-residual guard."""
    actual, tolerance = stats.get('actual_relative_residual'), stats.get('tolerance')
    # The backend's zero-RHS fast path records zero iterations/residual/time,
    # and intentionally has neither a tolerance nor any CG attempts.
    zero_rhs = (tolerance is None and stats.get('iterations') == 0 and actual == 0
                and stats.get('cg_s') == 0 and not stats.get('attempts'))
    if zero_rhs:
        return dict(passed=True, criterion='recorded_zero_RHS_fast_path',
                    actual_relative_residual=actual, requested_tolerance=None, guard=None)
    guard = max(1e-8, 10*tolerance) if finite(tolerance) and tolerance > 0 else None
    return dict(passed=guard is not None and finite(actual) and 0 <= actual <= guard,
                criterion='actual_relative_residual <= max(1e-8, 10 * recorded_tolerance)',
                actual_relative_residual=actual, requested_tolerance=tolerance, guard=guard)


def annotate_newton_linear_checks(record):
    """Read every saved Newton history, preserving residual/tolerance evidence."""
    run = (ROOT/record['run']).resolve()
    if run.parent != (ROOT/'runs').resolve():
        raise ValueError('The recorded run must be a direct child of runs/.')
    source = run/'code/accelerated_solver.py'
    # Verify the actual frozen runtime guard rather than assuming a new policy.
    tree = ast.parse(source.read_text(encoding='utf-8'))
    expected = ast.dump(ast.parse('rel > max(1e-8, 10*tol)', mode='eval').body)
    guards = [node for node in ast.walk(tree) if isinstance(node, ast.If)
              and ast.dump(node.test) == expected
              and any(isinstance(child, ast.Raise) for statement in node.body for child in ast.walk(statement))]
    if len(guards) != 1:
        raise ValueError('The frozen solver does not contain the expected original true-residual guard.')
    total, passed = 0, True
    for field in record.get('fields', []):
        path = (run/'results'/field['evaluation']/'result.json').resolve()
        if path.parent.parent != run/'results':
            raise ValueError('Invalid saved evaluation path.')
        saved = read(path)
        history = saved.get('history')
        checks = []
        if isinstance(history, list):
            for index, row in enumerate(history):
                check = check_newton_linear(row.get('linear', {}))
                checks.append(dict(history_index=index, Newton_iteration=row.get('iteration'), **check))
        # A converged warm-start may legitimately require no Newton updates.
        valid_history = isinstance(history, list) and saved.get('Newton_updates') == len(history)
        field['linear_history_validation'] = dict(
            passed=valid_history and all(row['passed'] for row in checks),
            valid_history_length=valid_history, history=checks,
            source=str(path.relative_to(ROOT)), source_sha256=sha_file(path))
        total += len(checks)
        passed &= field['linear_history_validation']['passed']
    record['Newton_linear_validation'] = dict(
        passed=bool(record.get('fields')) and passed, saved_linear_solves=total,
        guard_source=str(source.relative_to(ROOT)), guard_source_sha256=sha_file(source),
        criterion='Each Newton solve uses its recorded adaptive tolerance and the unchanged max(1e-8, 10*tol) true-residual guard; zero-RHS fast paths are checked separately.',
        nonlinear_convergence_criterion_unchanged='relative residual < 1e-12',
        adjoint_convergence_criterion_unchanged='actual relative residual < 1e-9')
    return record


def validate_record(record, expected_digest, outer_id, budget):
    adjoints, gradients = record.get('adjoints', []), record.get('gradients', [])
    adjoint_routing = bool(adjoints) and all(
        [row['index'] for row in item.get('fallback_columns', [])] == [1]
        and item['fallback_columns'][0]['variable'] == outer_id
        and item.get('requested_columns') == [0, 1]
        and item.get('linear_solves') == 2
        and set(item.get('gradients_per_variable', {})) == {'J', 'mean_T'}
        and all(len(values) == 2 and finite(values[0]) and values[1] is None
                for values in item['gradients_per_variable'].values())
        for item in adjoints)
    hybrid_routing = bool(gradients) and all(
        item.get('method') == 'adjoint' and item.get('full_FEM_difference_columns') == [1]
        and len(item.get('scaled_jacobian', [])) == 3
        and all(len(row) == 2 and all(finite(value) for value in row)
                for row in item['scaled_jacobian']) for item in gradients)
    adjoints_converged = bool(adjoints) and all(
        residual_ok(item.get('base_nonlinear_residual'), 1e-12)
        and residual_ok(item.get('ROI_vector_max_difference_T'), 1e-12)
        and set(item.get('linear', {})) == {'J', 'mean_T'}
        and all(residual_ok(row.get('actual_relative_residual'), 1e-9)
                for row in item['linear'].values()) for item in adjoints)
    settings = record.get('execution_settings', {})
    checks = dict(
        completed_with_saved_result=record['job']['status'] == 'completed' and 'selected_metrics' in record,
        exact_fixture_input=record.get('exact_input_digest') == expected_digest,
        standard_one_iteration_settings=(settings.get('mode') == 'optimize'
            and settings.get('gradient_method') == 'adjoint' and settings.get('backend') == 'gpu'
            and settings.get('max_iterations') == 1 and settings.get('threads') == 1
            and settings.get('BLAS_threads') == 1),
        all_saved_fields_converged=record.get('all_saved_fields_converged') is True,
        all_saved_linear_solves_converged=record.get('Newton_linear_validation', {}).get('passed') is True,
        exported_field_converged=residual_ok(record.get('saved_state_nonlinear_relative_residual'), 1e-12),
        two_rhs_adjoints_converged=adjoints_converged,
        only_outer_column_requires_fd=adjoint_routing,
        completed_gradient_uses_inner_adjoint_and_outer_fd=hybrid_routing,
        fallback_budget_unchanged=budget == 2,
    )
    return dict(passed=all(checks.values()), checks=checks,
                adjoint_gradient_records=len(adjoints), completed_gradient_records=len(gradients),
                expected_adjoint_columns=[0], expected_FD_columns=[1], max_FD_columns_per_gradient=budget,
                moving_curved_geometry_adjoint_accuracy_certified=False,
                scope='A one-iteration integration smoke; not a complete optimization benchmark or proof of curved-shape adjoint accuracy.')


def reserve_report(path):
    report = path.resolve()
    if report.parent != (ROOT/'gui/validation').resolve() or report.suffix != '.json':
        raise ValueError('Choose a new JSON report directly in gui/validation.')
    report.parent.mkdir(exist_ok=True)
    with report.open('x', encoding='utf-8') as stream:
        stream.write('{}\n')
    return report


def execute(args, project, exported, variables):
    if os.name != 'nt':
        raise RuntimeError('Use Windows Python for the actual GUI host pipeline.')
    report = reserve_report(args.report)
    from magnet_gui.server import App
    from magnet_gui.jobs import write, read as read_state
    from magnet_gui.schema import project_digest
    before = reference_hashes()
    evidence = dict(scope='Small outer-circular-yoke hybrid integration smoke',
                    created_at_UTC=datetime.now(timezone.utc).isoformat(),
                    fixture='outer_circular_project', synthetic_validation=True,
                    exact_input_digest=project_digest(project), initial_rad=exported['initial_rad'],
                    bounds_rad=exported['bounds_rad'], numerics=exported['numerics'],
                    expected_adjoint_columns=[0], expected_FD_columns=[1],
                    moving_curved_geometry_adjoint_accuracy_certified=False,
                    max_FD_columns_per_gradient=fallback_budget(ROOT/'gui/magnet_gui/solver_worker.py'),
                    driver_sha256=sha_file(__file__), complete=False)
    app, running = None, None
    try:
        write(report, evidence)
        app = App(ROOT)
        availability = app.jobs.availability()
        if not availability['optimize']['available']:
            raise RuntimeError(availability['optimize']['reason'])
        evidence['device'] = availability.get('device')
        started = time.perf_counter()
        job = app.jobs.start(copy.deepcopy(project), 'optimize',
                             dict(max_iterations=1, gradient_method='adjoint', threads=1))
        running = job['id']
        evidence['job_id'] = running
        write(report, evidence)
        print(json.dumps(dict(started=running, method='adjoint', max_iterations=1, threads=1)), flush=True)
        last = None
        while True:
            state = app.jobs.get(running)
            progress = state.get('progress', {})
            marker = (state['status'], state.get('stage'), progress.get('iteration'), progress.get('evaluations'))
            if marker != last:
                print(json.dumps(dict(id=running, status=state['status'], stage=state.get('stage'), progress=progress)), flush=True)
                last = marker
            host = read_state(ROOT/'runs'/running/'host_execution.json', {})
            if state['status'] in ('completed', 'failed', 'cancelled') and host.get('finished_at'):
                break
            time.sleep(.2)
        record = annotate_newton_linear_checks(collect_job(state, time.perf_counter()-started))
        worker = ROOT/'runs'/running/'gui/magnet_gui/solver_worker.py'
        budget = fallback_budget(worker)
        running = None
        evidence['job'] = record
        evidence['validation'] = validate_record(record, evidence['exact_input_digest'], variables[1]['id'], budget)
        evidence['complete'] = evidence['validation']['passed']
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
    print(json.dumps(dict(report=str(report), complete=evidence['complete'], validation=evidence.get('validation')), ensure_ascii=True), flush=True)
    return 0 if evidence['complete'] and evidence['reference_unchanged'] else 1


def recheck(args):
    source = args.recheck.resolve()
    if source.parent != (ROOT/'gui/validation').resolve() or source.suffix != '.json':
        raise ValueError('Recheck a JSON report directly in gui/validation.')
    original_hash = sha_file(source)
    original = read(source)
    previous = original['job']
    job = previous['job']
    if job.get('status') != 'completed' or original.get('fixture') != 'outer_circular_project':
        raise ValueError('Recheck requires a completed outer-circular smoke job.')
    run = ROOT/'runs'/job['id']
    if not read(run/'host_execution.json').get('finished_at'):
        raise ValueError('The original host process has not completed.')
    record = annotate_newton_linear_checks(collect_job(job, previous['host_wall_s']))
    from magnet_gui.solver_adapter import active_variables
    variables = active_variables(read(run/'project_input.json'))
    if len(variables) != 2 or variables[1]['motion'] != 'outer_support_and_yoke':
        raise ValueError('Original job does not have the expected outer column 1.')
    evidence = copy.deepcopy(original)
    evidence['job'] = record
    evidence['validation'] = validate_record(record, original['exact_input_digest'], variables[1]['id'],
                                            fallback_budget(run/'gui/magnet_gui/solver_worker.py'))
    evidence['complete'] = evidence['validation']['passed']
    evidence['recheck'] = dict(
        source_report=str(source.relative_to(ROOT)), source_report_sha256=original_hash,
        original_validation=original['validation'], original_complete=original['complete'],
        reason='The original smoke checker incorrectly required every Newton linear residual <1e-9. The physical solver deliberately uses adaptive tolerances; this recheck applies its original recorded guard per solve. No solver criterion, saved field, or original report is changed.',
        driver_sha256=sha_file(__file__), checked_at_UTC=datetime.now(timezone.utc).isoformat(),
        new_FEM_solves=0, same_job=True, source_report_unchanged=sha_file(source) == original_hash)
    report = reserve_report(args.report)
    report.write_text(json.dumps(evidence, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(report=str(report), job_id=job['id'], complete=evidence['complete'],
                          validation=evidence['validation'],
                          saved_linear_solves=record['Newton_linear_validation']['saved_linear_solves'],
                          new_FEM_solves=0), ensure_ascii=True), flush=True)
    return 0 if evidence['complete'] and evidence['reference_unchanged'] and evidence['recheck']['source_report_unchanged'] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--execute', action='store_true')
    modes.add_argument('--recheck', type=Path, help='Recheck saved histories from this existing smoke report; no new solves.')
    parser.add_argument('--report', type=Path, help='New JSON path directly in gui/validation; required with --execute or --recheck.')
    args = parser.parse_args()
    if (args.execute or args.recheck) and args.report is None:
        parser.error('--execute and --recheck require a new --report path')
    if args.recheck:
        return recheck(args)
    from adjoint_test_projects import outer_circular_project
    from magnet_gui.schema import project_digest
    from magnet_gui.solver_adapter import active_variables, export_case
    project = outer_circular_project()
    exported, variables = export_case(project), active_variables(project)
    if len(variables) != 2 or variables[0]['motion'] == 'outer_support_and_yoke' or variables[1]['motion'] != 'outer_support_and_yoke':
        raise ValueError('Fixture must have inner column 0 and outer-yoke column 1.')
    if not args.execute:
        print(json.dumps(dict(mode='dry-run', fixture='outer_circular_project', active_variables=variables,
                              exact_input_digest=project_digest(project), numerics=exported['numerics'],
                              threads=1, BLAS_threads=1, max_iterations=1, new_FEM_solves=0,
                              expected_adjoint_columns=[0], expected_FD_columns=[1],
                              max_FD_columns_per_gradient=fallback_budget(ROOT/'gui/magnet_gui/solver_worker.py'),
                              moving_curved_geometry_adjoint_accuracy_certified=False), ensure_ascii=True, indent=2))
        return 0
    return execute(args, project, exported, variables)


if __name__ == '__main__':
    raise SystemExit(main())
