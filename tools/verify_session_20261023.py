"""Verify curated session bytes and optional raw backups without importing solvers."""
import argparse
import ast
import collections
import csv
import hashlib
import io
import json
from pathlib import Path
import re

CATALOG = 'catalog/session_20261023/manifest.json'


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def contained(root, relative):
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError('Manifest path escapes its root')
    return path


def verify(repo, overlay=None, originals=False, root_overrides=None):
    def resolve(relative):
        if overlay and contained(overlay, relative).is_file():
            return contained(overlay, relative)
        return contained(repo, relative)

    manifest = json.loads(resolve(CATALOG).read_text(encoding='utf-8'))
    studies = {s['id']: s for s in manifest['studies']}
    roots = {k: Path(v) for k, v in manifest['source_roots'].items()}
    roots.update(root_overrides or {})
    counts = collections.Counter()
    errors = []
    checked = set()
    text_suffixes = {'.py', '.md', '.json', '.jsonl', '.csv', '.txt', '.log', '.ps1', '.js', '.html', '.toml', '.yaml', '.yml'}
    secret_patterns = {
        'private_key': re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
        'github_token': re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b'),
        'aws_access_key': re.compile(r'\bAKIA[A-Z0-9]{16}\b'),
        'credential_url': re.compile(r'https?://[^\s/:]+:[^\s/@]+@'),
        'signed_query': re.compile(r'[?&](?:X-Amz-Signature|X-Goog-Signature)=[a-fA-F0-9]{32,}'),
    }

    def inspect(path, label):
        if path in checked:
            return
        checked.add(path)
        suffix = path.suffix.lower()
        if suffix not in text_suffixes:
            return
        try:
            text = path.read_text(encoding='utf-8-sig')
            for name, pattern in secret_patterns.items():
                if pattern.search(text):
                    errors.append({'path': label, 'error': 'potential secret: ' + name})
            if suffix == '.py':
                ast.parse(text, filename=label)
                counts['python_syntax'] += 1
            elif suffix == '.json':
                json.loads(text)
                counts['json'] += 1
            elif suffix == '.jsonl':
                for line in text.splitlines():
                    if line.strip():
                        json.loads(line)
                counts['jsonl'] += 1
            elif suffix == '.csv':
                list(csv.reader(io.StringIO(text), strict=True))
                counts['csv'] += 1
        except (ValueError, SyntaxError, UnicodeError, csv.Error) as exc:
            errors.append({'path': label, 'error': type(exc).__name__, 'detail': str(exc)[:250]})

    for entry in manifest['source_inventory']:
        if entry['tracked']:
            target = resolve(entry['destination'])
            if not target.is_file() or target.stat().st_size != entry['bytes'] or sha(target) != entry['sha256']:
                errors.append({'path': entry['destination'], 'error': 'missing or hash/size mismatch'})
            else:
                counts['copied_files'] += 1
                counts['copied_bytes'] += entry['bytes']
                inspect(target, entry['destination'])
        if originals and entry['sha256']:
            study = studies[entry['study']]
            original = contained(roots[study['source_group']] / study['source_folder'], entry['source_relative'])
            if not original.is_file() or original.stat().st_size != entry['bytes'] or sha(original) != entry['sha256']:
                errors.append({'study': entry['study'], 'path': entry['source_relative'], 'error': 'original missing or changed'})
            else:
                counts['originals_hashed'] += 1
                counts['original_bytes_hashed'] += entry['bytes']

    generated = [
        CATALOG, 'catalog/session_20261023/README.md',
        'docs/SESSION_20261023.md', 'docs/REPRODUCE_20261023.md',
        'environment/session_20261023.json',
        'environment/radia-5.3.3-windows-py312-lock.txt',
        'tools/prepare_session_20261023.py', 'tools/verify_session_20261023.py',
        'tools/test_session_workspace.py',
        'projects/magnet_3d/README.md', 'projects/radia_validation/README.md',
    ] + [s['snapshot'] + '/IMPORT_NOTE.md' for s in studies.values()]
    for relative in generated:
        p = resolve(relative)
        if not p.is_file():
            errors.append({'path': relative, 'error': 'missing session index/tool'})
        else:
            inspect(p, relative)
    # Validate navigation authored for this archive. Historical report links remain
    # source evidence; omitted raw files are explicitly listed in the manifest.
    for relative in generated:
        if not relative.endswith('.md') or not resolve(relative).is_file():
            continue
        text = resolve(relative).read_text(encoding='utf-8')
        for link in re.findall(r'\]\(([^\n)]+)\)', text):
            link = link.split('#', 1)[0]
            if not link or '://' in link or link.startswith('#'):
                continue
            absolute = (repo / Path(relative).parent / link).resolve()
            if not absolute.is_relative_to(repo.resolve()):
                errors.append({'path': relative, 'error': 'navigation escapes repository', 'target': link})
                continue
            target = str(absolute.relative_to(repo.resolve()))
            if not resolve(target).exists():
                errors.append({'path': relative, 'error': 'missing navigation target', 'target': link})
            else:
                counts['new_navigation_links'] += 1
    return {'passed': not errors, 'counts': dict(counts), 'originals_checked': originals,
            'numerical_runs': 0, 'errors': errors,
            'scope': 'Archive hashes/syntax/data parsing/navigation only; prior numerical checks are preserved, not repeated.'}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    ap.add_argument('--overlay', type=Path)
    ap.add_argument('--originals', action='store_true')
    ap.add_argument('--task3-root', type=Path)
    ap.add_argument('--radia-task-root', type=Path)
    args = ap.parse_args()
    overrides = {k: v for k, v in [('task3', args.task3_root), ('radia_task', args.radia_task_root)] if v}
    report = verify(args.repo, args.overlay, args.originals, overrides)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report['passed'] else 1)


if __name__ == '__main__':
    main()
