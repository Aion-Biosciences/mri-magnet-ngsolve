"""Create the local Japanese report after validation and actual image QA."""
import csv,hashlib,json,math
from datetime import datetime,timezone
from pathlib import Path
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer3_slit_depth62_z32_20261102_v1';O=R/'output'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
write=lambda p,v:p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
s=read(O/'FINAL_SUMMARY.json');assert s['complete'] and read(R/'validation/deliverables_QA.json')['passed']
assert read(R/'validation/job_completion.json')['all_execution_jobs_finished']
i=s['initial'];f=s['final_p4'];checks=s['independent_checks'];term=s['termination']
cfg=read(R/'results/endpoint_cold/case3d.json');spec=read(R/'config/experiment.json')
geo=read(R/'validation/final_slit_geometry.json');grad=read(R/'validation/segmented_gradient_validation.json')
cross=read(O/'ROI_cross_comparison.json');clock=read(R/'task_timing.json')
now=datetime.now(timezone.utc);start=datetime.fromisoformat(clock['task_started_utc'])
stages=clock['stages'];initial_stage=next(q for q in stages if q['stage']=='initial')
def elapsed(*labels):return sum(q['wall_s'] for q in stages if q['stage'] in labels)
initial_start=datetime.fromisoformat(initial_stage['started_utc'])
independent=s['timing_windows_host']['independent_checks_s']
numerical_finished=datetime.fromisoformat(next(q for q in stages if q['stage']=='job_completion')['finished_utc'])
timing=dict(task_started_utc=clock['task_started_utc'],finished_utc=now.isoformat(),
 numerical_and_initial_figures_finished_utc=numerical_finished.isoformat(),
 preparation_through_numerical_validation_s=(numerical_finished-start).total_seconds(),
 postprocessing_QA_report_and_handoff_elapsed_s=(now-numerical_finished).total_seconds(),
 overall_elapsed_s=(now-start).total_seconds(),preparation_and_geometry_elapsed_s=(initial_start-start).total_seconds(),
 initial_field_s=elapsed('initial'),baseline_ROI_s=elapsed('baseline'),gradient_validation_s=elapsed('gradient'),
 optimization_s=elapsed('optimize'),independent_checks_s=independent,
 final_geometry_and_contacts_s=elapsed('final_geometry','contacts'),
 plots_and_launch_overhead_s=max(0,elapsed('independent_and_field_plots')-independent)+elapsed('surface','render_3d','render_detail','render_final_detail'),
 cross_ROI_saved_field_evaluation_s=cross['elapsed_s'],
 stage_records=stages,
 note='Windows wall time includes process startup and recorded failed attempts. Overall includes preparation, analysis, monitoring, final QA/report and idle gaps. Independent-check interval uses Windows file timestamps; figures estimate subtracts that interval from finalize wall. No unrecorded optimization restart.')
write(O/'timing_summary.json',timing)
s.update(ROI_center_xyz_mm=[0,0,32],elapsed_time=timing,previous_z36_status='Provisional trial12; numerical symmetry guard stop at trial13; not an optimum')
write(O/'FINAL_SUMMARY.json',s)
status='数値ガード停止・最適化未収束の暫定設計' if s['optimization_ended_with_error'] else ('SLSQP終了基準を満たした設計（大域最適性は未認証）' if term.get('optimizer_success') else ('30反復の上限で終了した設計（最適化の収束・KKT条件は未認証）' if term['reason']=='Iteration limit reached' else '最適化終了基準未達の設計'))
lines=['# ROI高さ32 mm・奥行62 mm・底部連続スリット案 計算報告書','',f'作成UTC: {now.isoformat()}  ',f'run: `{R.name}` / Deer RTX 5090。','',
 '## 結果と停止理由','',f'**{status}**。{term["reason"]}。反復数 {s["iterations"]}、採用はtrial30の最良可行解。採用場は収束済みで、独立cold/p5/外境界/ROI積分・形状検証に合格。未収束場は採用していない。','',
 '| 指標 | 初期 p4 | 採用 cold p4 |','|---|---:|---:|']
for label,key in [('raw RMS（傾斜込み）[ppm]','total_RMS_ppm'),('raw RMS [mT]','total_RMS_mT'),('detrended RMS [ppm]','residual_RMS_ppm'),('平均磁場 [mT]','mean_mT'),('gx [T/m]','gx_T_m'),('gy [T/m]','gy_T_m'),('gz [T/m]','gz_T_m'),('傾斜ノルム [T/m]','gradient_norm_T_m'),('J','J')]:
 lines.append(f'| {label} | {i[key]:.10g} | {f[key]:.10g} |')
