import hashlib,zipfile,datetime,shutil
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
s=json.loads((B/'COMPUTATION_SUMMARY.json').read_text());assert s['mean_constraints_all_pass']
restored=(B/'FEASIBILITY_RESTORATION.json').exists()
prefix='validation_restored_' if restored else 'validation_'
for n in ['baseline','optimization']+[prefix+c for c in ['base','refined','expanded']]:
 assert json.loads((B/'job_states'/(n+'.json')).read_text())['stage']=='complete' and not(B/'runs'/n/'RUNNING.lock').exists()
F=B/'deliverables_inner32_z50_leftinit';shutil.copytree(B/'runs/optimization',F)
for case in ['base','refined','expanded']:
 r=B/'runs'/(prefix+case)/'results'
 for p in r.iterdir():
  if p.name=='validation_'+case+'.json' or p.suffix=='.npz' or p.name in ['initial_p2p.json','final_'+case+'_cold.sol']:shutil.copy2(p,F/'results'/p.name)
 for p in (B/'runs'/(prefix+case)/'logs').glob('*'):
  if p.is_file():shutil.copy2(p,F/'logs'/('validation_'+case+'_'+p.name))
shutil.copytree(B/'job_states',F/'job_states')
if restored:
 for case in ['base','refined','expanded']:
  shutil.copy2(B/'job_states'/(prefix+case+'.json'),F/'job_states'/('validation_'+case+'.json'))
  shutil.copy2(B/'runs'/('validation_'+case)/'results'/('validation_'+case+'.json'),F/'reference'/('prerestoration_validation_'+case+'.json'))
 shutil.copy2(F/'results/selected_candidate.json',F/'reference/optimizer_selected_candidate_before_restoration.json')
 sel=json.loads((B/'runs/validation_restored_base/results/selected_candidate.json').read_text());sel['record']=json.loads((F/'results/validation_base.json').read_text());(F/'results/selected_candidate.json').write_text(json.dumps(sel,indent=2)+'\n')
 shutil.copy2(B/'FEASIBILITY_RESTORATION.json',F/'FEASIBILITY_RESTORATION.json')
for n in ['deployment.json','payload_manifest.json','TRANSFER_VERIFIED.json','optimization_controller.py','worker_supervisor.py','COMPUTATION_SUMMARY.json']:shutil.copy2(B/n,F/n)
right=Path(D['right_start_reference']);ref=F/'reference/right_start';ref.mkdir()
for name in ['FINAL_SUMMARY.json','config/case.json','config/optimization.json','results/optimizer_result.json','results/selected_candidate.json','results/history.json','results/validation_base.json','results/validation_refined.json','results/validation_expanded.json','results/final_ROI_map.npz','results/final_ROI_map_refined.npz','results/final_ROI_map_expanded.npz']:
 dest=ref/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(right/name,dest)
raw=right.parent/'runs/validation_base/results'
for name in ['validation_base.json','selected_candidate.json','final_ROI_map.npz']:
 dest=ref/'raw_optimizer_best'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(raw/name,dest)
shutil.copy2(B/'runs/validation_base/results/final_ROI_map.npz',F/'reference/left_raw_optimizer_best_ROI_map.npz')
shutil.copy2(B/'runs/validation_base/results/validation_base.json',F/'reference/left_raw_optimizer_best_validation.json')
assert json.loads((ref/'config/case.json').read_text())['ROI']==json.loads((F/'config/case.json').read_text())['ROI']
for folder in ['base','mesh_refined','boundary_expanded']:
 assert sha(right/'inputs/source_run/meshes'/folder/'mesh.vol')==sha(F/'inputs/source_run/meshes'/folder/'mesh.vol')
reference_hashes={p.relative_to(ref).as_posix():sha(p) for p in ref.rglob('*') if p.is_file()}
(F/'reference/RIGHT_START_REFERENCE_SHA256.json').write_text(json.dumps(reference_hashes,indent=2)+'\n')
original=json.loads((B/'payload_manifest.json').read_text());assert sha(B/'inner32_payload.zip')==original['archive_sha256']
for n,h in original['files'].items():assert sha(B/'template'/n)==h,n
manifest={str(p.relative_to(B)):{'sha256':sha(p),'bytes':p.stat().st_size} for p in F.rglob('*') if p.is_file()}
out=B/'results_return_20261026.zip';assert not out.exists()
with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
 for rel in manifest:z.write(B/rel,rel)
 z.writestr('RETURN_MANIFEST.json',json.dumps(manifest,indent=2))
receipt=dict(UTC=datetime.datetime.now(datetime.timezone.utc).isoformat(),archive=str(out),sha256=sha(out),bytes=out.stat().st_size,member_count=len(manifest)+1,original_payload_unchanged=True)
(B/'results_return_receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt,indent=2))
