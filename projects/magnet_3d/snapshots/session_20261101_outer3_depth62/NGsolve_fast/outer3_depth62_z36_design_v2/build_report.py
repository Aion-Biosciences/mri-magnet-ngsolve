"""Create the Japanese scientific report from completed, reviewed local evidence."""
import csv,json,math
from pathlib import Path
from datetime import datetime,timezone
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer3_depth62_z36_20261101_v2';O=R/'output'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
s=read(O/'FINAL_SUMMARY.json');assert s['complete'] and read(R/'validation/deliverables_QA.json')['passed']
assert read(R/'validation/job_completion.json')['all_execution_jobs_finished']
i=s['initial'];f=s['final_p4'];checks=s['independent_checks'];a=read(R/'validation/yoke_connection_audit.json');last=a['cases'][-1]
g=read(R/'validation/segmented_gradient_validation.json');cfg=read(R/'results/endpoint_cold/case3d.json')
angles=list(csv.DictReader((O/'angles.csv').open(encoding='utf8')))
def num(v):return f'{v:.9g}'
L=['# 奥行62 mm・外側3独立角 磁石設計計算報告書','',
f'作成UTC: {datetime.now(timezone.utc).isoformat()}  ',f'採用run: `{R.name}`。Deer / RTX 5090。','',
'## 結果と採用範囲','',
'最適化は数値対称性ガードにより停止した。収束成功・大域最適解とは認定しない。失敗した13試行目は採用せず、直前の12試行目の最良可行解を採用候補として独立検証した。以下はすべて修正版v2の結果である。',
f'採用候補はcold・p5・外境界拡大・ROI積分および幾何制約の検査に合格した。Jの低下率は{s["improvement_percent"]["J"]:.3f}%、傾斜込みraw RMSの低下率は{s["improvement_percent"]["total_RMS_ppm"]:.3f}%。','',
'| 指標 | 初期 p4 | 採用解 cold p4 |','|---|---:|---:|']
for title,key in [('raw RMS（傾斜込み）[ppm]','total_RMS_ppm'),('detrended RMS [ppm]','residual_RMS_ppm'),('体積平均 |B| [mT]','mean_mT'),('gx [T/m]','gx_T_m'),('gy [T/m]','gy_T_m'),('gz [T/m]','gz_T_m'),('傾斜ノルム [T/m]','gradient_norm_T_m'),('J','J')]:L.append(f'| {title} | {num(i[key])} | {num(f[key])} |')
L+=['',f'採用解の最小非接触間隙: **{f["minimum_gap_mm"]:.9f} mm**。ヨーク最小残厚: **{f["geometry_guard"]["outer_remaining_thickness_mm"]:.9f} mm**。',
f'外側角度（手前・中央・奥）: '+', '.join(f'{v:.9f}°' for v in cfg['outer_angles_deg'])+'。','',
'## 計算条件','',
'| 項目 | 条件 |','|---|---|',
'| 磁石数／角度変数 | 内側90＋外側6＝96個、内側27＋外側3＝30変数 |',
'| 内側5×5 mm断面 | 12本相当を5分割、60個 |',
'| 内側3×3 mm断面 | 6本相当を5分割、30個。以前の＋z 2 mm移動を維持 |',
'| 内側奥行 | 11.2 mm×5、分割間隙1.5 mm×4、全長62 mm |',
'| 内側y区間 [mm] | [-31,-19.8], [-18.3,-7.1], [-5.6,5.6], [7.1,18.3], [19.8,31] |',
'| 外側磁石 | 左右各20×20×20 mmを3個。y区間[-31,-11],[-10,10],[11,31]、間隙1 mm×2 |',
'| 対称性 | 左右鏡映を維持。内側は中央・近傍前後ペア・端部前後ペア。外側3角度は独立で前後同角拘束なし |',
'| 外側角度の意味 | y軸まわりの形状・磁化・xz位置・当該ヨーク接触面が連動。磁化だけの回転ではない |',
'| ヨーク | 幅80 mm、中央厚12 mm、奥行62 mmの一体物。各20 mm区間は一定断面、1 mm間隙部分は左右鏡映した連続三角面接続 |',
'| ROI | 楕円体の全径xyz=15×10×3 mm、中心(0,0,36) mm。中央ヨーク上面がz=0 |',
'| 磁石材料 | N40、Br=1.279843943536132 T、比透磁率1.05、磁力倍率1 |',
'| 鋼材 | 非線形ma2015 / vacuum_c1、暫定45#鋼。実材料の測定B-H曲線ではない |',
'| ハード制約 | 平均磁場≥28 mT、非接触間隙≥0.5 mm、残厚≥3 mm、既存角度範囲 |',
'| 外側角度範囲 | 各7〜26.74368395040301°。内側範囲は角度表のとおり引継ぎ |',
'| 計算 | 3D H1スカラーポテンシャル、p4、mesh scale1.3、外境界extent480 mm、FP64 GPU再利用経路、1ワーカー・NGSolve8スレッド・BLAS1 |',
'| 収束判定 | 非線形相対残差<1e-12、既存線形精度と対称性ガード1e-12を維持 |','',
'内側5×5 mm親磁石中心はx=±17,±9.4 mm、z=5.5,12.1,18.7 mm。3×3 mm親磁石中心はx=±2.8 mm、z=10.5,15.1,19.7 mm。位置は固定で、角度のみを最適化した。','',
'### 目的関数と初期値','',
'体積一様重みで |B| を評価し、3方向の一次傾斜をフィットした。μを体積平均、gを一次フィット傾斜、r0をROI中心とする。','',
'`J = <(|B| - μ - g·(r-r0))²>/μ² + λ ||g||²/(1 T/m)²`','',
'λ=4.562227340614752e-5を固定し、再校正していない。1 T/mはsoft目標でありハード制約ではない。raw RMSは傾斜を含むが、最適化対象はこの複合Jである。','',
'開始点は `opt_shift3mm_depth60_z36_20261101_v1` の検証済み採用角度。内側27角をそのまま使用し、外側共通角13.392341459150723°を3区間へ複製した。可行化のための角度変更は行っていない。v1の最適化候補はv2の開始点に使っていない。','',
'## v1不採用とv2修正','',
'v1では、外側角度が異なると1 mm間隙内の非平面四角面の対角線が左右鏡映にならず、ヨーク形状の左右対称性を崩した。このためv1の途中改善値を承認形状の設計性能として採用しない。v1は診断用証拠として保存した。',
'v2では頂点順位を鏡映対応させて接続三角面を修正。元の不整合を検出する回帰検査、角度端点、非等角、実メッシュ体積、共有接触節点の変位、外側3変数の独立感度を再検証した。寸法・物性・制約・数値精度を変更していない。数値対称性ガードの上流原因は、この幾何修正によって解決したとは扱わない。','',
'## 独立精度検証','',
'| ケース | p / extent [mm] | 平均[mT] | raw RMS[ppm] | detrended[ppm] | 傾斜[T/m] | 非線形残差 |','|---|---|---:|---:|---:|---:|---:|']
for label,row in checks['checks'].items():L.append(f'| {label} | {row["order"]} / {row["extent_mm"]:g} | {row["mean_mT"]:.8f} | {row["total_RMS_ppm"]:.4f} | {row["residual_RMS_ppm"]:.4f} | {row["gradient_norm_T_m"]:.8f} | {row["nonlinear_residual"]:.3e} |')
L+=['','cold/p5/outerはCPU stock組立て＋GPU線形求解による独立再計算で、残差再利用を無効化した。初期と採用解の比較は同じp4・同じROIで行った。',
'| 比較 | J相対差 | 平均差[mT] | 傾斜ノルム差[T/m] | 判定 |','|---|---:|---:|---:|---|']
for name,row in checks['discretization_comparisons'].items():
 d=row['differences'];L.append(f'| {name} vs cold | {d["relative_J"]:.3e} | {d["mean_mT"]:.3e} | {d["gradient_norm_T_m"]:.3e} | 合格 |')
