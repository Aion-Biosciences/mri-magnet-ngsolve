計算進捗出力（2026-10-28）

60mTケースの完了・保存後に実装。既存100/80/60mT成果は変更していません。
instrumented_template/code に実際の18磁石コードの通知追加版を保存。
このフォルダ自体には物理ケースの実行用mesh/configを入れていません。

次の新規ケースへの適用（新しいケースを通常どおり準備した後）
  $py = 'C:/dev/ngsolve_femm_compare/.venv/Scripts/python.exe'
  $kit = 'C:/Users/shiro/Documents/Codex/2026-10-26/task-2/progress_reporting_stage1_20261028'
  $case = '新規ケースの絶対パス'
  & $py -B "$kit/install_progress.py" --case $case
既知のengine42.py/homogeneity_engine.pyのハッシュだけを受け付けます。
完了済みケース・未知のソース・二重適用は拒否します。過去結果へは適用しないでください。

開始（次の許可済み計算で既存guardの代わりに使用。二重起動しない）
  & $py -B "$case/run_with_progress.py" optimize --threads 8 --timeout 7200
baseline/mesh/restore/validateも同じ入口。--labelと--threadsは以前の指定をそのまま渡します。
検証を3並列にする場合は従来どおり別フォルダを準備し、それぞれに適用して4threadsなど既存資源配分を守ります。
監視プログラムはBLAS/NGSolve並列数・数式・Newton方程式・収束判定・物理制約を変更しません。
prepare/output等の任意工程には monitor.py run --case CASE --phase output -- PYTHON -B SCRIPT を使えます。

親が読める短いread-onlyコマンド
  & $py -B "$kit/monitor.py" status --case $case
結果はJSON。ケース直下 .progress/<phase-UTC-uniqueID>/status.json が原本です。
全並列runを一覧で返し、run ID・開始時刻・工程・状態を区別します。
検証フォルダごとに上のコマンドを実行してください。

保存内容
- status.json: 5秒間隔と終端時の小さな原子的スナップショット。
- events.jsonl: solver/optimizerのイベントの追記ログ。
- stdout.log: 子プロセスの標準出力とエラー。
- run IDごとに別ファイルを使うため並列writerが同じJSONを上書きしません。

意味と鮮度
- heartbeat.updated_utc/child_alive: 監視と子プロセスの生存。計算進展・収束の証拠ではありません。
- progress.updated_utc: 最後の工程通知／Newton反復／評価通知。heartbeatだけでは更新しません。
- progress.Newton_iteration/relative_residual: 実際に取得した値。長いfactorization中は前の残差のまま。
- log.last_line_utc: 子プロセスから最後に出力を受け取った時刻。
- measurements.current: 評価完了時のみ設定。次の評価開始時にnullへ戻します。
- last_completed: 直前の完了値を測定時刻付きで保持。新しい評価の値ではありません。
- current_source=cached_completed_state は既存解の再利用。元の測定時刻と評価番号を保ち、全体の評価回数は巻き戻しません。
- best_feasible: mean制約とstrength制約を満たした最良の完了値。
- 未取得はnull。mean違反[mT]、平均/中心場、前後RMS[ppm/mT]、目的RMSを区別します。
- status: running/completed/failed/interrupted。終了コードと理由を保持。
- freshness: heartbeat/進展/log/測定の経過秒。20秒を超えたrunning heartbeatはstaleの可能性を表示。
- unreadable_runs: Windowsの一時競合を短く再試行しても読めなかったrun。空の正常状態に置き換えません。

停止・障害
自動停止条件は従来相当のwall timeout/RAM上限だけ。数値収束条件を変更しません。
明示的中断が必要な場合のみ、対象runディレクトリにinterrupt.requestを作ります。
監視対象の子プロセスを終了しinterruptedと記録します。未完了評価は失われ、既存の完了checkpointだけ残ります。
通常運用では既存の評価境界STOP_REQUESTEDを優先してください。監視ファイルを作るだけで自動通知はされません。
監視側が強制終了された場合は終端記録が残らないことがあります。staleは失敗確定ではなく要確認です。
ログ/スナップショット書込み失敗は警告を出して子計算を継続します。保存先が利用不能なら機械可読情報は更新できません。

検証範囲
正常・失敗・明示中断・timeout・長時間処理のheartbeat分離・並列書込み・古い値の区別・完了ケース保護・書込失敗を小規模テスト。
追加の通知用import/単独callを除くASTが元の計算コードと一致することを確認。
125 DOFの同一メッシュ小FEMは通知あり/なしでベクトルがbitwise一致。
本番18磁石の全最適化は再実行していません。初回本番は通常の結果照合を継続してください。
新規ネットワークサービス/認証/EC2操作/Git操作なし。自動チャット通知は実装していません。
