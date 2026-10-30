"""Archive this completed run; index rather than duplicate intermediate fields."""
import datetime,hashlib,json,pathlib,tarfile
F=pathlib.Path(__file__).resolve().parent;B=F.parent;N=B/'project/runs/lambda_gpu_full40_20261030'
read=lambda p:json.loads(p.read_text())
assert read(F/'pipeline_status.json')['stage']=='numerical_complete','Not yet verified'
v=read(N/'results/final_validation.json');assert v['all_mean_constraints_passed']
selected={pathlib.Path(v['raw_optimizer_endpoint']['source_folder']),*[pathlib.Path(x['source_folder']) for x in v['independent_checks'].values()]}
old=read(N/'phase_archive/benchmark3/results/selected_candidate.json')
selected.add(N/'evaluations'/pathlib.Path(old['source_folder']).name)
chosen=[];omitted=[]
for p in N.rglob('*'):
 if not p.is_file():continue
 rel=p.relative_to(N)
 if any(x in ('cache','tmp','__pycache__') for x in rel.parts) or p.suffix in ('.pyc','.pyo'):continue
 assert p.suffix not in ('.pem','.key','.pfx','.p12')
 keep=True
 if rel.parts[0]=='evaluations' and not any(p.is_relative_to(s) for s in selected):
  keep=p.suffix in ('.json','.jsonl','.csv','.log','.txt','.py','.md','.sh')
 row=dict(path=p.relative_to(B).as_posix(),bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest())
 if keep:chosen.append((p,row))
 else:omitted.append(row)
for p in F.iterdir():
 if p.is_file() and p.suffix in ('.json','.jsonl','.log','.py','.md','.csv') and p.name not in ('result_manifest.json','archive_receipt.json','omitted_intermediate_fields.json'):
  chosen.append((p,dict(path=p.relative_to(B).as_posix(),bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest())))
for name in ('environment.json','migration_audit.json','environment_probe.log','setup_complete.json','CPU_GPU_acceptance.json','RTX5090_reference.json'):
 p=B/name
 if p.exists():chosen.append((p,dict(path=p.relative_to(B).as_posix(),bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest())))
om=dict(remote_base=str(B),reason='Intermediate fields retained unchanged on Lambda; settings and complete evaluation summaries/history included. Original baseline, warm start, raw endpoint and all adopted independent validation fields included.',files=omitted,total_bytes=sum(x['bytes'] for x in omitted))
q=F/'omitted_intermediate_fields.json';q.write_text(json.dumps(om,indent=2));chosen.append((q,dict(path=q.relative_to(B).as_posix(),bytes=q.stat().st_size,sha256=hashlib.sha256(q.read_bytes()).hexdigest())))
manifest=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),remote_base=str(B),selected_field_folders=sorted(map(str,selected)),files=[r for p,r in chosen],total_bytes=sum(r['bytes'] for p,r in chosen))
q=F/'result_manifest.json';q.write_text(json.dumps(manifest,indent=2))
archive=F/'full40_results.tar.gz'
assert not archive.exists(),'No overwrite'
with tarfile.open(archive,'w:gz',compresslevel=3) as t:
 for p,r in chosen:t.add(p,arcname=r['path'])
 t.add(q,arcname=q.relative_to(B).as_posix())
receipt=dict(files=len(chosen),bytes=manifest['total_bytes'],archive_bytes=archive.stat().st_size,archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),omitted_field_files=len(omitted),omitted_field_bytes=om['total_bytes'])
(F/'archive_receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))
