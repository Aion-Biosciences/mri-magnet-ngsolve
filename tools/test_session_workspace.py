"""Small archive-restore checks. No FEM, GPU, package imports or network calls."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def run_checks(repo, overlay, work):
    script = overlay / 'tools/prepare_session_20261023.py'
    manifest = json.loads((overlay / 'catalog/session_20261023/manifest.json').read_text(encoding='utf-8'))
    results = []
    numeric_checks = 0
    for study in manifest['studies']:
        output = work / study['id']
        command = [sys.executable, '-B', str(script), '--repo', str(repo), '--overlay', str(overlay),
                   '--study', study['id'], '--output', str(output), '--task3-root', str(work / 'backup_task3'),
                   '--radia-task-root', str(work / 'backup_radia'), '--data', 'none']
        p = subprocess.run(command, capture_output=True, text=True, encoding='utf-8')
        if p.returncode:
            raise AssertionError(study['id'] + ': ' + p.stdout + p.stderr)
        report = json.loads((output / 'WORKSPACE_PREPARATION.json').read_text(encoding='utf-8'))
        assert report['numerical_runs'] == 0 and (output / 'IMPORT_NOTE.md').is_file()
        # Relocation may change path strings, but no numeric physics constants.
        for entry in manifest['source_inventory']:
            if not entry['tracked'] or entry['study'] != study['id'] or not entry['source_relative'].endswith('.py'):
                continue
            old = ast.parse((overlay / entry['destination']).read_text(encoding='utf-8-sig'))
            new = ast.parse((output / entry['source_relative']).read_text(encoding='utf-8-sig'))
            constants = lambda tree: [x.value for x in ast.walk(tree) if isinstance(x, ast.Constant) and isinstance(x.value, (int, float, complex))]
            assert constants(old) == constants(new), entry['source_relative']
            numeric_checks += 1
        results.append({'study': study['id'], 'copied': report['copied'], 'rewritten': len(report['path_rewrites'])})
        repeated = subprocess.run(command, capture_output=True)
        assert repeated.returncode != 0, 'Existing output must be refused'

    # A tiny synthetic raw file tests actual restoration, then wrong-hash fail-before-copy.
    fixture = work / 'fixture'
    fixture.mkdir()
    backup = fixture / 'backup'
    source = backup / 'sample/inputs/mesh.vol'
    source.parent.mkdir(parents=True)
    source.write_bytes(b'archive restore fixture, not a numerical mesh\n')
    expected = hashlib.sha256(source.read_bytes()).hexdigest()
    mini = {'source_roots': {'task3': str(backup), 'radia_task': str(backup)},
            'original_repository': str(fixture), 'python_defaults': {},
            'studies': [{'id': 'sample', 'source_group': 'task3', 'source_folder': 'sample',
                         'source_root_default': str(backup / 'sample'), 'snapshot': 'snapshot'}],
            'source_inventory': [{'study': 'sample', 'tracked': False, 'source_relative': 'inputs/mesh.vol',
                                  'restorable_data': True, 'sha256': expected}]}
    path = fixture / 'catalog/session_20261023/manifest.json'
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(mini), encoding='utf-8')
    def call(output):
        return subprocess.run([sys.executable, '-B', str(script), '--repo', str(fixture), '--study', 'sample',
                               '--output', str(output), '--data', 'inputs'], capture_output=True)
    restored = work / 'raw_restored'
    assert call(restored).returncode == 0
    assert (restored / 'inputs/mesh.vol').read_bytes() == source.read_bytes()
    source.write_bytes(b'wrong contents')
    rejected = work / 'raw_wrong_hash'
    assert call(rejected).returncode != 0 and not rejected.exists()
    frozen = work / 'Snapshots/new'
    assert call(frozen).returncode != 0 and not frozen.exists()
    traversal = work / 'traversal'
    mini['source_inventory'][0]['source_relative'] = '../../outside.vol'
    path.write_text(json.dumps(mini), encoding='utf-8')
    assert call(traversal).returncode != 0 and not traversal.exists()
    return {'passed': True, 'studies_prepared': results, 'python_numeric_constants_unchanged': numeric_checks,
            'checks': ['eight-study code relocation', 'numeric constants unchanged', 'existing output refusal',
                       'frozen-path refusal', 'raw SHA256 restoration', 'wrong hash refuses before copy',
                       'path traversal refusal'], 'numerical_runs': 0}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    ap.add_argument('--overlay', type=Path)
    ap.add_argument('--work-parent', type=Path)
    args = ap.parse_args()
    work = Path(tempfile.mkdtemp(prefix='session_archive_checks_', dir=args.work_parent))
    report = run_checks(args.repo, args.overlay or args.repo, work)
    report['test_workspace'] = str(work)
    (work / 'test_result.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
