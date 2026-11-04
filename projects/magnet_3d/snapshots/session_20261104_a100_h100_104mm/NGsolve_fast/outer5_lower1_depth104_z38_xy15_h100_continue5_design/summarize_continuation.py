"""Create comparison, constraints, timing and source records for the five-iteration continuation."""
import csv,hashlib,json
from pathlib import Path
from datetime import datetime,timezone
P=Path(__file__).resolve().parents[1];N='opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v3';R=P/'runs'/N;O=R/'output';A=P/'artifacts/h100_roi38_continue5_20261104'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def save(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False,ensure_ascii=False)+'\n',encoding='utf8')
result=read(R/'results/optimization_result.json');initial=result['initial'];final=read(R/'results/endpoint_cold/endpoint.json')
checks=read(R/'independent_checks/results.json');gpu=read(O/'gpu_usage_analysis.json');timing=read(R/'study_timing.json');recovery=read(A/'retrieval_receipt.json')
assert result['iterations']<=5 and checks['accepted'] and recovery['verified']
for name in ['gpu_all_execution_metadata.json','numerical_guard_audit.json']:
 assert read(R/'validation'/name)['passed']
assert read(R/'validation/final_slit_geometry.json')['passed']
keys=['J','mean_mT','total_RMS_ppm','residual_RMS_ppm','gradient_norm_T_m','minimum_gap_mm','nonlinear_residual']
comparison=[dict(label=label,**{k:row[k] for k in keys}) for label,row in [('previous_eval0180_initial',initial),('additional5_independent_cold',final)]]
with (O/'continuation_comparison.csv').open('w',newline='',encoding='utf8') as f:
 w=csv.DictWriter(f,fieldnames=['label']+keys);w.writeheader();w.writerows(comparison)
guards=final['geometry_guard'];bounds=read(R/'config/experiment.json')['angle_bounds_rad'];x=result['selected']['angles_rad']
margins=dict(mean_mT=final['mean_mT']-28.,noncontact_gap_mm=final['minimum_gap_mm']-.5,yoke_thickness_mm=guards['outer_remaining_thickness_mm']-3.,minimum_angle_bound_margin_rad=min(min(v-lo,hi-v) for v,(lo,hi) in zip(x,bounds)))
failed=read(P/'runs/opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v2/validation/preparation_failure_stop.json')
summary=dict(complete=True,utc=datetime.now(timezone.utc).isoformat(),run=N,prior_iterations=30,additional_iterations=result['iterations'],overall_iterations=30+result['iterations'],maximum_additional_iterations=5,
 initial_source='ROI38 same-ROI independently validated eval_0180; all30 angles unchanged at restart; fresh SLSQP history with previous objective scaling retained',
 comparison=comparison,J_improvement_fraction=1-final['J']/initial['J'],raw_RMS_improvement_fraction=1-final['total_RMS_ppm']/initial['total_RMS_ppm'],
 termination=result['termination'],strict_KKT_certified=False,selected_evaluation=Path(result['selected']['source_folder']).name,
 constraint_margins=margins,independent_checks=checks['discretization_comparisons'],ROI_quadrature=checks['checks']['p5']['ROI_quadrature_difference'],
 gpu_statistics=gpu['optimization'],gpu_sampling_coverage=gpu['attempts'],recording_gap_between_stopped_attempts=gpu['restart_interval_not_sampled'],
 stages=timing,recovery=recovery,zero_iteration_preparation_failure=failed,old_results_preserved=read(R/'validation/final_job_state.json')['old_results_preserved'],
 instance_stopped=False,manufacturability_certified=False)
save(O/'FINAL_SUMMARY.json',summary)
def duration(s):return f'{int(s//3600)}時間{int(s%3600//60):02d}分{s%60:04.1f}秒'
g=gpu['optimization'];opt=next(q for q in timing if q['stage']=='optimization');validation=next(q for q in timing if q['stage']=='independent_validation_and_ROI_plots')
md=f'''# ROI38 H100 追加5反復の記録

前回eval_0180の30角度を開始点に、同じROI（全径15×15×3 mm、中心z38 mm）、104 mm形状、材質、目的関数・重み、全物理制約と数値基準を維持しました。SLSQPの履歴は新規ですが、目的関数の尺度は前回と同一です。

追加反復：{result['iterations']} / 上限5（通算{30+result['iterations']}）。停止理由：{result['termination']['reason']}。最適性の厳密認証はしていません。

|指標|追加前|独立cold最終|
|---|---:|---:|
|J|{initial['J']:.10g}|{final['J']:.10g}|
|平均磁場 mT|{initial['mean_mT']:.8f}|{final['mean_mT']:.8f}|
|傾斜込みRMS ppm|{initial['total_RMS_ppm']:.3f}|{final['total_RMS_ppm']:.3f}|
|傾斜除去RMS ppm|{initial['residual_RMS_ppm']:.3f}|{final['residual_RMS_ppm']:.3f}|
|ROI体積fit傾斜 T/m|{initial['gradient_norm_T_m']:.8f}|{final['gradient_norm_T_m']:.8f}|
|最小隙間 mm|{initial['minimum_gap_mm']:.9f}|{final['minimum_gap_mm']:.9f}|

複合目的関数Jは{100*(1-final['J']/initial['J']):.3f}%低下しました。一方、傾斜込みraw RMSは{100*(final['total_RMS_ppm']/initial['total_RMS_ppm']-1):.3f}%増加しています。傾斜除去RMSの改善と傾斜の増加が併存しており、全ての均一性指標が改善した結果ではありません。目的関数や重みは変更していません。

最適化本体：{duration(opt['wall_s'])}。最終独立検証とROI図：{duration(validation['wall_s'])}。Deerへの回収・照合：{duration(recovery['wall_s'])}。

GPUは1秒ごとの実測サンプルです。最適化中の平均使用率{g['mean_util_percent']:.2f}%、最大{g['max_util_percent']:.0f}%、メモリ最大{g['peak_memory_MiB']/1024:.3f} GiB。連続的なカーネル占有率や正確なGPU稼働時間を意味しません。計算工程と境界角の追加求解を分けた時系列グラフを同梱しました。

![GPU使用率と工程](gpu_usage_timeline.png)

v2は再開用worker_code_manifest.jsonのコピー漏れで0反復停止。そのログと1秒記録は保全し、不要な再検証だけを停止しました。修正したv3で実行しました。最初のログ出力文字列の構文誤りも計算開始前に検出・修正済みです。数値コードの変更・精度緩和はありません。失敗runと成功runの間はジョブを止めた準備期間で、GPU未計測区間としてグラフに明示しています。

最小隙間の制約余裕は{margins['noncontact_gap_mm']:.9f} mm。製造公差・工具径・加工性は未認証です。cold / p5 / 外境界 / ROI積分の照合結果、残差、GPU経路と対称性ガードの検査はFINAL_SUMMARY.jsonとvalidation配下に保存しました。インスタンスの停止操作はしていません。

再現用コードはcodeおよびreproduction/driver_source、初期値と設定はconfig/experiment.json、開始点と継承検証の根拠はsource、1秒原記録はlogs/gpu_full_period.jsonl、CSVはgpu_usage_full_period.csvです。初期場は同一条件で独立検証済みの前回保存場を再利用しました。既存成果は変更していません。
'''
(O/'CONTINUATION_REPORT.md').write_text(md,encoding='utf8')
print(json.dumps({k:v for k,v in summary.items() if k not in ('gpu_sampling_coverage','stages','zero_iteration_preparation_failure')},ensure_ascii=True))
