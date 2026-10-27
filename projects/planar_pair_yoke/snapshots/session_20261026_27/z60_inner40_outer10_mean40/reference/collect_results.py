import hashlib,zipfile,datetime,shutil
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for n in ['baseline','optimization','validation_restored_base','validation_restored_refined','validation_restored_expanded']:
 assert json.loads((B/'job_states'/(n+'.json')).read_text())['stage']=='complete' and not(B/'runs'/n/'RUNNING.lock').exists()
F=B/'deliverables_inner40_outer10_z60_mean40';shutil.copytree(B/'runs/optimization',F)
for case in ['base','refined','expanded']:
 r=B/'runs'/('validation_restored_'+case)/'results'
 for p in r.iterdir():
  if p.name=='validation_'+case+'.json' or p.suffix=='.npz' or p.name in ['initial_p2p.json','final_'+case+'_cold.sol']:shutil.copy2(p,F/'results'/p.name)
 for p in (B/'runs'/('validation_restored_'+case)/'logs').glob('*'):
  if p.is_file():shutil.copy2(p,F/'logs'/('validation_'+case+'_'+p.name))
shutil.copytree(B/'job_states',F/'job_states')
for case in ['base','refined','expanded']:
 shutil.copy2(B/'job_states'/('validation_restored_'+case+'.json'),F/'job_states'/('validation_'+case+'.json'))
 shutil.copy2(B/'runs'/('validation_'+case)/'results'/('validation_'+case+'.json'),F/'reference'/('prerestoration_validation_'+case+'.json'))
shutil.copy2(F/'results/selected_candidate.json',F/'reference/optimizer_selected_candidate_before_restoration.json')
selection=json.loads((B/'runs/validation_restored_base/results/selected_candidate.json').read_text())
selection['record']=json.loads((F/'results/validation_base.json').read_text())
(F/'results/selected_candidate.json').write_text(json.dumps(selection,indent=2)+'\n')
for n in ['USER_PRACTICAL_ACCEPTANCE.json','FEASIBILITY_RESTORATION.json','restored_validation_launch.json']:shutil.copy2(B/n,F/n)
for n in ['validate_final.py','nnls_kkt.py']:shutil.copy2(B/'runs/validation_restored_base/code'/n,F/'code'/n)
for n in ['launch_restored_validations.py']:
 if (B/n).exists():shutil.copy2(B/n,F/n)
for n in ['deployment.json','payload_manifest.json','TRANSFER_VERIFIED.json','validation_launch.json','optimization_controller.py','controller_status.json','worker_supervisor.py']:shutil.copy2(B/n,F/n)
old=Path(D['source_unchanged_geometry']);shutil.copy2(old/'USER_STOPPED_LOW_FIELD_CONFIRMED.json',F/'reference/USER_STOPPED_LOW_FIELD_CONFIRMED.json')
for n in ['ROUNDOFF_FIX_V2.json','ROUNDOFF_REGRESSION.json','PREVIOUS_RESULTS_UNCHANGED.json']:shutil.copy2(old/n,F/'reference'/n)
original=json.loads((B/'payload_manifest.json').read_text());assert sha(B/'mean40_payload.zip')==original['archive_sha256']
for n,h in original['files'].items():assert sha(B/'template'/n)==h,n
manifest={str(p.relative_to(B)):{'sha256':sha(p),'bytes':p.stat().st_size} for p in F.rglob('*') if p.is_file()}
out=B/'results_return_20261026.zip';assert not out.exists()
with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
 for rel in manifest:z.write(B/rel,rel)
 z.writestr('RETURN_MANIFEST.json',json.dumps(manifest,indent=2))
receipt=dict(UTC=datetime.datetime.now(datetime.timezone.utc).isoformat(),archive=str(out),sha256=sha(out),bytes=out.stat().st_size,member_count=len(manifest)+1,original_payload_unchanged=True)
(B/'results_return_receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt,indent=2))
