"""Copy a frozen study into a NEW workspace; optional hash-checked local data restore.

Standard library only. Does not import a solver, install software, or run a job.
Snapshot bytes and original results are never modified.
"""
import argparse
import ast
import hashlib
import io
import json
from pathlib import Path
import shutil
import tokenize

CATALOG = 'catalog/session_20261023/manifest.json'


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def within(root, relative):
    target = (root / relative).resolve()
    if not target.is_relative_to(root.resolve()):
        raise ValueError('Path escapes the selected root')
    return target


def rewrite_value(value, mappings):
    if isinstance(value, str):
        for old, new in mappings:
            value = value.replace(old, new)
        return value
    if isinstance(value, list):
        return [rewrite_value(x, mappings) for x in value]
    if isinstance(value, dict):
        return {k: rewrite_value(v, mappings) for k, v in value.items()}
    return value


def rewrite_python(text, mappings):
    tokens = []
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type == tokenize.STRING:
            try:
                value = ast.literal_eval(token.string)
            except (SyntaxError, ValueError):
                value = None  # f-strings are left intact; report text is not executable configuration.
            if isinstance(value, str):
                changed = rewrite_value(value, mappings)
                if changed != value:
                    token = token._replace(string=repr(changed))
        tokens.append(token)
    result = tokenize.untokenize(tokens)
    ast.parse(result)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    ap.add_argument('--overlay', type=Path, help='Testing only: prefer prepared archive files here')
    ap.add_argument('--study', required=True)
    ap.add_argument('--output', type=Path, required=True, help='NEW study folder, not a snapshot')
    ap.add_argument('--task3-root', type=Path)
    ap.add_argument('--radia-task-root', type=Path)
    ap.add_argument('--data', choices=['none', 'inputs', 'all'], default='none')
    ap.add_argument('--ngsolve-python', type=Path)
    ap.add_argument('--radia-python', type=Path)
    ap.add_argument('--cuda-bin', type=Path)
    ap.add_argument('--chrome-exe', type=Path)
    args = ap.parse_args()

    def resolve(relative):
        if args.overlay and within(args.overlay, relative).is_file():
            return within(args.overlay, relative)
        return within(args.repo, relative)

    manifest = json.loads(resolve(CATALOG).read_text(encoding='utf-8'))
    studies = {s['id']: s for s in manifest['studies']}
    if args.study not in studies:
        raise SystemExit('Unknown study; use one of ' + ', '.join(studies))
    study = studies[args.study]
    output = args.output.resolve()
    if output.exists():
        raise SystemExit('Output already exists; refusing overwrite')
    if any(x.lower() in {'snapshots', 'reports', 'experiments', '.git'} for x in output.parts):
        raise SystemExit('Output must be a new working folder outside frozen archives')
    if output == args.repo.resolve() or any(output.is_relative_to(Path(s['source_root_default']).resolve()) for s in studies.values()):
        raise SystemExit('Output must not be inside an original study')

    roots = {'task3': args.task3_root or Path(manifest['source_roots']['task3']),
             'radia_task': args.radia_task_root or Path(manifest['source_roots']['radia_task'])}
    original = roots[study['source_group']] / study['source_folder']
    mappings = []
    def add_mapping(old, new):
        old, new = str(old), str(new)
        mappings.extend([(old, new), (old.replace('\\', '/'), new.replace('\\', '/'))])
    add_mapping(study['source_root_default'], output)
    for group, old in manifest['source_roots'].items():
        add_mapping(old, roots[group])
    add_mapping(manifest['original_repository'], args.repo.resolve())
    if args.ngsolve_python:
        add_mapping(manifest['python_defaults']['ngsolve'], args.ngsolve_python.resolve())
    if args.radia_python:
        add_mapping(manifest['python_defaults']['radia'], args.radia_python.resolve())
    if args.cuda_bin:
        add_mapping(r'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.2\bin\x64', args.cuda_bin)
    if args.chrome_exe:
        add_mapping('C:/Program Files/Google/Chrome/Application/chrome.exe', args.chrome_exe)
    mappings.sort(key=lambda x: len(x[0]), reverse=True)

    plans = []
    missing = []
    for entry in manifest['source_inventory']:
        if entry['study'] != args.study:
            continue
        relative = entry['source_relative']
        within(output, relative)  # Validate even excluded entries before making a workspace.
        if entry['tracked']:
            source = resolve(entry['destination'])
        elif entry.get('restorable_data') and args.data != 'none' and (args.data == 'all' or relative.split('/')[0] in {'inputs', 'inputs_2d', 'input', 'case_copy', 'reference'}):
            source = within(original, relative)
        else:
            continue
        if not source.is_file():
            missing.append(str(source))
        elif sha(source) != entry['sha256']:
            raise SystemExit('Hash mismatch: ' + str(source))
        else:
            plans.append((source, relative, entry['sha256']))
    if missing:
        raise SystemExit('Missing backup files (nothing copied):\n' + '\n'.join(missing))

    note = resolve(study['snapshot'] + '/IMPORT_NOTE.md')
    if note.is_file():
        plans.append((note, 'IMPORT_NOTE.md', sha(note)))

    output.mkdir(parents=True)
    changes = []
    for source, relative, digest in plans:
        target = within(output, relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        if sha(target) != digest:
            raise RuntimeError('Copied bytes differ: ' + relative)
        # Remap only executable/configuration copies; archived numerical evidence stays unchanged.
        if target.suffix == '.py':
            old = target.read_text(encoding='utf-8-sig')
            new = rewrite_python(old, mappings)
            if args.study == 'cpu2d' and relative == 'scripts/benchmark_cpu.py':
                line = "SOURCE=ROOT.parent/'A60_stage2_angle_x_height12_ROI10x2_opt30_20261022'"
                if line not in new:
                    raise RuntimeError('Expected CPU2D dependency declaration not found')
                new = new.replace(line, 'SOURCE=Path(' + repr(str(roots['task3'] / 'A60_stage2_angle_x_height12_ROI10x2_opt30_20261022')) + ')')
            if new != old:
                ast.parse(new)
                target.write_text(new, encoding='utf-8')
                changes.append({'path': relative, 'original_sha256': digest, 'working_sha256': sha(target)})
        elif target.suffix == '.json' and any(x in {'config', 'inputs', 'input', 'reference'} for x in Path(relative).parts):
            old = json.loads(target.read_text(encoding='utf-8-sig'))
            new = rewrite_value(old, mappings)
            if new != old:
                target.write_text(json.dumps(new, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
                changes.append({'path': relative, 'original_sha256': digest, 'working_sha256': sha(target)})
    for directory in ['results', 'runs', 'logs', 'figures']:
        (output / directory).mkdir(exist_ok=True)
    report = {'study': args.study, 'copied': len(plans), 'data_mode': args.data, 'path_rewrites': changes,
              'numerical_runs': 0, 'originals_modified': False,
              'review': 'Existing result tags are evidence; use NEW tags. Read IMPORT_NOTE.md and the session reproduction guide. Historical authorization flags do not authorize another solve.',
              'unresolved_platform_dependencies': 'Python environments, native CUDA/Chrome/font paths and optional reporting packages require the documented compatible local environment. No installation is performed.'}
    (output / 'WORKSPACE_PREPARATION.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'output': str(output), 'copied': len(plans), 'rewritten_files': len(changes), 'numerical_runs': 0}))


if __name__ == '__main__':
    main()
