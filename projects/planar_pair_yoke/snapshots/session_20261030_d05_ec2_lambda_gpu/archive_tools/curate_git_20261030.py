from pathlib import Path
import ast, collections, datetime, hashlib, json, re, shutil

W = Path(__file__).resolve().parent
S = W / 'git_archive_20261030'
BASE = 'd6616658f08e2b5f8a1b5e4bd78469a39ea90d52'
CASES = ['benchmark_D05_newEC2_20261030', 'lambda_gpu_migration_20261030', 'lambda_gpu_full40_20261030']
ALLOWED = {'.py', '.json', '.jsonl', '.csv', '.md', '.txt', '.log', '.png', '.pdf', '.svg', '.toml', '.yaml', '.yml', '.sh', '.diff', '.patch'}
OMIT_NAMES = {'known_hosts_verified', 'remote.ps1', 'host_probe_connected.json', 'host_probe.py', 'console_diagnosis_20261030.json', 'CONNECTION_BLOCKER.json', 'connection_new_dns_0205.json', 'sg_change_verified.json', 'delivery_manifest.json', 'PREPARED_FILES.json', 'README_CURRENT_HANDOFF.md', 'read_status.py', 'light_package_receipt.json'}
HEAVY = {'.sol', '.vol', '.npz', '.npy', '.zip', '.gz', '.tar', '.dll', '.so', '.exe', '.pyc'}
PATTERNS = [rb'-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----', rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b', rb'\bgh[pousr]_[A-Za-z0-9]{30,}\b', rb'\bgithub_pat_[A-Za-z0-9_]{40,}\b', rb'https?://[^\s/@:]+:[^\s/@]+@', rb'(?i)(?:authorization\s*:\s*bearer\s+\S+|x-amz-signature=|x-goog-signature=)', rb'(?i)(?:api[_-]?key|access[_-]?token|client[_-]?secret|aws_secret_access_key)\s*[=:]\s*[\x22\x27][A-Za-z0-9_+/=-]{16,}']

def sha(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda: f.read(8*1024*1024), b''): h.update(b)
    return h.hexdigest()

def put(p, v):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(v if isinstance(v, str) else json.dumps(v, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')

def excluded(p, root):
    rel = p.relative_to(root).as_posix().lower()
    return any(x in rel for x in ['library', 'xattrs', '__pycache__', '/.git/', '/.venv/']) or p.name in OMIT_NAMES or p.suffix.lower() in {'.pem', '.key', '.ps1', '.jpg'}

def keep(p, root):
    if excluded(p, root) or p.suffix.lower() not in ALLOWED or p.stat().st_size > 4*1024*1024: return False
    rel = p.relative_to(root).as_posix()
    if root.name == CASES[0]:
        return rel.startswith('returned/') or rel.startswith('reference/') or ('/' not in rel and p.name in {'README.md','README_RESULTS_JA.txt','comparison_summary.json','build_comparison.py','code_changes.diff','baseline_stage_timing.csv','iteration_comparison.csv','timing_comparison.csv','transfer_timing.json','return_files_verified.json','return_transfer_verified.json','final_delivery_verified.json','STOP_VERIFIED_20261030.json'})
    if root.name == CASES[1]:
        return rel.startswith(('snapshot/', 'recovered/')) or ('/' not in rel and p.name in {'README_LAMBDA_BENCHMARK.md','benchmark_summary.json','metrics.csv','timing.csv','migration.patch','RTX5090_reference.json','paired_worker.py','run_lambda_benchmark.py','setup_remote.sh','summarize_results.py','local_source_audit.json','source_final_hash_check.json','recovery_verification.json'})
    return rel.startswith('recovered/') or ('/' not in rel and p.name in {'README_RESULTS.md','comparison.csv','final_summary.json','timing.csv','run_full40.py','diagnose_roundtrip.py','repair_postprocess.py','prepare_final_gradient.py','summarize_final.py','recovery_verification.json','source_final_audit.json','figure_and_code_review.json','light_package_receipt.json'})

assert not S.exists(), 'Never overwrite an existing archive preparation'
selected, omitted, issues = [], [], []
for name in CASES:
    root = W/name
    for p in sorted(root.rglob('*')):
        if not p.is_file() or p.is_symlink() or excluded(p, root): continue
        rel = p.relative_to(W).as_posix()
        if keep(p, root):
            data = p.read_bytes()
            if p.suffix.lower() not in {'.png','.pdf'}:
                for i, pat in enumerate(PATTERNS):
                    if re.search(pat, data): issues.append({'path': rel, 'signature': i})
                if p.suffix == '.py': ast.parse(data.decode('utf-8-sig'), filename=rel)
                if p.suffix == '.json': json.loads(data.decode('utf-8-sig'))
                if p.suffix == '.jsonl':
                    for line in data.decode('utf-8-sig').splitlines():
                        if line.strip(): json.loads(line)
            selected.append({'source':str(p),'destination':'cases/'+rel,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
        elif p.suffix.lower() in HEAVY and p.suffix.lower() != '.pyc':
            omitted.append({'case':name,'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p),'hash_basis':'fresh local SHA256 during archive curation','reason':'raw FEM, dense samples, duplicate archive or binary; retained locally'})
assert not issues, json.dumps(issues)
S.mkdir()
for e in selected:
    target = S/e['destination']; target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(e['source'],target)
    assert sha(target) == e['sha256'] == sha(Path(e['source']))
put(S/'SOURCE_MANIFEST.json',{'base_commit':BASE,'source_file_count':len(selected),'source_bytes':sum(e['bytes'] for e in selected),'files':selected})
put(S/'RAW_ORIGINALS_INDEX.json',{'files':omitted,'remote_only_indices':['cases/benchmark_D05_newEC2_20261030/returned/heavy_data_index.json','cases/lambda_gpu_full40_20261030/recovered/full40_20261030/omitted_intermediate_fields.json'],'note':'Remote-only hashes are prior verified evidence, not freshly re-read remote data. Git is not a full raw-data backup.'})
put(S/'CASE_INDEX.json',[{'case':name,'source':str(W/name),'files':sum(e['destination'].startswith('cases/'+name+'/') for e in selected),'bytes':sum(e['bytes'] for e in selected if e['destination'].startswith('cases/'+name+'/'))} for name in CASES])
put(S/'CONTENT_REVIEW.json',{'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'private_remote':'Aion-Biosciences/mri-magnet-ngsolve','branch':'main','credential_signatures_found':issues,'original_copy_SHA256_equal':True,'original_project_policy':'Only immutable transfer snapshots used; current C:/dev/NGsolve_fast not read or modified for this archive','excluded':'SSH keys, auth/Library receipts, connection/SG screenshots and transport helpers, raw FEM, dense NPZ, archives, environment binaries and caches','new_FEM_solves':0})
print(json.dumps({'selected_files':len(selected),'selected_bytes':sum(e['bytes'] for e in selected),'by_extension':dict(collections.Counter(Path(e['source']).suffix for e in selected)),'heavy_local_files_indexed':len(omitted),'heavy_local_bytes':sum(e['bytes'] for e in omitted),'secret_hits':issues},indent=2))
