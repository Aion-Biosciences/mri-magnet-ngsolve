"""Read-only hash/syntax validation; does not import NGSolve or execute case code."""
import argparse
import ast
import hashlib
import json
from pathlib import Path


def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--originals', action='store_true', help='Also require original local source paths and compare their bytes')
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    manifest = json.loads((repo / 'projects/planar_pair_yoke/catalog/import_manifest.json').read_text(encoding='utf-8'))
    counts = {'copied_files': 0, 'python_syntax': 0, 'json_parsed': 0, 'originals_checked': 0}
    failures = []
    for spec in manifest['files']:
        rel = spec['destination']
        path = (repo / rel).resolve()
        try:
            if not path.is_relative_to(repo.resolve()):
                raise ValueError('Path outside repository')
            if path.stat().st_size != spec['bytes'] or sha(path) != spec['sha256']:
                raise ValueError('Copy hash/size differs')
            counts['copied_files'] += 1
            if path.suffix == '.py':
                ast.parse(path.read_text(encoding='utf-8-sig'), filename=rel)
                counts['python_syntax'] += 1
            elif path.suffix == '.json':
                json.loads(path.read_text(encoding='utf-8-sig'))
                counts['json_parsed'] += 1
            if args.originals:
                if sha(Path(spec['source'])) != spec['sha256']:
                    raise ValueError('Original source hash differs')
                counts['originals_checked'] += 1
        except (OSError, ValueError, SyntaxError) as error:
            failures.append({'path': rel, 'error': str(error)})
    print(json.dumps({'passed': not failures, **counts, 'failures': failures, 'numerical_solves': 0}, ensure_ascii=False, indent=2))
    raise SystemExit(1 if failures else 0)


if __name__ == '__main__':
    main()
