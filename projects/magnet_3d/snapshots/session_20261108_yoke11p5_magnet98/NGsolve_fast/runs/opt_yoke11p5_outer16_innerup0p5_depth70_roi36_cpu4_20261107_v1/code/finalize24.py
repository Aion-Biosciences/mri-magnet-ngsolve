"""Package local deliverables only after numerical completion and visual QA."""
from pathlib import Path
import datetime, hashlib, json, shutil
import fitz

R=Path(__file__).resolve().parents[1]
P=R.parents[1]
O=R/'output'
A=P/'artifacts'/'yoke11p5_outer16_innerup0p5_roi36_20261107_v1'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
utc=lambda:datetime.datetime.now(datetime.timezone.utc).isoformat()

def stream_sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

assert not (R/'pipeline.lock').exists()
assert not (R/'postprocess.lock').exists()
assert read(R/'pipeline_summary.json')['numerical_pipeline_complete']
assert read(R/'postprocess_status.json')['artifact_generation_complete']
assert (R/'logs/GPU_usage_metadata.json').exists()
qa=read(O/'visual_QA.json')
assert qa['passed'] and qa['all_PDF_pages_inspected']
S=read(O/'FINAL_SUMMARY.json')
assert all(v['passed'] for v in S['validation'].values())
assert S['physical_magnet_count']==82 and S['variable_count']==24
base=read(R/'source/bootstrap.json')
assert all(sha(R/'code'/v['name'])==v['sha256'] for v in base['unchanged_solver_files'])
pdf=O/'pdf/yoke11p5_outer16_innerup0p5_ROI36_report.pdf'
with fitz.open(pdf) as d:
    assert d.page_count==13
    text='\n'.join(p.get_text() for p in d)
    assert '82' in text and '24' in text and S['selected'] in text

S.update(visual_QA_pending=False,visual_QA='output/visual_QA.json',final_delivery_utc=utc())
S['optimization']['independent_final_validation_pending']=False
S['optimization']['validation_status_note']='Original optimization_summary.json records the state at optimization end; subsequent independent checks are complete here.'
S['timing']['preparation_through_delivery_wall_s']=(datetime.datetime.fromisoformat(S['final_delivery_utc'])-datetime.datetime.fromisoformat(S['timing']['prepared_utc'])).total_seconds()
(O/'FINAL_SUMMARY.json').write_text(json.dumps(S,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
manifest=read(O/'pdf/PDF_manifest.json')
manifest.update(render_QA_pending=False,visual_QA='output/visual_QA.json')
(O/'pdf/PDF_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
data=[]
for folder in (S['selected'],'final_cold','final_p5','final_outer'):
    for name in ('case3d.json','geometry_checks.json','geometry.brep','mesh.vol','potential.sol','result.json'):
        p=R/'results'/folder/name
        assert p.is_file() and p.stat().st_size>0,p
        data.append(dict(path=str(p.relative_to(R)),bytes=p.stat().st_size,SHA256=stream_sha(p)))
(O/'core_data_manifest.json').write_text(json.dumps(dict(utc=utc(),run=str(R),files=data,scope='Selected and independent fields retained locally; no cloud transfer'),indent=2)+'\n',encoding='utf8')
A.mkdir(exist_ok=False)
pairs=[(pdf,'report.pdf')]
pairs.extend((O/n,n) for n in ['geometry_3d.png','magnetization_sections.png','full_field_flux.png','ROI_uniformity_sections.png','center_axis_field_gradient.png','yoke_arc_detail.png','GPU_usage.png','angles.csv','magnetization.csv','metrics.csv','design_comparison.csv','FINAL_SUMMARY.json','REPORT.txt','calculation_report.html','visual_QA.json','core_data_manifest.json'])
pairs.extend((p,p.name) for p in O.glob('*axis*.csv'))
files=[]
for src,name in pairs:
    dst=A/name
    shutil.copy2(src,dst)
    digest=sha(src)
    assert digest==sha(dst)
    files.append(dict(file=name,bytes=dst.stat().st_size,SHA256=digest,source=str(src)))
record=dict(utc=utc(),run=str(R),destination=str(A),files=files,total_bytes=sum(v['bytes'] for v in files),selected=S['selected'],numerical_validation_passed=True,visual_QA_passed=True,new_FEM_solves=0,cloud_upload=False,git_operation=False,source_solver_hashes_unchanged=True)
(A/'manifest.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
(R/'delivery.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
for filename in ('pipeline_summary.json','postprocess_status.json'):
    state=read(R/filename)
    state.update(visual_QA_pending=False,visual_QA_completed_utc=utc())
    if filename=='postprocess_status.json':state['stage']='complete'
    (R/filename).write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
(R/'completion.json').write_text(json.dumps(dict(utc=utc(),completed=True,numerical_pipeline_complete=True,artifacts_complete=True,visual_QA_complete=True,optimization_converged=S['optimization']['success'],stop_reason=S['optimization']['stop_reason'],selected=S['selected'],delivery=str(A),run_jobs_ended=True,git_mutation=False,cloud_upload=False),indent=2)+'\n',encoding='utf8')
print(json.dumps(dict(destination=str(A),files=len(files),total_bytes=record['total_bytes'],selected=S['selected'],total_wall_s=S['timing']['preparation_through_delivery_wall_s']),ensure_ascii=False))
