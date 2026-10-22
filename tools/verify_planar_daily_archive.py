"""Read-only verification of the October 22 planar archive. No FEM imports/runs."""
import argparse
import ast
import csv
import hashlib
import io
import json
from pathlib import Path


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def within(root, relative):
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError('Path escapes the expected root')
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--overlay', type=Path, help='Read prepared new files here, remaining files in --repo')
    parser.add_argument('--originals', action='store_true', help='Hash all indexed source files without modifying them')
    parser.add_argument('--source-root', type=Path, help='Restored TASK3 backup root; default from manifest')
    args = parser.parse_args()

    def resolve(relative):
        if args.overlay:
            candidate = within(args.overlay, relative)
            if candidate.is_file():
                return candidate
        return within(args.repo, relative)

    manifest_path = 'projects/planar_pair_yoke/catalog/daily_20261022_import_manifest.json'
    manifest = json.loads(resolve(manifest_path).read_text(encoding='utf-8-sig'))
    count = dict(copied_files=0, python_syntax=0, json_files=0, jsonl_lines=0, csv_files=0, original_files=0)
    failures = []
    for spec in manifest['files']:
        rel = spec['destination']
        try:
            p = resolve(rel)
            if p.stat().st_size != spec['bytes'] or sha(p) != spec['sha256']:
                raise ValueError('Copy hash or size differs')
            count['copied_files'] += 1
            if p.suffix == '.py':
                ast.parse(p.read_text(encoding='utf-8-sig'), filename=rel)
                count['python_syntax'] += 1
            elif p.suffix == '.json':
                json.loads(p.read_text(encoding='utf-8-sig'))
                count['json_files'] += 1
            elif p.suffix == '.jsonl':
                for line in p.read_text(encoding='utf-8-sig').splitlines():
                    if line.strip():
                        json.loads(line)
                        count['jsonl_lines'] += 1
            elif p.suffix == '.csv':
                list(csv.reader(io.StringIO(p.read_text(encoding='utf-8-sig')), strict=True))
                count['csv_files'] += 1
        except (OSError, ValueError, SyntaxError, csv.Error) as exc:
            failures.append({'path': rel, 'error': str(exc)})
    if args.originals:
        root = args.source_root or Path(manifest['source_root_default'])
        for spec in manifest['source_inventory']:
            try:
                p = within(root, spec['source'])
                if p.stat().st_size != spec['bytes'] or sha(p) != spec['sha256']:
                    raise ValueError('Original hash or size differs')
                count['original_files'] += 1
            except (OSError, ValueError) as exc:
                failures.append({'source': spec['source'], 'error': str(exc)})
    print(json.dumps({'passed': not failures, **count, 'failures': failures, 'numerical_solves': 0}, ensure_ascii=False, indent=2))
    raise SystemExit(1 if failures else 0)


if __name__ == '__main__':
    main()
