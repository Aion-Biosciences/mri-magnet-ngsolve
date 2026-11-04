"""Seal verified local results only after actual visual QA and job-exit confirmation."""
import hashlib,json
from datetime import datetime,timezone
from pathlib import Path
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent
R=P/'runs/opt_outer5_lower1_depth104_z36_a100_20261103_v2';O=R/'output'
A=P/'artifacts/lambda104_z36_20261103_continuation';AX=P/'artifacts/axis_depth104_z36_a100_20261103_v2'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024**2),b''):h.update(b)
 return h.hexdigest()
assert not (R/'completion.json').exists(),'Do not overwrite a sealed completion record'
retrieval=read(A/'retrieval_receipt.json');assert retrieval['verified']
checks=read(R/'independent_checks/results.json');assert checks['accepted']
for name in ('final_slit_geometry','a100_all_execution_metadata','initial_gradient_validation'):
 assert read(R/'validation'/(name+'.json'))['passed'],name
qa=read(R/'validation/artifact_QA.json');assert qa['passed']
for q in qa['files']:
 p=(P/q['path']).resolve();assert p.is_relative_to(P)
 assert sha(p)==q['sha256']
pdfqa=read(R/'validation/PDF_QA.json');assert pdfqa['passed']
assert pdfqa['pages_reviewed']==pdfqa['page_count'] and pdfqa['page_count']>0
pdf=O/'pdf/magnet_optimization_depth104_ROI36_A100_report.pdf'
assert sha(pdf)==pdfqa['pdf_sha256']
remote=read(A/'final_job_state.json');assert remote['this_task_jobs_exited']
prep=read(R/'source/preparation_manifest.json')
for rel,expected in prep['protected_source_hashes'].items():assert sha(P/'runs'/prep['source_run']/rel)==expected
result=read(R/'results/optimization_result.json');termination_audit=read(R/'validation/termination_audit.json');major_count=termination_audit['major_iterations'];term=termination_audit['termination'];initial=read(R/'baseline/fit_result.json');final=checks['checks']['cold']
timing=read(O/'timing_summary.json');perf=read(O/'performance_summary.json');guard=read(R/'validation/numerical_guard_audit.json')
assert guard['passed'] and guard['production_failures']==0 and guard['threshold']==1e-12
geom=read(R/'validation/final_slit_geometry.json');axis=read(AX/'axis_evaluation.json')
now=datetime.now(timezone.utc);login=datetime.fromisoformat(read(A/'connection_result.json')['utc'])
manifest=read(R/'retrieval_manifest.json');omitted=manifest['remote_preserved_omitted_raw']
summary=dict(run=R.name,completed_utc=now.isoformat(),termination=term,major_iterations=major_count,
 selected_candidate=Path(result['selected']['source_folder']).name,initial=initial,final_independent_cold=final,
 independent_checks_accepted=True,numerical_guard=guard,geometry=geom,axis_ROI_center=axis['datasets']['cold']['center'],
 optimization_wall_s=timing['optimization_wall_s'],overall_wall_s_from_verified_login=(now-login).total_seconds(),
 overall_scope=timing['overall_scope'],performance=perf,verified_retrieval=retrieval,
 remote_intermediate_raw_not_retrieved=dict(count=len(omitted),bytes=sum(q['size'] for q in omitted),manifest='retrieval_manifest.json',remote_files_not_deleted=True),
 source_results_unchanged=True,visual_QA_passed=True,PDF_pages=pdfqa['page_count'],this_task_jobs_exited=True,
 instance_state='Not stopped or deleted by this task; lifecycle was not requested.',strict_KKT_certified=False)
summary.update(continuation_phase=2,prior_major_iterations=30,overall_major_iterations=30+major_count,
 initial_field_and_gradient_reused=True,termination_count_audit=termination_audit,continuation_validation=read(R/'validation/continuation_invariants.json'))
