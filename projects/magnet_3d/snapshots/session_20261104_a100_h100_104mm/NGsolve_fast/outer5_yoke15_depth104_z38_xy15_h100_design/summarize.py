"""Build a traceable old/new physical comparison and calculation report."""
import csv,hashlib,json,math
from datetime import datetime,timezone
from pathlib import Path
P=Path(__file__).resolve().parents[1];N='opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1';R=P/'runs'/N;O=R/'output';A=P/'artifacts/h100_yoke15_roi38_20261104'
OLD=P/'runs/opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v3';AX=P/'artifacts/axis_yoke15_depth104_z38_xy15_h100_20261104_v1'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
save=lambda p,v:p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf8')
res=read(R/'results/optimization_result.json');initial=read(R/'baseline/fit_result.json');final=read(R/'results/endpoint_cold/endpoint.json');old=read(OLD/'results/endpoint_cold/endpoint.json')
checks=read(R/'independent_checks/results.json');recovery=read(A/'retrieval_receipt.json');gpu=read(O/'gpu_usage_analysis.json');geom=read(R/'validation/final_slit_geometry.json');accuracy=read(R/'validation/gpu_preflight.json')
assert checks['accepted'] and recovery['verified'] and geom['passed'] and res['iterations']<=30
for n in ('gpu_all_execution_metadata.json','numerical_guard_audit.json'):assert read(R/'validation'/n)['passed']
for rel,h in read(R/'source/protected_previous_files.json')['files'].items():assert hashlib.sha256((OLD/rel).read_bytes()).hexdigest()==h
keys=['J','mean_mT','total_RMS_ppm','residual_RMS_ppm','gradient_norm_T_m','minimum_gap_mm','nonlinear_residual']
rows=[dict(case=label,**{k:row[k] for k in keys}) for label,row in [('previous_yoke12_verified',old),('new_yoke15_initial_same_angles',initial),('new_yoke15_final_cold',final)]]
with (O/'yoke_thickness_comparison.csv').open('w',newline='',encoding='utf8') as f:
 w=csv.DictWriter(f,fieldnames=['case']+keys);w.writeheader();w.writerows(rows)
spec=read(R/'config/experiment.json');x=final['angles_rad'];margins=dict(mean_mT=final['mean_mT']-28,noncontact_gap_mm=final['minimum_gap_mm']-.5,outer_support_steel_mm=final['geometry_guard']['outer_remaining_thickness_mm']-3,minimum_angle_bound_rad=min(min(v-lo,hi-v) for v,(lo,hi) in zip(x,spec['angle_bounds_rad'])))
axis=read(AX/'method_and_source.json');timings=read(R/'study_timing.json');preflight=read(R/'validation/preflight_timing.json');pipeline=read(R/'validation/remote_pipeline_complete.json')
summary=dict(complete=True,utc=datetime.now(timezone.utc).isoformat(),run=N,source_initial=OLD.name+'/results/endpoint_cold',source_initial_evaluation='eval_0021_29adff58da76692e_linesearch',iterations=res['iterations'],maximum_iterations=30,prior_iterations=34,
 selected_evaluation=Path(res['selected']['source_folder']).name,termination=res['termination'],strict_KKT_certified=False,
 geometry_changes=read(R/'source/geometry_interpretation.json'),comparison=rows,initial_to_final_J_improvement_fraction=1-final['J']/initial['J'],initial_to_final_raw_RMS_improvement_fraction=1-final['total_RMS_ppm']/initial['total_RMS_ppm'],constraint_margins=margins,
 independent_checks=checks['discretization_comparisons'],ROI_quadrature=checks['checks']['p5']['ROI_quadrature_difference'],geometry_validation=geom,
 GPU_statistics=gpu['optimization'],GPU_logging_coverage=gpu['coverage'],initial_GPU_validation=accuracy,preflight_timing=preflight,study_timing=timings,remote_pipeline_wall_s=pipeline['wall_s'],recovery=recovery,axis_center=axis['center'],axis_accuracy_comparisons=axis['comparisons'],original_sources_preserved=True,instance_lifecycle_changed=False,manufacturability_certified=False)
