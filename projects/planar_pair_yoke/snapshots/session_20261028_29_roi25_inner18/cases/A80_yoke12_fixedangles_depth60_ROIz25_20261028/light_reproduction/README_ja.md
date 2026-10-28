# ヨーク厚13→12 mm：固定磁石3D比較

奥行60 mm、ROI中心z25 mm・15×3 mm中央断面楕円。最新13 mm最適解の磁石頂点、body角、位置、Brベクトルとstrength1を完全固定。ヨーク底面のみ−13→−12 mm。上面と主磁石接触面は不変。再最適化はしていない。
外角30°のままなので外端残厚3→2 mm。旧最適化ガード3 mm以上は満たさないが、今回承認された感度比較モデルとして正の厚さを保持する。最小非接触隙間1.1256934 mm。加工強度の保証ではない。

13 mm基準は保存済み収束場・検証値を再利用。12 mmを同じNGSolve6.2.2608、材料、cold初期状態、p3/p4、メッシュscale1.3、外境界480/960 mmで評価。検証済みavoid_magnet_cuts_v1の空気分割を継承し、非線形残差目標1e−12を維持。1求解16スレッド・BLAS1、独立条件最大2並列。最適化の差分検査は実施していない。

比較値と百分率は comparison/comparison.csv/json。変化量の次数依存・外境界依存は effect_precision_checks。小さいgxの百分率は意味が乏しいため未記入。符号付きgzと勾配ノルムを区別。
RMSは各モデルの実際のROI平均で正規化。除去前でも定数平均は差し引く。除去後は面積重み付き一次平面を引く。目的RMSは残差分散+.4×傾斜分散であり、前後RMSとは別の量。絶対RMS mTも保存。
中心軸x=y0、z10..40 mmの局所d|B|/dzは中心差分h=.1 mm。ROI平面フィットgzとは別物。h=.025/.05/.2 mm比較を保存。低高度の局所微分には差分間隔依存性あり。高さ走査は各高さで平均・一次フィットを再計算、磁石交差ROIは無効。最適化走査ではない。
既存の45#鋼暫定B-H則とvacuum_c1外挿を保持。1.91 Tは入力表の端であり硬い飽和上限ではない。

再現：新規フォルダにcode/config/inputs_2d/guard3d.pyを置き、logs/results/runs/output/tmp/cacheを用意する。既存同版NGSolve環境で python code/run_comparison.py を実行。既存結果へ上書き再実行しないこと。
全mesh/fieldとログ：Deer C:\Users\shiro\Documents\Codex\2026-10-26\task-2\A80_yoke12_fixedangles_depth60_ROIz25_20261028\remote_snapshot
EC2 /mnt/ngsolve/experiments/A80_yoke12_fixedangles_depth60_ROIz25_20261028
全ファイルのSHA256はall_saved_files_sha256.json。軽量ZIPに大きいmesh/fieldは含めない。元13mm場は元ケースに保持。
EC2は停止せず稼働維持。Git操作なし。今回の結論は固定角感度であり12mmの最適設計を意味しない。
