from pathlib import Path
import json,zipfile,hashlib
from PIL import Image
import axisym as a
B=a.BASE;O=B/'deliverables';result=json.loads((O/'ADJOINT_SMALL_OPTIMIZATION_RESULT.json').read_text())
status={'stage':'recovery diagnosis, validated nonlinear adjoint and bounded6-step optimization complete','ngsolve':'6.2.2608','tests':'8 passed in1.77s','native_FEMM_new_solves_this_stage':0,'native_FEMM_saved_solution_readbacks':2,'candidate_rms_ppm':82.6959786307681,'candidate_center_T':.04978765547668669,'candidate_gradient_T_m':-1.3589982710126864,'empirical_numerical_working_budget_ppm':5,'native_FEMM_candidate_validation':'not performed; existing active optimization left running','remaining':['native FEMM new-candidate check when resources permit','larger deformation and zero-thickness topology','material and manufacturing uncertainty','global/full optimization outside6-step experiment']}
(B/'RUN_STATUS.json').write_text(json.dumps(status,indent=2));(B/'test_results_precision.txt').write_text('8 passed in1.77s\nCommand: python -m pytest -q test_axisym.py test_boundary_diagnosis.py test_recovery.py\n')
plan=B/'ADJOINT_PLAN.md';old=plan.read_text(encoding='utf-8')
if not old.startswith('# 実装状況'):
    plan.write_text('# 実装状況（精度診断後の追加承認に基づく更新）\n\n非線形離散随伴、10係数・49直線面のメッシュ変形、固定ROI・中心正規化を実装済み。全10方向と3本のTaylor系列、許容値とメッシュの感度依存を検証済み。6反復の限定試行と独立再メッシュを完了。詳細は deliverables/ADJOINT_SMALL_OPTIMIZATION_RESULT.json。ゼロ肉厚の位相変化、大変形、候補の新規FEMM照合、大域最適化は未完了。\n\n以下は当初段階の計画を履歴として保存したもの。現在の状態は上記とRUN_STATUS.jsonを優先する。\n\n'+old,encoding='utf-8')
decision=O/'BOUNDARY_DECISION.json';d=json.loads(decision.read_text());d['conditional_optimization_status']='Harmonic recovery diagnosed native readback error. Nonlinear adjoint passed Taylor tests; bounded6-step candidate independently remeshed at82.69598ppm. Native FEMM candidate solve not performed.';d['latest_evidence']='ADJOINT_SMALL_OPTIMIZATION_RESULT.json and NUMERICAL_ERROR_BUDGET.json';d['candidate_profile']=str(B/'inputs/D80_H25_adjoint_candidate/profile.csv');decision.write_text(json.dumps(d,indent=2))
images=[]
for name in ['recovery_difference_maps.png','adjoint_validation_and_candidate.png','candidate_roi_field.png']:
    p=O/name;im=Image.open(p);im.verify();images.append({'filename':name,'pixels':Image.open(p).size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'visual_review':'actual pixels inspected with view_image after final rendering'})
(O/'precision_image_validation.json').write_text(json.dumps(images,indent=2))
files=[p for p in B.glob('*.py') if p.name!='probe_ng.py']+[B/'ADJOINT_PLAN.md',B/'RUN_STATUS.json',B/'requirements-lock.txt',B/'test_results_precision.txt']
for folder in ['recovery','adjoint','inputs/D80_H25_adjoint_candidate']:
    files.extend(p for p in (B/folder).rglob('*') if p.is_file() and p.suffix in ['.json','.csv','.npz','.fem','.lua'])
for folder in (B/'results').iterdir():
    if folder.name.startswith(('D80_H25_candidate_','D80_H25_accuracy_')):files.extend(p for p in folder.iterdir() if p.suffix in ['.json','.npz'])
files.extend(p for p in (B/'source_reference').iterdir() if p.is_file());files.extend(p for p in O.iterdir() if p.is_file() and p.suffix!='.zip' and not p.name.startswith('library'))
files=list(dict.fromkeys(files));names={p.relative_to(B).as_posix() for p in files};archive=O/'NGSolve_FEMM_reproducible_bundle.zip';tmp=O/'precision_updated_bundle.zip'
with zipfile.ZipFile(archive) as prev,zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as out:
    for info in prev.infolist():
        if info.filename not in names:out.writestr(info,prev.read(info.filename))
    for p in files:out.write(p,p.relative_to(B))
with zipfile.ZipFile(tmp) as z:assert z.testzip() is None;entries=len(z.namelist())
tmp.replace(archive);integrity={'bundle_bytes':archive.stat().st_size,'entries':entries,'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'images':images,'report_bytes':(O/'NGSolve_FEMM_report.html').stat().st_size};(O/'precision_artifact_integrity.json').write_text(json.dumps(integrity,indent=2));print(json.dumps(integrity,indent=2))