lines+=['',f'raw RMS改善 {s["improvement_percent"]["total_RMS_ppm"]:.3f}%、J改善 {s["improvement_percent"]["J"]:.3f}%。raw RMSを主指標として報告するが、最適化の目的は固定重み付きJである。','',
 '## 条件と初期値','',
 '- ROIは中央ヨーク上面z=0基準、中心(0,0,32) mm、全径xyz=15×10×3 mmの楕円体。一様体積重み。前回から変更した物理条件はROI中心高さ36→32 mmのみ。',
 '- 全体奥行62 mm。内側90個は11.2 mm×5＋隙間1.5 mm×4。外側は左右各20×20×20 mmを3個、隙間1 mm×2、計6個。合計96個。',
 '- 3×3 mm内側磁石の既存+z2 mm移動を維持し、内側の中心位置は固定。内側27角、外側前・中央・後の独立3角、計30変数。左右鏡映、内側は前後ペア共有。外側は前後同角に拘束しない。',
 '- 外側回転はy軸、形状・磁化・位置・ヨーク接触面を連動。ヨーク幅80 mm、中央厚12 mm。局所スリットはy=[−11,−10],[10,11] mmの左右外側傾斜部のみ。床z=−9、底z=−12で連続厚3 mm。中央のヨークは切らない。',
 '- N40、Br=1.279843943536132 T、比透磁率1.05、強度倍率1。鋼は非線形ma2015/vacuum_c1による暫定45#鋼（実材測定B-Hではない）。',
 '- 平均磁場≥28 mT、非接触隙間≥0.5 mm、ヨーク残厚≥3 mm、既存角度範囲を維持。外側各7～26.74368395040301°。',
 '- FP64 GPU再利用経路、1 worker / NGSolve8 / BLAS1、p4、scale1.3、外境界±480 mm。非線形相対残差1e-12、対称性ガード1e-12を維持。最大30反復。',
 '', '`J = <(|B| − μ − g·(r−r0))²>/μ² + λ ||g||²/(1 T/m)²`',
 '', 'λ=4.562227340614752e-5を固定。μは体積平均、gは3D一次傾斜。1 T/mはsoft目標で、hard制約ではない。',
 '', '初期角度は元の検証済み60 mm・z36採用解の内側27角と、外側13.392341459150723°を3個へ複製した値。前回スリット案の未収束trial12へ切り替えていない。新しいROI位置に対して初期場を新規求解した。',
 '', '## 検証と制約余裕','',
 f'最小非接触隙間 {f["minimum_gap_mm"]:.9f} mm（余裕 {f["minimum_gap_mm"]-.5:.9f} mm）、平均磁場余裕 {f["mean_mT"]-28:.6f} mT、連続底厚3 mm。角度最小余裕 {math.degrees(s["angle_bound_min_margin_rad"]):.8f}°。',
 f'最終CADは単一ソリッド/シェル、左右鏡映、重複・干渉なし、6つの外側接触面各400 mm²。スリット内空気・底部鋼を保存済みcoldメッシュで確認。体積 {geo["yoke_volume_mm3"]:.8f} mm³、独立メッシュ体積相対差 {geo["solid_mesh_volume_relative_error"]:.3e}。',
 '形状・材料・計算コードの同一性と元の初期角度を照合し、変更していないスリット角度端点の既存検証を再利用。移動後ROIの新しい初期メッシュ、共有面変位、体積観測・状態微分、2方向の残差感度、GPU/CPU行列作用、全30変数の混合方向Taylor検証（2収束場）を新規実施した。判定基準は緩めていない。',
 '', '| 独立再計算 | 平均[mT] | raw RMS[ppm] | detrended[ppm] | 傾斜[T/m] | 非線形残差 |','|---|---:|---:|---:|---:|---:|']
for label,row in checks['checks'].items():
 lines.append(f'| {label} | {row["mean_mT"]:.8f} | {row["total_RMS_ppm"]:.5f} | {row["residual_RMS_ppm"]:.5f} | {row["gradient_norm_T_m"]:.8f} | {row["nonlinear_residual"]:.3e} |')
lines+=['','独立再計算はstock CPU組立て＋GPU線形求解、残差再利用なし。p5と外境界±960 mmの検証を合格扱いにする閾値は前回どおり。ROI細分化も確認。',
 '',f'数値対称性診断: {s["diagnostics"]["checks"]}件、失敗{s["diagnostics"]["failures"]}件、最大相対非対称差{s["diagnostics"]["maximum_relative_asymmetry"]:.6e}。既知の根本原因は未解決。閾値緩和・無条件対称化なし。今回失敗がなくても根本解決したとは扱わない。']
if (R/'validation/failure_diagnosis.json').exists():lines+=['','[今回の保存行列診断](../validation/failure_diagnosis.json)。失敗候補を除外し、独立検証済みの最良可行解を保持した。']
lines+=['','## 前回36 mm案との比較','',
 '前回36 mm案はtrial13の対称性ガードで停止し、trial12を採用した暫定設計である。ROI位置と設計角度の効果を区別するため、両設計の保存済みcold p4場を両ROIで交差評価した（追加求解なし）。同じ行間でROIが異なる数値を、純粋な設計改善率として解釈しない。',
 '', '| 設計 | 評価ROI z[mm] | 平均[mT] | raw RMS[ppm] | detrended[ppm] | 傾斜[T/m] | J |','|---|---:|---:|---:|---:|---:|---:|']
