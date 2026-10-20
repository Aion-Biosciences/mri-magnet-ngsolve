"""Update reproducible bundle and current status after native validation."""
from pathlib import Path
import json,zipfile,hashlib
from PIL import Image
import axisym as a
B=a.BASE;D=B/'deliverables';load=lambda p:json.loads(Path(p).read_text());r=load(D/'D80_native_candidate_validation.json')
assert len(r['all_native'])==6 and r['native_finest']['roi_mesh_mm']==.015625
status={'stage':'H17 unchanged eval56 reevaluation and D80 native-candidate validation complete','ngsolve':'6.2.2608','tests':'16 passed in2.22s','D80_native_RMS_ppm':r['native_finest']['metrics']['rms_ppm'],'D80_NG_RMS_ppm':r['NG_reference']['metrics']['192']['rms_ppm'],'D80_measured_native_below100':r['native_100ppm_measured_pass'],'H17_native_RMS_ppm':233.82313777578963,'H17_NG_RMS_ppm':232.02733444847735,'original_FEMM_ClassE':'not modified, stopped, or connected through COM','remaining':r['limitations']}
(B/'RUN_STATUS.json').write_text(json.dumps(status,indent=2));(B/'test_results_native.txt').write_text('16 passed in2.22s\npython -m pytest -q test_axisym.py test_boundary_diagnosis.py test_recovery.py test_shape_safety.py\n')
(B/'candidate_femm/RESUMED_AND_COMPLETED_AFTER_H17.json').write_text(json.dumps({'priority_history':'D80 paused for H17 eval56, H17 reports and Library completed first, then D80 resumed','status':status,'native_results':[x['tag'] for x in r['all_native']]},indent=2))
decision=load(D/'BOUNDARY_DECISION.json');decision['conditional_optimization_status']='Six-step candidate from flat seed; not converged optimizer. Native FEMM correctedIABC validation now complete.';decision['native_candidate_RMS_ppm']=r['native_finest']['metrics']['rms_ppm'];decision['latest_evidence']='D80_native_candidate_validation.json; H17_reevaluation/deliverables/H17_reevaluation_results.json';(D/'BOUNDARY_DECISION.json').write_text(json.dumps(decision,indent=2))
plan=load(D/'SHAPE_GRADIENT_NEXT_STAGE.json');plan['latest_native_validation']='D80_native_candidate_validation.json';plan['shape_support_status']='Explicit pre-mutation rejection of zero thickness, negative thickness, nonfinite input, ROI and refinement-box intersections; minJacobian<.2 requests remesh. Independent large13 forward remesh passed. Rebased derivative validation and optimizer continuation across remeshing are not implemented.';(D/'SHAPE_GRADIENT_NEXT_STAGE.json').write_text(json.dumps(plan,indent=2))
md=B/'ADJOINT_PLAN.md';old=md.read_text(encoding='utf-8');heading='# native FEMM 追加検証完了'
if not old.startswith(heading):md.write_text(heading+'\n\n現在の結果は deliverables/D80_native_candidate_validation.json。H17旧eval56の形状を変えない再評価を先に完了し、その後D80候補を通常のFEMM読み出しで検証した。厚さ0は物理下限0を維持したまま、未対応の位相変化として解を更新する前に拒否する。大変形は独立前進再メッシュの試験まで完了。再メッシュ後の勾配移送・最適化の自動継続は未実装。6反復は反復上限停止であり、収束最適解ではない。\n\n以下は前段階の履歴。\n\n'+old,encoding='utf-8')
readme='''# Reproducing the native validation

Use the independent project and Python3.11 environment. Original FEMM and ClassE processes and files are not dependencies to change. NGSolve6.2.2608 and pinned packages are in requirements-lock.txt. Install from official PyPI in a separate venv. FEMM4.2 must be at C:/femm42/bin/femm.exe, or adjust boundary_diagnosis.py's executable path.

```powershell
py -3.11 -m venv .venv
.venv/Scripts/python.exe -m pip install --index-url https://pypi.org/simple -r requirements-lock.txt
.venv/Scripts/python.exe -m pytest -q test_axisym.py test_boundary_diagnosis.py test_recovery.py test_shape_safety.py
.venv/Scripts/python.exe candidate_recovery.py
.venv/Scripts/python.exe candidate_quadrature.py
.venv/Scripts/python.exe run_shape_safety.py
.venv/Scripts/python.exe candidate_report.py
```

The included ROI node caches permit independent FEMM recovery without huge ANS files. Native FEMM field.npz and field.csv preserve the actual readback, not recovered fields. For fresh native solves, preserve/rename the candidate_femm result directory and run candidate_femm_study.py then candidate_refine_roi.py. A result.json skips its finished solve. Each solve launches its own hidden Below Normal CLI Lua process, never COM. Do not delete or reuse files in the original optimization tree.

NGSolve fresh remeshing is remesh_candidate.py, using the saved six-step coefficients. It also performs a refined gradient check, and uses the unchanged flat source model. Physical sampling is taken from r_mm, z_mm and weight_mm3 of inputs/D80_H25_adjoint_candidate/femm_N.csv; those CSV field columns are inherited baseline values, NOT the native candidate results. Actual candidate fields are only under candidate_femm and results/D80_H25_candidate_remesh_*.

Native RMS <100 ppm is a measured result of the finest reported solve. The5 ppm allowance is empirical for scalar RMS only, not a bound on native pointwise residuals, maximum residual, material or manufacturing uncertainty. The six-step optimizer stopped at its iteration limit; it did not converge. The FD benchmark differs only in objective gradient; both methods use adjoint constraint derivatives. Wall57.909/209.766 s includes model setup0.312/0.322 s, excludes installation, validation, native solves and artifact work. One trial each.

Zero thickness is physically allowed but its topology is unsupported and rejected before state mutation. Large13 mm test forces a fresh forward mesh; no derivative transfer or optimizer continuation across remeshing is implemented. The guards are tested cases, not a certificate for all shapes. H17 old eval56 is a separate unchanged-shape reevaluation, with its own Library ZIP and report.
'''
(B/'REPRODUCE_NATIVE.md').write_text(readme,encoding='utf-8')
images=[]
for name in ['D80_native_candidate_differences.png','D80_native_candidate_convergence.png']:
    p=D/name;Image.open(p).verify();images.append({'file':name,'pixels':Image.open(p).size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'visual_review':'actual final pixels inspected through view_image'})
