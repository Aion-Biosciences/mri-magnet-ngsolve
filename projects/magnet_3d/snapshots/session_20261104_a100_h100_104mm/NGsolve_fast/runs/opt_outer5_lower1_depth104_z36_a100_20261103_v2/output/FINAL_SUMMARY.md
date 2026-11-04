# 104 mm・ROI高さ36 mmの計算結果

採用候補: `eval_0106_7d45400ce14ae851_linesearch`。追加主反復 28 回、前回30回と合わせ通算 58 回。終了理由: CG actual residual check failed in trial107 after three configured attempts; best feasible trial106 retained. Not optimizer convergence or iteration limit.。
厳密な最適性/KKT認証は行っていません。独立検証に合格した可行設計候補です。

|指標（同じROI36・p4）|初期|採用cold|
|---|---:|---:|
|傾斜込みraw RMS [ppm]|3222.956|2190.801|
|傾斜除去RMS [ppm]|2536.297|2059.691|
|平均磁場 [mT]|50.309223|44.725862|
|ROI体積fitの3D傾斜 [T/m]|0.149140|0.049772|
|目的関数J|7.447571e-06|4.35534553e-06|

最小非接触間隙 0.503421297 mm。連続底部3 mm。cold非線形残差 1.302e-14。
cold/p5/外境界/ROI積分と最終幾何を検証。数値対称性の記録 526 件、失敗 0 件、最大相対差 3.079e-16。1e-12基準は維持しています。

追加最適化本体 133.23 分。今回の確認済み再接続から継続準備・同一点/コードの再利用検証・最適化・独立検証・回収・図とPDFのQAまで約 3.30 時間。前回の環境構築や計算時間は除外。内訳は `output/timing_summary.json` と各ログ。これはGPUカーネル時間ではありません。

主成果物は `output/pdf/magnet_optimization_depth104_ROI36_A100_report.pdf`、`output/geometry_3d.png`、`output/global_field_streamlines_v2.png`、`output/field_sections.png`、`output/angles.csv`、`output/initial_final_comparison.csv`。
中心軸図と全成分CSVは `artifacts/axis_depth104_z36_a100_20261103_v2/`。局所 d|B|/dz はROI体積fit傾斜とは異なります。近傍2〜30 mmの次数依存に注意してください。

主要保存場・コード・設定・ログはDeerにハッシュ照合して回収済み。未回収の大きな中間原本は 14317 ファイル、合計 2444998043 bytesで、パスとSHA256を `retrieval_manifest.json` に保持しています。サーバー側の原本は削除していません。
今回の計算ジョブ終了を確認済み。インスタンスの停止・削除、Git push、Space保存は行っていません。

数値幾何は成立していますが、0.5 mm制約からの余裕は製造公差を保証しません。材質実測、磁化/組立誤差、加工工具径、機械強度は別途検証が必要です。前回ROI40とのRMSの単純順位付けは評価領域が異なるため行いません。