save(O/'FINAL_SUMMARY.json',summary)
table='\n'.join(f"|{label}|{old[k]:.8g}|{initial[k]:.8g}|{final[k]:.8g}|" for label,k in [('目的関数J','J'),('平均磁場 mT','mean_mT'),('傾斜込みRMS ppm','total_RMS_ppm'),('傾斜除去RMS ppm','residual_RMS_ppm'),('ROI体積fit傾斜 T/m','gradient_norm_T_m'),('最小非接触間隙 mm','minimum_gap_mm')])
dt=lambda v:f'{int(v//3600)}時間{int(v%3600//60):02d}分{v%60:04.1f}秒'
timingtext='\n'.join(f"- {q['stage']}: {dt(q['wall_s'])} ({q['started_utc']} → {q['finished_utc']})" for q in preflight+timings)
angles=', '.join(f'{math.degrees(a):.8f}°' for a in x[27:])
accuracytable='\n'.join(f"|{name}|{row['differences']['relative_J']:.6g}|{row['differences']['mean_mT']:.6g}|{row['differences']['gradient_norm_T_m']:.6g}|" for name,row in checks['discretization_comparisons'].items())
md=f'''# 15 mmヨーク・ROI高さ38 mmの再最適化

採用評価: `{summary['selected_evaluation']}`。最適化{res['iterations']}反復 / 上限30。停止理由: {res['termination']['reason']}。独立磁場検証は合格しました。厳密な最適性や大域最適解は認証していません。

## 変更条件

中央ヨーク上面z=0を固定し、厚み12→15 mm（底面−12→−15 mm）。上側スリットの床は−9→−12 mmへ移し、底側の連続鋼厚3 mmを維持しました。内側磁石下の中央上面は変わりません。外側磁石の角度上限は残厚式 `15−20 sin(α)≥3 mm` から36.86989765°へ拡張し、下限7°を維持しました。旧上限は26.74368395°です。最大横幅は104 mmで、従来の近傍空気領域内に収まります。

全奥行104 mm、外側20 mm角×5個/側・間隙1 mm、内側5分割・各長19.6 mm・間隙1.5 mm。磁石100個、内側27角＋外側前後共有3角＝30変数。最下段20個の1 mm下降を継承。ROI楕円体は中心(0,0,38) mm、全径15×15×3 mmです。材質、磁化、元の内側角度範囲、平均28 mT以上、非接触間隙0.5 mm以上、数値精度は維持しました。

初期値は直前の独立検証済みv3 eval0021の30角度です。初期の外側5角は7 / 26.74368395 / 26.74368395 / 26.74368395 / 7°。旧場は使い回さず、増厚した新形状で初期場を再計算しました。

## 同一ROIでの比較

|指標|旧12 mm・採用解|新15 mm・同角度初期|新15 mm・採用cold|
|---|---:|---:|---:|
{table}

![Matched comparison](yoke_thickness_comparison.png)

目的関数は `J = detrended relative variance + 4.562227340614752e-5 × ||g||²/(1 T/m)²` です。gはROI体積上の|B|の3次元線形fitで、1 T/mはsoft目標です。raw RMSは傾斜を含み、目的関数そのものではありません。

旧12 mm採用解と新15 mm初期場は同じ30角度・同じROIで、増厚とスリット床変更の影響を分けて確認できます。新15 mm最終解には角度範囲拡大と追加探索の効果も含まれるため、改善すべてを鋼厚だけの効果とは扱いません。旧解も厳密な最適性は未認証です。

新形状で初期からのJ改善率: {100*summary['initial_to_final_J_improvement_fraction']:.4f}%。最終外側変数（端ペア、内側ペア、中央）: {angles}。全30角度とboundsは[angles.csv](angles.csv)に保存しました。

![磁場断面](field_sections.png)

![実形状](geometry_3d.png)

![スリット拡大](yoke_connection_detail.png)

## 検証と限界

新形状の初期＋外側bounds端点8組で、単一閉ソリッド、左右/前後鏡映、体積、共有接触面、非接触間隙を検証。最終候補も再確認しました。上限角では接触端とスリット床が一致するため、該当角の感度は独立再メッシュ片側差分を用い、刻み整合3%基準を維持しています。初期では変更した3外角すべてにTaylor検証を行いました。

cold、p5、外境界480→960 mm、ROI積分密度の照合に合格。残差1e−12と数値対称性1e−12の閾値は変更していません。GPU FP64、GPU組立て・resident CSR・BDDC再利用の実動作を保存メタデータから確認し、暗黙のCPU fallbackはありません。独立検証では意図的にCPU組立て＋GPU求解を使用しています。

|独立検証（coldとの比較）|J相対差|平均磁場差 mT|3D fit傾斜差 T/m|
|---|---:|---:|---:|
{accuracytable}

最終の非接触間隙余裕は{margins['noncontact_gap_mm']:.9g} mm、平均磁場下限28 mTに対する余裕は{margins['mean_mT']:.8g} mTです。外側接触部の最小鋼残厚は{final['geometry_guard']['outer_remaining_thickness_mm']:.9g} mmで、3 mm下限からの余裕は{margins['outer_support_steel_mm']:.9g} mmです。連続底部も3 mmです。加工公差、工具径、角の丸みや組立治具を含む製造性は未認証です。

## 中心軸

中心軸x=y=0、z=2〜100 mmの|B|とd|B|/dzを保存場から評価しました。ROI中心でp4: |B|={axis['center']['cold']['B_mT']:.8f} mT、局所勾配={axis['center']['cold']['direct_gradient_T_m']:.8f} T/m。これはROI体積fit傾斜とは別の量です。p4/p5と複数差分刻みで照合し、近傍2〜30 mmのピークは精度未認証として示しています。

![中心Z軸](center_axis_field_gradient.png)

## 時間と高速化

{timingtext}

診断ログ集計が旧方式の起動記録名を参照していたため、数値計算終了後に後処理だけを修復して再開しました。失敗ログと修正前のソースは保存済みで、最適化・磁場求解の再試行はありません。診断・修復の待ち時間もパイプライン全体時間に含みます。GPUログは初期場から全最適化・独立検証の終了まで連続しており、その後のCPUによる監査・図生成の修復区間は含みません。

H100計算パイプライン全体: {dt(pipeline['wall_s'])}。Deer回収・ハッシュ照合: {dt(recovery['wall_s'])}。準備開始以降の全経過はcompletion.json、各工程の範囲はJSONに記録しています。初期の求解区間では高速経路{accuracy['fast_solver_wall_s']:.3f}秒、独立CPU組立て＋GPU求解経路{accuracy['stock_solver_wall_s']:.3f}秒。同一メッシュでの求解区間の比較であり、全処理または全CPUとの比較ではありません。

GPU使用率は1秒サンプルで記録。最適化中平均{gpu['optimization']['mean_util_percent']:.2f}%、メモリ最大{gpu['optimization']['peak_memory_MiB']/1024:.3f} GiB。瞬間のdevice使用率で、正確なkernel占有時間とは異なります。

![GPU時系列](gpu_usage_timeline.png)

## 再現と保存

`config/experiment.json`に初期値とbounds、`config/geometry_template.json`に物理条件、`code/`に実行コード、`reproduction/driver_source/`に工程スクリプトを保存。手順は初期場→baseline→独立精度→感度→最適化→cold/p5/外境界→形状/実行経路監査です。新しい専用runに複製して実行し、完了runへ再実行しないでください。

旧成果のハッシュ一致を確認し、新runの原本・ログ・全保存場をDeerへ回収しました。転送SHA256は`artifacts/h100_yoke15_roi38_20261104/retrieval_receipt.json`、ファイル別ハッシュは`retrieval_manifest.json`です。サーバー停止・削除・Git操作は行っていません。
'''
(O/'CALCULATION_REPORT.md').write_text(md,encoding='utf8');print(json.dumps(dict(summary=str(O/'FINAL_SUMMARY.json'),selected=summary['selected_evaluation'],iterations=res['iterations'],comparison=rows)))