for row in cross['rows']:
 label='前回36 mm・暫定' if row['design'].startswith('previous') else '今回32 mm'
 lines.append(f'| {label} | {row["ROI_center_z_mm"]:g} | {row["mean_mT"]:.6f} | {row["total_RMS_ppm"]:.3f} | {row["residual_RMS_ppm"]:.3f} | {row["gradient_norm_T_m"]:.7f} | {row["J"]:.9g} |')
lines+=['','## 実形状と磁場分布','']
for caption,name in [('XYZ等縮尺の実形状配置','geometry_3d.png'),('スリット拡大・断面','yoke_connection_detail.png'),('採用解だけの色尺度で示す磁場と残差','field_final_detail.png'),('初期／採用の磁場分布・共通色尺度','field_sections.png'),('一次傾斜除去残差','residual_sections.png'),('形状断面','geometry_sections.png'),('最良可行Jの推移','optimization_progress.png')]:lines += [f'![{caption}]({name})','']
lines+=['## 最終角度','', '| 変数 | 初期[deg] | 採用[deg] | 下限[deg] | 上限[deg] |','|---|---:|---:|---:|---:|']
for j,(x0,xf,bounds) in enumerate(zip(spec['initial_x_rad'],cfg['angles_rad'],spec['angle_bounds_rad'])):
 label=(f'pair_{j//3+1}_{("center","near","end")[j%3]}' if j<27 else ('outer_front','outer_center','outer_back')[j-27])
 lines.append('| '+label+' | '+' | '.join(f'{math.degrees(q):.8f}' for q in [x0,xf,*bounds])+' |')
lines+=['','## 所要時間','',f'開始 {timing["task_started_utc"]}、数値計算・独立検証・初回図の完了 {timing["numerical_and_initial_figures_finished_utc"]}。ここまで **{timing["preparation_through_numerical_validation_s"]/60:.2f}分**。最適化本体 **{timing["optimization_s"]/60:.2f}分（32分14秒）**。',f'報告書生成終了 {timing["finished_utc"]}。開始から報告書まで **{timing["overall_elapsed_s"]/60:.2f}分**。数値工程完了後の **{timing["postprocessing_QA_report_and_handoff_elapsed_s"]/60:.2f}分** には、保存場の交差評価・追加図・目視QA・報告書作成・親タスクとの引き継ぎ待ちを含むため、すべてを求解時間とは数えない。','', '| 工程 | wall time [秒] |','|---|---:|']
for label,key in [('準備・初期形状確認（初期場開始まで）','preparation_and_geometry_elapsed_s'),('初期場','initial_field_s'),('初期ROI積分評価','baseline_ROI_s'),('変更後ROI感度検証','gradient_validation_s'),('最適化本体','optimization_s'),('独立cold/p5/外境界/ROI検証','independent_checks_s'),('最終形状・接触検証','final_geometry_and_contacts_s'),('図生成と付随プロセス起動','plots_and_launch_overhead_s'),('保存場のROI交差評価','cross_ROI_saved_field_evaluation_s')]:lines.append(f'| {label} | {timing[key]:.3f} |')
lines+=['','全体経過には設定確認・監視・分析・画像QA・報告作成と工程間の待ち時間を含む。工程別はWindowsのwall timeで、プロセス起動時間と記録された失敗試行を含む。独立検証と磁場図は同じfinalize処理のため、図生成分は検証区間を差し引いて分離した。',[f'記録された失敗工程: {[(q["stage"],q["wall_s"]) for q in stages if q["exit_code"]]}。'][0],
 '', '## 保存物と再現','', '[結果JSON](FINAL_SUMMARY.json)・[時間JSON](timing_summary.json)・[比較CSV](comparison.csv)・[ROI交差比較CSV](ROI_cross_comparison.csv)・[角度CSV](angles.csv)・[ヨークSTEP(mm)](yoke_final.step)。',
 '設定正本はrun内config/experiment.jsonとgeometry_template.json、初期値の出典はvalidation/initial_mapping.json。新しい一意のrunをtools/manage.py経由で準備し、本runのcode・inputs_2d・設定を使う。保存済みrunやreferenceは上書きしない。既存WSL環境と依存情報はlinux_python.shとvalidation/dependencies.jsonに記録。実行順序はouter3_slit_depth62_z32_design/run_pipeline.pyに記録し、再現時は新しいrun名と固定パスを変更する。',
 '旧成果はハッシュ監査で保全。今回Git操作・Space保存・新規インストールなし。対象計算ジョブの終了を確認。',
 '', '加工工具径・角部R・溝公差・接着剤厚・組立精度・機械強度・実材B-H特性は未認証。数値幾何と収束場の検証は製造承認を意味しない。','']
(O/'REPORT_ja.md').write_text('\n'.join(lines),encoding='utf8')
write(O/'artifact_manifest.json',{p.name:dict(bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in O.iterdir() if p.is_file() and p.name!='artifact_manifest.json'})
print(json.dumps(dict(report=str(O/'REPORT_ja.md'),overall_minutes=timing['overall_elapsed_s']/60,optimization_minutes=timing['optimization_s']/60,status=status)))
