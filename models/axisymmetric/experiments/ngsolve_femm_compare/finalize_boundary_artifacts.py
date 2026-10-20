from pathlib import Path
import json,zipfile,hashlib,re,shutil
from PIL import Image
import axisym as a
B=a.BASE;O=B/'deliverables'
# Retain the historical report as an explicitly labelled prior stage.
history=O/'initial_comparison_report_archive.html'
if not history.exists():shutil.copy2(O/'NGSolve_FEMM_report.html',history)
new=(O/'boundary_diagnosis_report.html').read_text(encoding='utf-8');old=history.read_text(encoding='utf-8');oldbody=old.split('<body>',1)[1].rsplit('</body>',1)[0]
if (O/'speed_report_fragment.html').exists():new=new.replace('</body>',(O/'speed_report_fragment.html').read_text(encoding='utf-8')+'</body>')
combined=new.replace('</body>','<hr><details><summary>以前の導入・保存済み解比較（境界診断前の履歴）</summary><p>以下は追加診断前の記録。境界の判定と追加FEMM解析については上の最新診断を優先する。</p>'+oldbody+'</details></body>')
(O/'NGSolve_FEMM_report.html').write_text(combined,encoding='utf-8')
images=[]
for name in ['boundary_diagnosis.png','corrected_boundary_differences.png','speed_accuracy_comparison.png']:
    if not (O/name).exists():continue
    p=O/name;im=Image.open(p);im.verify();images.append({'file':name,'size':Image.open(p).size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'pixel_review':'performed separately using view_image before delivery'})
(O/'boundary_image_validation.json').write_text(json.dumps(images,indent=2))
files=[]
for directory in ['diagnosis','speed','inputs/D80_H25_flat','results/D80_H25_flat_corrected_baseline_h0.5','results/D80_H25_flat_corrected_baseline_h0.25','results/speed_ng_repeat_1','results/speed_ng_repeat_2','results/speed_ng_repeat_3','results/speed_candidate_ng_h1_p2','results/speed_candidate_ng_h1_p3']:
    for p in (B/directory).rglob('*'):
        if p.is_file() and (p.suffix in ['.json','.csv','.npz','.fem','.lua']):files.append(p)
for name in ['axisym.py','requirements.txt','requirements-lock.txt','RUN_STATUS.json','boundary_diagnosis.py','linear_ng_diagnosis.py','analytic_disk.py','test_boundary_diagnosis.py','make_boundary_report.py','finalize_boundary_artifacts.py','test_results_boundary.txt','speed_benchmark.py','speed_ng_worker.py','make_speed_report.py']:
    files.append(B/name)
files += [p for p in O.iterdir() if p.is_file() and p.suffix!='.zip' and not p.name.startswith('library')]
archive=O/'NGSolve_FEMM_reproducible_bundle.zip';temp=O/'NGSolve_FEMM_reproducible_bundle.updated.zip';newnames={str(p.relative_to(B)).replace('\\','/') for p in files}
with zipfile.ZipFile(archive) as prior,zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as out:
    for info in prior.infolist():
        if info.filename not in newnames:out.writestr(info,prior.read(info.filename))
    for p in files:out.write(p,p.relative_to(B))
with zipfile.ZipFile(temp) as z:assert z.testzip() is None;entries=len(z.namelist())
temp.replace(archive)
(O/'boundary_artifact_integrity.json').write_text(json.dumps({'bundle_bytes':archive.stat().st_size,'bundle_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'bundle_entries':entries,'native_ans_files':'Retained locally in diagnosis folders; omitted from ZIP, reproduced by included .fem and .lua.','images':images},indent=2))
print(json.dumps({'bundle_bytes':archive.stat().st_size,'entries':entries,'new_files':len(files)}))