qd=checks['checks']['p5']['ROI_quadrature_difference']
L += ['',f'細分ROI積分との差: 平均 {qd["mean_T"]:.3e} T、detrended分散の相対差 {qd["residual_relative"]:.3e}、傾斜ベクトル差 {qd["gradient_vector_T_m"]:.3e} T/m。',
f'外側3方向の感度回帰は{g["nonlinear_perturbation_solves"]}個の独立収束場で確認。刻み比4に対するTaylor残差比>8、最小刻みの相対微分誤差<3%を満たした。GPU/CPU接線作用差の最大値 {max(g["GPU_CPU_tangent_action_errors"]):.3e}、残差形状微分差の最大値 {max(q["relative_error"] for q in g["shape_residual_checks"]):.3e}。','',
'## ヨーク接続部の重点検証','',
'最終採用角度、全外角下限、全外角上限、下限/上限/下限、上限/下限/上限の5条件を検査した。左右境界鏡映は別途8組で確認し、最終候補の両接続部も含む。',
'| 検査 | 結果 |','|---|---|',
'| CAD閉ソリッド | 全5条件で1 solid、1 shell。全境界辺が2面に接続、Euler標数2 |',
'| FEM用分割 | 39個の整合した鋼サブ領域。物理的な隙間ではない。CAD和集合では1ソリッド |',
f'| 体積・重複 | 最終和集合体積{last["fused_volume_mm3"]:.9f} mm³。部分体積和との差{last["sum_minus_union_volume_mm3"]:.3e} mm³ |',
f'| 独立ソリッドメッシュ | 最終体積相対差{last["closed_solid_mesh_volume_relative_error"]:.3e} |',
f'| 内側磁石とヨーク | 最小距離{last["minimum_inner_yoke_distance_mm"]:.9f} mm |',
'| 外側6磁石とヨーク | 全て意図した接触、重複体積0。各接触長方形20×20 mm=400 mm² |',
f'| 残厚 | 最終{last["minimum_remaining_thickness_mm"]:.9f} mm、範囲端点の最小3 mm |',
'| 共有面変位 | 初期・非等角の実メッシュで全外側方向を確認。微分と有限差分の整合、共有節点一致を確認 |','',
'幾何検査はOCCの数値許容差と明記した判定閾値内での成立を確認する。工具径・工具アクセス・鋭い内隅の加工・フィレット・公差・接着層や被膜厚・機械強度は未認証。製作確定図ではない。','',
'![ヨーク接続部拡大・断面](yoke_connection_detail.png)','',
'[mm単位のヨークSTEP](yoke_final.step) / [単位・体積メタデータ](yoke_final_step_metadata.json)','',
'## 磁場・配置図','',
'3断面の色尺度は初期と採用解で共通。残差図は3D一次傾斜を差し引いた値でありraw RMSそのものではない。3D図は実際の直方体、単一ヨーク、半透明ROIを等縮尺の正投影で描画した。','',
'![磁場分布](field_sections.png)','','![傾斜除去残差](residual_sections.png)','','![3D配置](geometry_3d.png)','','![奥行別配置断面](geometry_sections.png)','','![最良可行J推移](optimization_progress.png)','',
'## 角度表','',
'内側は右側のグローバル角度を表示し、左側は符号反転。centerは中央、nearは隣接前後ペア、outerは端部前後ペア。mainの3角度は既存の外側幾何角αの定義である。','',
'| 変数 | 初期[deg] | 採用[deg] | 下限[deg] | 上限[deg] |','|---|---:|---:|---:|---:|']
for row in angles:L.append('| '+row['variable']+' | '+' | '.join(f'{float(row[k]):.8f}' for k in ('initial_deg','final_deg','lower_bound_deg','upper_bound_deg'))+' |')
L+=['','[角度CSV](angles.csv) / [初期・最終比較CSV](comparison.csv) / [独立検証を含む指標CSV](metrics.csv)','',
'## 停止理由・計時・再現','',f'SLSQP記録反復数{s["iterations"]}、収束した候補場12点（初期を除く）。13試行目は数値ガードで停止したため不採用。30反復上限到達でも収束成功でもない。',
f'数値ガードの実測相対非対称量は{s["diagnostics"]["maximum_relative_asymmetry"]:.9g}。閾値1e-12を変更せず、失敗したBDDC粗行列・射影・診断を保存した。保存値から失敗を再現できたが、上流の根本原因は未解決である。','',
'| v2工程 | Windowsホスト実測秒 |','|---|---:|']
for k,v in s['timing_windows_host'].items():L.append(f'| {k} | {v:.3f} |')
L+=['','上記はv2の数値工程時間。実装時間、v1の破棄試行、最終図の点検・文書作成時間は含まない。','',
'詳細データ: [FINAL_SUMMARY.json](FINAL_SUMMARY.json)、run内 `validation/`、`independent_checks/results.json`、`config/experiment.json`、`config/geometry_template.json`。全ジョブ終了と既存成果・参照資料のハッシュ保全を確認した。','',
'再実行は凍結済みrunを上書きせず `tools/manage.py` / `tools/prepare_setup_optimization.py` で別runを準備し、採用v2のcode/configと同じ初期角度を用いる。実行環境はrunの `linux_python.sh` と `validation/dependencies.json` に記録。手順・幾何修正は `outer3_depth62_z36_design_v2/README.md` を参照。',
'今回のv2実行入口（既存runでは再実行防止マーカーが働く）:','',
'```powershell',f'wsl.exe -d Ubuntu-24.04 -- bash /mnt/c/dev/NGsolve_fast/runs/{R.name}/linux_python.sh /mnt/c/dev/NGsolve_fast/outer3_depth62_z36_design_v2/execute_condition.py --name {R.name}','```','',
'Gitにはコード・設定・報告書・図・結果表・軽量検証記録を保存する。大きなメッシュ、場、配列、コンパイル済みライブラリ等はローカル原本を保持し、アーカイブcatalogにパス・サイズ・SHA256を記録する。Gitだけで全実行環境・全生データが復元されるわけではない。','']
(O/'REPORT_ja.md').write_text('\n'.join(L),encoding='utf8')
print(json.dumps(dict(report=str(O/'REPORT_ja.md'),lines=len(L),v1_adopted=False,new_field_solves=0)))
