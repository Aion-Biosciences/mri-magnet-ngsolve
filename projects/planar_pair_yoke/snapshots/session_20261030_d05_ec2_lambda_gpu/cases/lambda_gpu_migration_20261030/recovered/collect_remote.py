"""Collect only this completed benchmark, excluding environment/cache/credentials."""
import datetime,difflib,hashlib,json,pathlib,subprocess,tarfile
R=pathlib.Path(__file__).resolve().parent;P=R/'project';run=P/'runs/lambda_gpu_3iter'
status=json.loads((R/'pipeline_status.json').read_text());assert status['stage']=='complete','Do not collect unfinished results as complete'
manifest=json.loads((P/'source_manifest.json').read_text());changes=[]
for row in manifest['files']:
    f=P/row['path'];now=hashlib.sha256(f.read_bytes()).hexdigest()
    if now!=row['sha256']:changes.append(dict(path=row['path'],original_sha256=row['sha256'],lambda_sha256=now))
assert [v['path'] for v in changes]==['acceleration/linux_python.sh'],changes
audit=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),source_files=len(manifest['files']),changes=changes,source_numerical_code_unchanged=True,
  additional_files=['paired_worker.py','run_lambda_benchmark.py','collect_remote.py'],
  run_changes='New run only: max_accepted_iterations=3; no continuation; wrapper removes WSL path and empty LD_LIBRARY_PATH component; paired_worker is a test harness. Original solver/gradient source unchanged.',
  environment={'python':subprocess.check_output([str(R/'env/bin/python'),'--version'],text=True).strip(),'GPU':subprocess.check_output(['nvidia-smi','--query-gpu=name,driver_version,memory.total,compute_cap','--format=csv,noheader'],text=True).strip()},
  scope='Three iterations only; selected candidate is not a fully converged/independently validated final design. No power or Git operation.')
(R/'migration_audit.json').write_text(json.dumps(audit,indent=2))
chosen=[]
for f in R.iterdir():
    if f.is_file() and f.suffix in ['.json','.jsonl','.log','.py','.sh','.md','.csv','.patch']:chosen.append(f)
for f in P.rglob('*'):
    if not f.is_file():continue
    rel=f.relative_to(P)
    if any(v in ['__pycache__','cache','tmp','unused_cpu_template'] for v in rel.parts):continue
    if f.suffix in ['.pyc','.pyo']:continue
    chosen.append(f)
chosen=sorted(set(chosen));index=[]
for f in chosen:
    assert f.suffix not in ['.pem','.key','.p12','.pfx']
    index.append(dict(path=f.relative_to(R).as_posix(),bytes=f.stat().st_size,sha256=hashlib.sha256(f.read_bytes()).hexdigest()))
(R/'result_manifest.json').write_text(json.dumps(dict(files=index,total_bytes=sum(v['bytes'] for v in index)),indent=2))
with tarfile.open(R/'benchmark_results.tar.gz','w:gz',compresslevel=3) as t:
    for f in chosen+[R/'result_manifest.json']:t.add(f,arcname=f.relative_to(R).as_posix())
info=dict(files=len(index),bytes=sum(v['bytes'] for v in index),archive_bytes=(R/'benchmark_results.tar.gz').stat().st_size,sha256=hashlib.sha256((R/'benchmark_results.tar.gz').read_bytes()).hexdigest())
(R/'archive_receipt.json').write_text(json.dumps(info,indent=2));print(json.dumps(info))
