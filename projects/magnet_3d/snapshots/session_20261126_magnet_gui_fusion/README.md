# Magnet Studio・Fusion 360連携と計算結果（2026-11-26 JST保存）

2026-11-12保存版以降の Magnet Studio GUI と Fusion 360 アドイン MagnetSectionSketch 1.1.0、および2026-11-13〜20に完了記録のある追加13 runを保存した。収録ファイルは1,438件で、別途13 runの原本4,953件の相対パス・サイズ・SHA-256台帳を作成した。原本は作業フォルダに維持した。

- [GUIソースとテスト](NGsolve_fast/gui/)：計算結果の自動保存と再読込、断面・表示コード、保存プロジェクト。
- [Fusion 360 アドインと説明](NGsolve_fast/fusion360/README_ja.txt)：保存済み最適化結果から指定YのXZ断面を作る。既存の [1.1.0検証記録](NGsolve_fast/fusion360/validation/merged_clearance_1.1.0.json) を保存したが、今回Fusionの実画面では再検証していない。
- [run一覧と停止理由](../../../../catalog/session_20261126_magnet_gui_fusion/runs.json)：過去記録上、13件すべてでワーカー完了。内訳は、最適化の収束記録6件、反復上限5件、サンプルからの採用1件、単発解析1件。ワーカー完了と最適化収束は別。
- [最新runの数値](NGsolve_fast/runs/gui_20261120_115147_5bf12621/output/final_metrics.json)：平均38.0204 mT、傾斜を含む総RMS 15,583.6 ppm、傾斜除去後RMS 9,192.4 ppm。複合目的関数の換算スコアは総RMSと区別する。保存済みの値であり、今回再計算・独立検証はしていない。

[今回の検証](../../../../catalog/session_20261126_magnet_gui_fusion/lightweight_checks.json) は隔離コピーで実施。凍結済みのスナップショットを直接実行せず、別の作業領域に [前回の保存版](../session_20261112_magnet_gui_solver/README.md) を準備して今回分を重ねる。メッシュ、保存解、NPZ等の磁場グリッド、依存キャッシュ、生成済みZIPおよび実行用ロックはGitに含めていない。磁場の再表示や再解析には必要な原本等を復元すること。
