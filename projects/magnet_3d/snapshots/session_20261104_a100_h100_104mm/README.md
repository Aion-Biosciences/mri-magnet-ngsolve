# 104 mm 分割磁石: A100 / H100 計算と15 mmヨーク

2026-11-03〜04の追加作業。従来のprivateリポジトリへの凍結アーカイブです。ここで計算を実行せず、必要なソースを別の作業領域にコピーして新規runを作成してください。

## 主な成果

- [最新15 mmヨーク計算報告書](NGsolve_fast/runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1/output/CALCULATION_REPORT.md)
- [旧12 mm・同角度15 mm初期・15 mm最終の比較図](NGsolve_fast/runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1/output/yoke_thickness_comparison.png)
- [実形状3D](NGsolve_fast/runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1/output/geometry_3d.png) / [スリット拡大](NGsolve_fast/runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1/output/yoke_connection_detail.png)
- [全体磁場・磁束線](NGsolve_fast/runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1/output/global_field_streamlines_v2.png) / [中心Z軸](NGsolve_fast/runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1/output/center_axis_field_gradient.png)
- [最新GPU使用率](NGsolve_fast/runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1/output/gpu_usage_timeline.png)
- [H100追加最大5反復の報告](NGsolve_fast/runs/opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v3/output/CONTINUATION_REPORT.md)
- [ROI中心基準の水素±20 kHz領域図（旧12 mm・eval0180）](NGsolve_fast/artifacts/proton_band_roi38_eval0180_20261104_v1/field_proton_pm20kHz.png)
- [BDDC安定化の原因・修正・検証](NGsolve_fast/outer5_lower1_depth104_z40_a100_recovery_design/NUMERICAL_RECOVERY.md)

## 計算履歴と採用状態

共通は全奥行104 mm、外側20 mm角5個/側・間隙1 mm、内側5片19.6 mm・間隙1.5 mm、磁石100個、30変数、最下段20個の1 mm下降、上側スリットと連続底部3 mmです。材質・目的・精度・28 mT下限・0.5 mm間隙制約は継承。各runのconfigを正とします。

|系列|停止・採用状態|
|---|---|
|A100 ROI40 v1|12反復、対称性ガード停止。trial33を独立検証して保全|
|A100 ROI40 v2|安定化修正と限定回帰検証後に18反復再開、通算30反復の上限。独立検証合格|
|A100 ROI36 v1|30反復上限。独立検証合格|
|A100 ROI36 v2|追加28 major callbacks（可行26・幾何棄却2）、通算58。trial107のCG実残差停止、trial106を独立検証して採用。原始fallbackの26という数は可行callbackのみで、termination_audit.jsonを参照|
|H100 ROI38・ROI15×15×3 v1|30反復上限、eval0180を独立検証して採用|
|H100追加 v2|入力manifest不足で新規反復0、採用結果なし。失敗記録を保全|
|H100追加 v3|上限5に対して4反復でSLSQP正常終了、通算34。独立検証合格|
|H100ヨーク15 mm|厚み12→15 mmを下側へ、角度上限26.743684→36.869898°。26反復でSLSQP正常終了。eval0034採用、全独立検証合格|

いずれも厳密KKT・大域最適性の認証ではありません。過去の数値停止を成功扱いしていません。15 mm案はraw RMS2568.833 ppm、平均39.696032 mT、ROI体積fit傾斜0.09959025 T/m。間隙余裕約22 µm、鋼残厚の余裕0 mmで、製造公差未認証です。ROI位置・寸法が異なる系列を単純に順位付けしないでください。±20 kHz図は最新15 mm案ではなく元の指定eval0180です。

## 再現・検証・保存範囲

各runのcode/config/inputs_2dと設計ドライバを保存。cache_bddc_stable_source.cppは対称化や閾値緩和ではなく局所Cholesky解法で数値安定性を改善した分離ビルドです。検証済みの精度、FP64経路、感度と境界角の再メッシュ片側差分を維持。H100の反復/GPUログと図、既存のcold/p5/外境界/ROI/幾何監査を収録しています。

今回新規に実行したのは静的構文、モデル縮約・ROI・幾何制約Jacobian、ファイル/秘密/サイズ/リンク/ステージ整合の確認のみです。重い最適化・磁場求解は再実行していません。古い10変数向けtest_case_change.py等は由来の凍結証拠で、104 mmモデルのテストとして実行しないでください。現在用のチェックはtools/check_20261104_static.pyです。

Gitは完全な生データバックアップではありません。mesh/potential/全NPZ・NPY/共有ライブラリ/転送tarと重複中間物はC:/dev/NGsolve_fastに保全し、repository catalog/session_20261104_a100_h100_104mm/source_inventory_*.jsonに場所・サイズ・SHA256を記録。一般2 MiB、最終PNG/PDFのみ10 MiBを上限とします。既存projectのNPZ除外ルールを維持し、原本は変更しません。軸・周波数図のPNG/CSV/生成コードを収録し、配列を必要とする再描画ではハッシュで照合したローカル原本を使用してください。

秘密鍵・認証情報・SSH接続設定・Library転送管理・環境キャッシュ・無関係な円盤/Fusion案件は含めません。元manifest内の省略済みファイルへの参照は原本保全記録です。このsnapshotのpayload_files一覧がGit収録範囲の正本です。原本の絶対パスは当時の由来であり、このsnapshot単独で重い計算を無条件実行できるという意味ではありません。
