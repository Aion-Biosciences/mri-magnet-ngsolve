# 奥行104 mm / ROI高さ40 mm / A100 計算記録

この成果は数値ガード停止後の**独立検証済み最良可行候補**です。最適化収束成功ではありません。
主反復12回、試行34で停止、採用は試行33です。元の失敗ログ・失敗CSR行列・失敗メッシュを保全しています。

## 条件と実行環境

`config/experiment.json` と `geometry_template.json` が入力です。内側90個、外側10個、計100磁石、30角度変数。
全長104 mm、内側19.6 mm×5片と1.5 mm間隙×4、外側20 mm×5片と1 mm間隙×4。
外側3変数は端ペア・隣接ペア・中央。最下段20個は1 mm下降、底3 mm連続の局所スリット。
ROI全径15×10×3 mm、中心(0,0,40) mm。元初期角度・材質・重み・制約・精度を維持。

ユーザー指定のLambda A100-SXM4-40GBで実行しました。
環境とライブラリの版は `validation/environment_snapshot.json`、高速経路は `validation/a100_*`。
数値コードはこのrunの `code/`、実際のremote driverは `reproduction/remote_driver_source/`。
Deerでの最終図・報告書コードは `reproduction/local_artifact_source/` に区別して保全しています。

## 再現と再開の区別

新しい計算は `tools/manage.py` で別runを作成し、元設定・元初期角度を引き継ぎます。
専用Linux環境で `linux_python.sh outer5_lower1_depth104_z40_a100_design/run_pipeline.py` が実行入口です。
driverのrun名とパスも新runへ明示的に対応させ、既存stageや失敗証拠を上書きしないでください。
現在runの単純な最適化再開は推奨しません。`validation/safe_restart_assessment.json` のとおり、
原因が未確定で、精度を維持する修正・回帰検証はまだ成立していません。
閾値1e-12の緩和や、原因を隠す粗行列の無条件対称化は行っていません。

## 検証・成果物

- `independent_checks/results.json`: cold、p5、外境界960 mm、ROI積分の検証。
- `validation/final_slit_geometry.json`: 最終CAD、単一閉ソリッド、接触、間隙、残厚、対称性。
- `validation/segmented_gradient_validation.json`: 外側共有変数を含む感度検証。
- `validation/failure_diagnosis.json`: 保存行列からの対称性ガード再現。
- `validation/failed_matrix_localization.json`: 失敗DOF支持要素・材料・品質。
- `output/pdf/magnet_optimization_depth104_ROI40_A100_report.pdf`: 自己完結11ページ報告書。
- `output/global_field_streamlines_v2.png`: 寸法注記修正版。旧v1の数値サンプルは同一で、数値再計算なし。
- `output/metrics.csv`, `angles.csv`, `FINAL_SUMMARY.json`: 初期・採用値、最終角度、統合記録。
- `logs/iterations.txt`, `.csv`, `.jsonl`: 主反復ログ。`worker_stages.jsonl` が実際の追加求解/随伴回数。
- `artifacts/axis_depth104_z40_a100_20261103_v1/`: プロジェクトルートから見た中心軸グラフ・全成分CSV・方法。

中心軸の局所d|B|/dzとROI体積の3D一次傾斜は別の量です。近傍z2-30 mmは次数依存が大きく、ピーク・零点を確定値として扱えません。
機械加工性、工具径、実材B-H特性も未認証です。

## 保存・時間

原データ転送は `retrieval_manifest.json` と回収bundleのSHA256で検証済みです。
初期/採用/cold/p5/外境界の保存場と失敗34の証拠をDeerへ回収し、その他rawはremoteに保持。
省略rawの場所とhashは同manifestに記録。remoteファイルや課金インスタンスは削除・停止していません。
`output/timing_summary.json` が最終QAまでの時間、`task_timing.json` がremote各工程の実測です。
開始は認証成功03:07:29 UTC。提案図・承認待ちは含まず、環境導入のログ文字コード再試行、
計算失敗、追加検証、回収、図修正、PDF QAまでを全体経過に含めます。最適化本体は47分19.38秒。
Git操作とSpace保存は今回行っていません。
