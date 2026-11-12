"""Finalize local delivery only after numerical verification and actual visual QA."""
from pathlib import Path
import datetime,hashlib,json,shutil
import fitz
R=Path(__file__).resolve().parents[1];P=R.parents[1];O=R/'output';A=P/'artifacts/3mm6seg_raise_addlower_roi40_H100_20261108_v1'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
utc=lambda:datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
S=read(O/'FINAL_SUMMARY.json');qa=read(O/'visual_QA.json');recovery=read(R/'recovery/import_verified.json')
assert recovery['passed'] and qa['passed'] and qa['all_PDF_pages_inspected']
assert S['physical_magnet_count']==98 and S['variable_count']==27 and all(v['passed'] for v in S['validation'].values())
assert read(R/'pipeline_summary.json')['numerical_pipeline_complete']
assert read(R/'watcher_final.json')['stage']=='data_recovered_pending_local_artifacts'
base=read(R/'source/bootstrap.json')
assert all(sha(R/'code'/v['name'])==v['sha256'] for v in base['unchanged_solver_files'])
pdf=O/'pdf/magnet98_3mm6seg_ROI40_report.pdf'
with fitz.open(pdf) as doc:
    text='\n'.join(p.get_text() for p in doc)
    assert doc.page_count==13 and '98' in text and '27' in text and S['selected'] in text
S.update(visual_QA_pending=False,visual_QA='output/visual_QA.json',final_delivery_utc=utc(),recovery_verified=True)
S['optimization']['independent_final_validation_pending']=False
S['optimization']['validation_note']='This delivery includes the independent checks completed after optimization_summary.json was written.'
S['timing']['preparation_through_delivery_s']=(datetime.datetime.fromisoformat(S['final_delivery_utc'])-datetime.datetime.fromisoformat(S['timing']['prepared_utc'])).total_seconds()
(O/'FINAL_SUMMARY.json').write_text(json.dumps(S,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
pm=read(O/'pdf/PDF_manifest.json');pm.update(render_QA_pending=False,visual_QA='output/visual_QA.json');(O/'pdf/PDF_manifest.json').write_text(json.dumps(pm,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
core=[]
for folder in (S['selected'],'validation_initial_gpu','final_p5'):
    for name in ('case3d.json','mesh.vol','geometry.brep','potential.sol','result.json'):
        p=R/'results'/folder/name;assert p.is_file() and p.stat().st_size>0
        core.append(dict(path=str(p.relative_to(R)),bytes=p.stat().st_size,SHA256=sha(p)))
(O/'core_data_manifest.json').write_text(json.dumps(dict(utc=utc(),files=core,all_remote_run_data_manifest='recovery/manifest.json',recovery_verified='recovery/import_verified.json'),indent=2)+'\n')
A.mkdir(exist_ok=False)
files=[]
for p,name in [(pdf,'report.pdf')]+[(O/n,n) for n in ('geometry_3d.png','magnetization_sections.png','full_field_flux.png','ROI_uniformity_sections.png','center_axis_field_gradient.png','yoke_arc_detail.png','GPU_usage.png','angles.csv','magnetization.csv','metrics.csv','design_comparison.csv','center_axis.csv','FINAL_SUMMARY.json','REPORT.txt','visual_QA.json','core_data_manifest.json')]:
    dst=A/name;shutil.copy2(p,dst);assert sha(dst)==sha(p);files.append(dict(name=name,bytes=dst.stat().st_size,SHA256=sha(dst),source=str(p)))
record=dict(utc=utc(),destination=str(A),files=files,total_bytes=sum(x['bytes'] for x in files),selected=S['selected'],numerical_verification_passed=True,visual_QA_passed=True,remote_recovery_hash_verified=True,server_shutdown=False,git_operation=False)
(A/'manifest.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
(R/'delivery.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
(R/'completion.json').write_text(json.dumps(dict(completed=True,utc=utc(),selected=S['selected'],optimization_converged=S['optimization']['success'],stop_reason=S['optimization']['stop_reason'],numerical_verification_passed=True,remote_recovery_complete=True,local_visual_QA_complete=True,delivery=str(A),server_lifecycle_unchanged=True),indent=2)+'\n')
print(json.dumps({k:v for k,v in record.items() if k!='files'}),flush=True)
