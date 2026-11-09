"""Archive Magnet Studio sources and the exact lightweight evidence it reads.

Creates a new frozen snapshot. Does not launch FEM, modify originals, or run Git.
"""
from pathlib import Path
import ast, datetime, hashlib, importlib.util, json, os, re, shutil, sys

SESSION = 'session_20261109_magnet_gui'
ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path('C:/dev/NGsolve_fast')
CAT = ROOT/'catalog'/SESSION
SNAP = ROOT/'projects/magnet_3d/snapshots'/SESSION

def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f, 'sha256').hexdigest()

def dump(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf8')

def scan(p):
    if p.suffix.lower() in ('.png', '.jpg'): return
    text = p.read_text(encoding='utf-8-sig')
    patterns = {
        'private_key': r'-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----',
        'credential': r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{40,}|\bsk-(?:proj-)?[A-Za-z0-9_-]{30,}|\bxox[baprs]-[A-Za-z0-9-]{20,}',
        'url_credentials': r'https?://[^\s/@:]+:[^\s/@]+@',
        'signed_url': r'(?i)[?&](?:X-Amz-Signature|X-Goog-Signature|sig)=[a-zA-Z0-9%+/]{8,}',
        'file_receipt': r'libfile_[a-zA-Z0-9]{8,}|file-service://[a-zA-Z0-9]',
        'literal_secret': r'''(?i)(?:api[_-]?key|access[_-]?token|auth[_-]?token|password|client[_-]?secret|aws_secret_access_key)\s*[:=]\s*["'][^"'\s]{12,}["']''',
    }
    hits = [k for k,v in patterns.items() if re.search(v, text)]
    assert not hits, (str(p), hits)
    if p.suffix == '.py': ast.parse(text, filename=str(p))
    if p.suffix == '.json': json.loads(text)

def main():
    assert not SNAP.exists(), 'Refuse to replace a frozen snapshot'
    sys.path.insert(0, str(SOURCE/'gui'))
    from magnet_gui.repository import Repository
    from magnet_gui.schema import validate_project
    repo = Repository(SOURCE)
    cases = repo.list_cases()
    assert len(cases) == 18, len(cases)
    reads = set()
    enabled = False
    def trace(event, args):
        if not enabled or event != 'open' or not isinstance(args[0], (str,bytes,os.PathLike)): return
        p = Path(os.fsdecode(args[0])).resolve()
        if p.is_relative_to(SOURCE.resolve()): reads.add(p)
    sys.addaudithook(trace)
    enabled = True
    case_summaries = []
    for case in cases:
        cid = case['id']
        project = repo.load_case(cid)
        result = repo.results(cid)
        assert not validate_project(project), cid
        run = repo._run(cid)
        for p in [run/'config/case3d.json', run/'config/experiment.json', *repo._asset_map(cid).values()]:
            if p.is_file(): reads.add(p.resolve())
        case_summaries.append(dict(id=cid, source=project['source'], magnets=case['magnet_count'],
            ROI=project['roi'], objective=project['objective'], status=result['status'],
            maps=len(result['maps']), axis_samples=(result.get('axis') or {}).get('count',0)))
    enabled = False
    # Regression tests also compare this saved reference directly.
    reads.add((SOURCE/'reference/final/final_metrics.json').resolve())
    direct = {SOURCE/'Start_Magnet_GUI.cmd', SOURCE/'AGENTS.md', SOURCE/'environment_record.json', SOURCE/'requirements-local.txt'}
    direct = {p for p in direct if p.is_file()}
    direct.update(p for p in (SOURCE/'specs').rglob('*') if p.is_file())
    ignored = {'node_modules','__pycache__','.pytest_cache','logs','browser-profile'}
    excluded = []
    for base, dirs, files in os.walk(SOURCE/'gui'):
        for d in list(dirs):
            if d in ignored:
                folder = Path(base)/d
                entries = [p for p in folder.rglob('*') if p.is_file()]
                excluded.append(dict(path=folder.relative_to(SOURCE).as_posix(), reason='Dependency/cache/live log; not source payload', files=len(entries), bytes=sum(p.stat().st_size for p in entries)))
                dirs.remove(d)
        direct.update(Path(base)/n for n in files)
    selected = sorted(reads | {p.resolve() for p in direct})
    plan = []
    for p in selected:
        assert p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(SOURCE.resolve()), str(p)
        assert p.suffix.lower() not in {'.vol','.sol','.npz','.npy','.brep','.zip','.dll','.so','.pyc','.key','.pem'}
        assert p.stat().st_size <= (5 if p.suffix.lower() in ('.png','.jpg') else 2)*1024**2, str(p)
        scan(p)
        st = p.stat()
        plan.append(dict(source=str(p), path=p.relative_to(SOURCE).as_posix(), bytes=st.st_size, SHA256=sha(p), mtime_ns=st.st_mtime_ns,
            role='GUI/source/specification/evidence' if p in {v.resolve() for v in direct} else 'Read-only GUI case data'))
    for row in plan:
        p = Path(row['source']); dst = SNAP/'NGsolve_fast'/row['path']
        assert sha(p)==row['SHA256'] and p.stat().st_mtime_ns==row['mtime_ns'], str(p)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p,dst)
        assert sha(dst)==row['SHA256']
        row['repository_path'] = dst.relative_to(ROOT).as_posix()
    dump(CAT/'source_copies.json', plan)
    dump(CAT/'cases.json', case_summaries)
    dump(CAT/'preparation.json', dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), source=str(SOURCE),
        payload_files=len(plan), payload_bytes=sum(r['bytes'] for r in plan), registered_cases=len(cases), new_FEM_solves=0,
        parent_commit='609ed6a6ccc37f5f83c78eadd46d36c5a07d4799', excluded=excluded,
        limits='Not a full raw-run backup. Only exact GUI read dependencies and allowlisted image/CSV assets are copied. Full solver sources, fields, meshes, intermediate evaluations and old runs stay in originals/earlier archives.',
        source_preserved=True, saved_validation='Original GUI acceptance/catalog/screenshots retained verbatim; newly executed checks are recorded separately.'))
    print(json.dumps(dict(payload_files=len(plan), payload_bytes=sum(r['bytes'] for r in plan), cases=len(cases), excluded=excluded), indent=2))

if __name__ == '__main__': main()
