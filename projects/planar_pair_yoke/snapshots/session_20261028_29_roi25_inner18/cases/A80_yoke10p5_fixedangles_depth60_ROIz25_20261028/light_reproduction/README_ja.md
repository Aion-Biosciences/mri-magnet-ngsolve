# ヨーク中央厚10.5 mm・外端0.5 mm：固定磁石3D比較
奥行60 mm、ROI中心z25 mm・15×3 mm中央断面楕円。磁石のbody頂点・角度・位置・Br/強度1は元の確定解から不変。ヨーク底面のみ−12→−10.5 mm。再最適化なし。
今回限りの薄肉評価。外端最小厚3 mmという将来の最適化ガードは変更しない。現在は0.5 mmの正の厚さ、磁石接触上面は同じ。機械的強度や加工可能性の保証ではない。

薄肉端面と辺のmaxhを0.25/0.125 mmで比較。粗p3→粗p4、細p4、粗p3外境界480→960 mmを独立cold求解。採用は細p4。ROI/材料/求解残差1e−12は不変。薄肉部近傍の厚さ方向四面体の通過数と長さも保存。
最大2FEM×16NGSスレッド、BLAS1。BDDCは原則Newton2反復ごと、CGが160回を超えた次回は更新。過去の更新3のベンチマーク設定は未適用。粗p4は粗p3のメッシュだけ再利用し初期場は0。別状態の接線行列を無条件に使い回さない。
各図、軸上微分、ROI高さ走査、ヨーク統計は保存済み解を再利用。独立ヨーク診断2プロセス×8スレッド。実測はresults/applied_acceleration.json。異なるメッシュの時間差を同精度の高速化倍率とは扱わない。

比較値はcomparison/*.csv/json。RMSは各ROI平均で規格化し、除去前も定数平均を差し引く。除去後は面積重み付き一次平面を引く。絶対RMS mTも保存。λ=.4の重み付き目的RMSとは区別。
中心軸x=y0、z10..40 mmの局所d|B|/dzはh=.1 mm中心差分。ROI面積一次フィットgzとは別物。間隔.025/.05/.2 mm比較も保存。低高度の微分にはメッシュ/差分間隔依存性がある。ROI高さ走査は1mm刻み、磁石交差高さ10/11mmは無効表示。

ヨーク3D統計：各鋼四面体の4点内部求積、要素体積加重。中央断面統計：0.05×0.025mmの均一セル中心、境界外を除外。薄肉領域は38≤|x|≤40mm、全奥行。分位値・閾値割合はサンプル近似。角の局所最大値はメッシュ依存であり飽和判定の単独根拠にしない。粗細両方の統計を保存。
B–Hは既存ma2015表とvacuum_c1外挿(遷移0.05T)を保持。1.91Tは入力表上端で硬い飽和上限ではない。微小な外挿域の存在とモデル依存を明記。材料は実ロット同定値ではない。

再現：新規フォルダでcode/config/inputs_2d/guard3d.pyを配置しlogs/results/runs/output/tmp/cacheを作成、同版NGSolve環境でcode/run_comparison.pyを実行。その後code/run_diagnostics.py baseline/current。baseline診断の元場パスは記録のsourceを参照し、再現環境に合わせて設定。既存結果へ上書き再実行しない。
全データDeer：C:\Users\shiro\Documents\Codex\2026-10-26\task-2\A80_yoke10p5_fixedangles_depth60_ROIz25_20261028\remote_snapshot
EC2：/mnt/ngsolve/experiments/A80_yoke10p5_fixedangles_depth60_ROIz25_20261028
全mesh/field、診断サンプル、ログは上記原本とall_saved_files_sha256.json。軽量ZIPには大容量生データは含めない。既存13/12mm原本は保持。EC2停止・Git操作なし。
