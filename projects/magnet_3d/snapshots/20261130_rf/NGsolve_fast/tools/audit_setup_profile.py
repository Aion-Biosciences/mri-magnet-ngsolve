"""Read-only evidence checks for the fixed-state setup measurements."""
import argparse
import hashlib
import json
from pathlib import Path

import manage


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--name', required=True)
    args = parser.parse_args()
    run = manage.checked_run(args.name)
    project = run.parent.parent
    refs = read(run / 'validation/reference_before.json')
    changed = [r['path'] for r in refs
               if digest(project / r['path']) != r['sha256']]
    assert not changed, changed
    manifests = {}
    for name in ('measurement_code_manifest.json', 'coarse_code_manifest.json'):
        manifest = read(run / 'validation' / name)
        changed = [p for p, sha in manifest['files'].items()
                   if digest(run / Path(p.replace('\\', '/'))) != sha]
        assert not changed, changed
        manifests[name] = dict(checked=len(manifest['files']), unchanged=True)
    inputs = {}
    residuals = []
    matrix_errors = []
    pre_errors = []
    samples = 0
    cases = ('initial', 'difficult', 'final')
    results = [f'{c}_t{t}' for c in cases for t in (1, 8)]
    results += [f'{c}_coarse_t8' for c in cases]
    for label in results:
        data = read(run / 'results' / label / 'result.json')
        assert data['complete'] and data['BLAS_threads'] == 1
        residuals.append(data['base_nonlinear_residual'])
        for path, sha in data['source_SHA256'].items():
            assert inputs.setdefault(path, sha) == sha
        for row in data['records']:
            samples += 1
            errors = row.get('relative_errors_vs_stock', row.get('relative_errors_vs_hook_disabled'))
            matrix_errors.append(errors['matrix'])
            pre_errors.append(errors['preconditioner'])
            if row.get('bddc'):
                assert all(t['clock_regressions'] == 0 for t in row['bddc']['threads'])
            if row.get('hook_enabled'):
                assert row['cholesky']['marker_errors'] == 0
                assert row['cholesky']['marker_files_written'] > 0
    changed = [p for p, sha in inputs.items() if digest(project / p) != sha]
    assert not changed, changed
    assert max(residuals) < 1e-12
    assert max(matrix_errors) < 1e-12 and max(pre_errors) < 1e-10
    result = dict(complete=True, utc=manage.now(), reference_files_checked=len(refs),
                  reference_unchanged=True, code_manifests=manifests,
                  input_files_checked=len(inputs), inputs_unchanged=True,
                  measurement_groups=len(results), assembly_samples=samples,
                  maximum_saved_field_relative_residual=max(residuals),
                  maximum_matrix_action_relative_error=max(matrix_errors),
                  maximum_preconditioner_action_relative_error=max(pre_errors),
                  bddc_clock_regressions=0, cholesky_marker_errors=0,
                  numerical_validation_scope='Saved converged fields and fixed-vector matrix/preconditioner actions; no new optimization or physical solve',
                  excluded_timing_records=['difficult_t1/instrumented_1'],
                  exclusion_scope='Timing only; all numerical checks retain this sample')
    manage.write(run / 'validation/integrity.json', result)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