(D/'native_image_validation.json').write_text(json.dumps(images,indent=2))
files=[p for p in B.glob('*.py') if p.name!='probe_ng.py']+[B/name for name in ['ADJOINT_PLAN.md','REPRODUCE_NATIVE.md','RUN_STATUS.json','requirements-lock.txt','test_results_native.txt']]+[D/'pre_native_candidate_report_archive.html']
for folder in ['candidate_femm','adjoint','inputs/D80_H25_adjoint_candidate','inputs/D80_H25_safety_large13']:
    files.extend(p for p in (B/folder).rglob('*') if p.is_file() and p.suffix in ['.json','.csv','.npz','.fem','.lua','.txt'])
for folder in (B/'results').iterdir():
    if folder.name.startswith(('D80_H25_candidate_remesh_','D80_H25_safety_large13')):files.extend(p for p in folder.iterdir() if p.suffix in ['.json','.npz','.vol','.sol'])
files.extend(p for p in D.iterdir() if p.is_file() and p.suffix!='.zip' and not any(x in p.name for x in ['receipt','metadata','integrity','archive']))
files=list(dict.fromkeys(files));names={p.relative_to(B).as_posix() for p in files};archive=D/'NGSolve_FEMM_reproducible_bundle.zip';temp=D/'native_updated_bundle.zip'
with zipfile.ZipFile(archive) as prev,zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as z:
    for info in prev.infolist():
        if info.filename not in names:z.writestr(info,prev.read(info.filename))
    for p in files:z.write(p,p.relative_to(B))
with zipfile.ZipFile(temp) as z:assert z.testzip() is None;entries=len(z.namelist())
temp.replace(archive);integrity={'bundle_bytes':archive.stat().st_size,'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'entries':entries,'images':images,'report_bytes':(D/'NGSolve_FEMM_report.html').stat().st_size};(D/'native_artifact_integrity.json').write_text(json.dumps(integrity,indent=2));print(json.dumps(integrity,indent=2))
