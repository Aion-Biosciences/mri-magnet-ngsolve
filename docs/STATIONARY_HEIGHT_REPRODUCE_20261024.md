# 停留点高さ系列の閲覧・再現準備

snapshots/とreports/は凍結保存です。原本やsnapshot中でスクリプトを実行しないでください。今回の整理は長時間求解・最適化・作図を再実行していません。

## 環境と範囲

保存時の既存環境はPython3.11.9、NGSolve/Netgen6.2.2608、NumPy2.4.6、SciPy1.17.1。詳細は[環境記録](../environment/runtime.json)と[依存固定記録](../environment/requirements-lock.txt)。描画/PDFの別環境は[planar-reporting.json](../environment/planar-reporting.json)。今回の新規環境インストール試験はしていません。

全領域2D、1 NGSolve/BLASスレッド、BelowNormal優先度、順次実行です。既存環境は変更しません。状態の陰的微分による複数右辺の接線計算を使用し、形状回転や3D随伴の実装と同一視しないでください。

## 数値実行しない閲覧コピー

~~~powershell
Set-Location C:\dev\ngsolve-magnet-design
$py = 'C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe'
& $py -B tools\prepare_stationary_workspace.py --study a80_out15_yoke12_sym30 --output C:\work\magnet_review_001
~~~

outputは未作成の書き込み可能フォルダを指定します。コード・設定・結果を複製し、実行に使うJSON/Python文字列の元PCパスを新しい場所へ付け替えます。既存フォルダや凍結保存先は拒否します。閲覧コピーには過去履歴が含まれるため、そのまま最適化を起動しません。

原本集合を別媒体から復元した場合は --task3-root D:\backup\task-3 を指定できます。--data all はmanifestで復元対象としたmesh/sol/配列を元フォルダからSHA256照合してコピーします。キャッシュ・venv・重複ZIP等は復元しません。原本がないとエラーになり、ネット取得や自動再計算へは切り替えません。Gitから生データは復元できません。

## 最新5層ケースの独立cold再計算準備

~~~powershell
& $py -B tools\prepare_stationary_workspace.py --study a80_out15_yoke12_sym30 --output C:\work\magnet_cold_001 --fresh
~~~

freshは最新5層だけに対応します。code/config/入力来歴をコピーし、結果と履歴は空にして、initial_solution=null、mesh_file=新規フォルダ内のbase meshに設定します。旧解を新メッシュへ読み込みません。準備だけで、NGSolveもimportしません。

独立求解を明示依頼された場合のみ、コピー先のcode/verify_contract.py、prepare_initial.py、diagnose_saved_initial.py、validate_extended_height31.pyをケースREADMEの順に確認・実行します。prepare_initial.pyはメッシュ生成とcold求解を行う重い処理です。30回・2700秒の上限、材料、固定形状、左右写像、初期値、ROI、勾配許容を変更しないでください。最適化本番のoptimize_height.pyは別途明示的に開始します。

最適化後は停止理由と強度制約を確認します。保存済み5層のproject_final_candidate_five_layer.pyは「29callback・時間ガード・特定の微小超過」専用の一回補正です。一般の後処理として自動実行しません。新試行でガードだけ書き換えて適用することも避けます。record_completed_visual_qa.py等は、実際の表示確認なしで実行しません。

過去の4磁石や8磁石の近似修正系列は閲覧/データ復元には対応しますが、初期メッシュと途中回復の自動再演は未統合です。各原本README、prior_recovery_knot1、config、失敗ログに沿った個別レビューが必要です。コードは相対ROOTを主体としますが、過去結果との比較・報告には他runへの参照が残る場合があります。task3-rootで明示した原本集合を使うか、保存済みinputsを確認してください。新PCで全11ケースを数値再現したとは主張しません。

再メッシュにより数値収束は確認できますが、旧mesh/solutionのバイト列、時間、最適化軌跡の完全一致は保証されません。保存済み最良角度・強度を評価する際は、ケース固有のcold/細密/境界検証コードを新規作業フォルダで使い、保存時summaryと比較してください。

## 今回の軽量検査

~~~powershell
& $py -B tools\verify_stationary_archive.py --originals
& $py -B tools\test_stationary_workspace.py --work-parent C:\work
~~~

前者はアーカイブ/原本SHA256、構文、JSON、文書参照を確認。後者は新規コピー・パス付替え・誤ハッシュ/上書き/凍結パス拒否を検査し、FEMは実行しません。[検査記録](../projects/planar_pair_yoke/catalog/stationary_height_20261024/archive_checks.json)を参照してください。

日々の保存は[Git操作手順](GIT_WORKFLOW.md)に従い、新しい独立runで作業→差分/秘密情報/大型データ確認→明示パスstage→commit→通常push→HEAD一致確認の順に進めます。生データはmanifestと一緒に別媒体へ保管してください。今回生データの外部バックアップは作成していません。