(O/'FINAL_SUMMARY.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
hours=summary['overall_wall_s_from_verified_login']/3600
text=f'''# 104 mm・ROI高さ36 mmの計算結果

採用候補: `{summary['selected_candidate']}`。追加主反復 {major_count} 回、前回30回と合わせ通算 {30+major_count} 回。終了理由: {term['reason']}。
厳密な最適性/KKT認証は行っていません。独立検証に合格した可行設計候補です。

|指標（同じROI36・p4）|初期|採用cold|
|---|---:|---:|
|傾斜込みraw RMS [ppm]|{initial['total_RMS_ppm']:.3f}|{final['total_RMS_ppm']:.3f}|
|傾斜除去RMS [ppm]|{initial['residual_RMS_ppm']:.3f}|{final['residual_RMS_ppm']:.3f}|
|平均磁場 [mT]|{initial['mean_mT']:.6f}|{final['mean_mT']:.6f}|
|ROI体積fitの3D傾斜 [T/m]|{initial['gradient_norm_T_m']:.6f}|{final['gradient_norm_T_m']:.6f}|
|目的関数J|{initial['J']:.9g}|{final['J']:.9g}|

最小非接触間隙 {geom['minimum_all_noncontact_gap_mm']:.9f} mm。連続底部3 mm。cold非線形残差 {final['nonlinear_residual']:.3e}。
cold/p5/外境界/ROI積分と最終幾何を検証。数値対称性の記録 {guard['production_checks']} 件、失敗 {guard['production_failures']} 件、最大相対差 {guard['max_relative_asymmetry']:.3e}。1e-12基準は維持しています。

追加最適化本体 {timing['optimization_wall_s']/60:.2f} 分。今回の確認済み再接続から継続準備・同一点/コードの再利用検証・最適化・独立検証・回収・図とPDFのQAまで約 {hours:.2f} 時間。前回の環境構築や計算時間は除外。内訳は `output/timing_summary.json` と各ログ。これはGPUカーネル時間ではありません。

主成果物は `output/pdf/magnet_optimization_depth104_ROI36_A100_report.pdf`、`output/geometry_3d.png`、`output/global_field_streamlines_v2.png`、`output/field_sections.png`、`output/angles.csv`、`output/initial_final_comparison.csv`。
中心軸図と全成分CSVは `artifacts/axis_depth104_z36_a100_20261103_v2/`。局所 d|B|/dz はROI体積fit傾斜とは異なります。近傍2〜30 mmの次数依存に注意してください。

主要保存場・コード・設定・ログはDeerにハッシュ照合して回収済み。未回収の大きな中間原本は {len(omitted)} ファイル、合計 {sum(q['size'] for q in omitted)} bytesで、パスとSHA256を `retrieval_manifest.json` に保持しています。サーバー側の原本は削除していません。
今回の計算ジョブ終了を確認済み。インスタンスの停止・削除、Git push、Space保存は行っていません。

数値幾何は成立していますが、0.5 mm制約からの余裕は製造公差を保証しません。材質実測、磁化/組立誤差、加工工具径、機械強度は別途検証が必要です。前回ROI40とのRMSの単純順位付けは評価領域が異なるため行いません。
'''
(O/'FINAL_SUMMARY.md').write_text(text,encoding='utf8')
files=[]
for root in (R,D,AX):
 for p in sorted(root.rglob('*')):
  if not p.is_file() or any(q in ('cache','__pycache__','tmp') for q in p.relative_to(root).parts):continue
  if p.name in ('completion.json','local_delivery_manifest.json'):continue
  files.append(dict(path=p.relative_to(P).as_posix(),bytes=p.stat().st_size,sha256=sha(p)))
(R/'local_delivery_manifest.json').write_text(json.dumps(dict(created_utc=now.isoformat(),files=files,count=len(files)),indent=2)+'\n')
(R/'completion.json').write_text(json.dumps(dict(complete=True,utc=now.isoformat(),adopted_candidate=summary['selected_candidate'],termination=term,numerics_verified=True,locally_recovered=True,visual_QA_passed=True,PDF_pages=pdfqa['page_count'],this_task_jobs_exited=True,instance_lifecycle_changed=False),indent=2)+'\n')
print(json.dumps(dict(complete=True,run=R.name,PDF=str(pdf),pages=pdfqa['page_count'],selected=summary['selected_candidate'],optimization_wall_s=timing['optimization_wall_s'],overall_wall_s=summary['overall_wall_s_from_verified_login'])))
