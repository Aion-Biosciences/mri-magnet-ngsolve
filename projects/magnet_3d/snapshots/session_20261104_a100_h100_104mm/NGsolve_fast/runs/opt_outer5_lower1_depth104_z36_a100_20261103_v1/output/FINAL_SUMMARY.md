# 104 mm・ROI高さ36 mmの計算結果

採用候補: `eval_0052_8840b83636ba5200_linesearch`。主反復 30 回。終了理由: Iteration limit reached。
厳密な最適性/KKT認証は行っていません。独立検証に合格した可行設計候補です。

|指標（同じROI36・p4）|初期|採用cold|
|---|---:|---:|
|傾斜込みraw RMS [ppm]|28221.266|3222.956|
|傾斜除去RMS [ppm]|27702.094|2536.297|
|平均磁場 [mT]|42.074312|50.309223|
|ROI体積fitの3D傾斜 [T/m]|0.337958|0.149140|
|目的関数J|0.000772616788|7.447571e-06|

最小非接触間隙 0.541987935 mm。連続底部3 mm。cold非線形残差 1.883e-15。
cold/p5/外境界/ROI積分と最終幾何を検証。数値対称性の記録 307 件、失敗 0 件、最大相対差 5.848e-16。1e-12基準は維持しています。

最適化本体 80.69 分。確認済みログインから準備・承認/転送待ち・初期検証・最適化・独立検証・回収・図とPDFのQAまで約 2.21 時間。内訳は `output/timing_summary.json` と各ログ。これはGPUカーネル時間ではありません。

主成果物は `output/pdf/magnet_optimization_depth104_ROI36_A100_report.pdf`、`output/geometry_3d.png`、`output/global_field_streamlines_v2.png`、`output/field_sections.png`、`output/angles.csv`、`output/initial_final_comparison.csv`。
中心軸図と全成分CSVは `artifacts/axis_depth104_z36_a100_20261103_v1/`。局所 d|B|/dz はROI体積fit傾斜とは異なります。近傍2〜30 mmの次数依存に注意してください。

主要保存場・コード・設定・ログはDeerにハッシュ照合して回収済み。未回収の大きな中間原本は 8120 ファイル、合計 1267433960 bytesで、パスとSHA256を `retrieval_manifest.json` に保持しています。サーバー側の原本は削除していません。
今回の計算ジョブ終了を確認済み。インスタンスの停止・削除、Git push、Space保存は行っていません。

数値幾何は成立していますが、0.5 mm制約からの余裕は製造公差を保証しません。材質実測、磁化/組立誤差、加工工具径、機械強度は別途検証が必要です。前回ROI40とのRMSの単純順位付けは評価領域が異なるため行いません。
