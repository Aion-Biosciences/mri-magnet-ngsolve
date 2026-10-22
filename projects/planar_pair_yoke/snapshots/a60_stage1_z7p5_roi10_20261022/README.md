# A60 第一段階・4磁石を2.5 mm上方移動

新しい独立run。元の第一・第二段階成果は変更していません。第2段階の本体回転や5 mm角磁石を使用していません。

## 比較と停止状態

| 条件 | 中心磁場 mT | 平均磁場 mT | 平均基準 RMS ppm |
|---|---:|---:|---:|
| old_height_best | 52.691875 | 52.664282 | 2612.995353 |
| new_height_only | 56.131833 | 54.800489 | 30022.842506 |
| new_height_optimized | 51.527620 | 51.542565 | 1340.818551 |

最大30反復のうち実際は **30反復**。目的関数/勾配呼出し **39/39**。
停止理由: `STOP: TOTAL NO. OF ITERATIONS REACHED LIMIT`。最適化success=False。上限停止は収束達成とは扱いません。
最良評価点を保持し、ゼロ解からのcold再評価を実施。cold/warm RMS差 3.25144e-10 ppm。
新高さ初期比のRMS改善率 95.534%、旧高さ最良比 48.687%（負は悪化）。
最終の標本p2p: 8822.695 ppm。稠密内部・境界標本の値で、連続領域の厳密最大最小ではありません。

## 条件・角度・強度

左右主磁石とヨークはA60の従来条件。4個は全て3×3 mm、中心z=7.5 mm、正方形本体の角度は全0固定。
x=(-49/3,-43/6,43/6,49/3) mm。中央磁石なし。ROIは上へ動かさず、中心(0,18) mmの全幅10×全厚2 mm楕円。
0度は+x、正角は+xから+zへ反時計回り。角度4個と強度4個を独立に最適化、左右対称制約なし。
強度は基準N40のBr/Hc倍率0..3。主磁石倍率1、全磁石mur=1.05。s=0でも材料領域を空気へ変えません。
平均磁場下限なし。目的は面積重み付きmean(|B|)正規化のRMS。一次傾斜の差引きなし。

| 左から | x mm | 磁化角 deg | N40強度倍率 | 等価Br T |
|---|---:|---:|---:|---:|
| 1 | -16.333333333 | -107.502891566 | 3.000000000 | 3.839532 |
| 2 | -7.166666667 | 100.249979716 | 0.422788849 | 0.541104 |
| 3 | 7.166666667 | -100.025002440 | 0.420321779 | 0.537946 |
| 4 | 16.333333333 | 106.877440979 | 2.986294610 | 3.821991 |

上限到達indices(0始まり): [0]。下限: []。
強度可変は仮想モデルで、表のBrを実物N40磁石で製造可能とする主張ではありません。

## 数値確認

境界±960 mm、H1次数3、基準h係数0.65、自由度311722。新形状を再メッシュし、旧位置探索キャッシュは破棄。
非線形相対残差基準2e-14、最終cold残差 5.19e-15。
固定形状の整合接線行列を1回分解して8右辺を解く陰的感度を使用。元engine8.pyとSHA256一致。
新配置の混合方向中央差分との相対差 1.74e-09（刻み1e-4）。
4万点の楕円積分。10万2400点積分との差 -0.008179 ppm。
合成一次傾斜のRMS=5000 ppmを保持するテストに合格（傾斜を除去していないことを確認）。
- mesh_refined: RMS差 +0.134902 ppm、平均場差 -0.000610 mT、ROI ppm分布の差のRMS 5.015485 ppm。
- boundary_expanded: RMS差 +1.211696 ppm、平均場差 -0.013436 mT、ROI ppm分布の差のRMS 8.141853 ppm。

鋼の基準メッシュ標本最大 1.838870 T、B-H表終端1.91 T超え 0/39333標本。
鋼の直線三角形1要素あたり7内部標本。標本比は面積比ではなく、角部の点最大値も連続領域最大を保証しません。
材料則は従来ma2015 PCHIPとvacuum_c1延長を維持。未同定の暫定鋼材料、平面2D無限奥行き近似で、実物奥行き60 mmの端効果は含みません。
この精度検証は固定最良点の感度確認であり、全メッシュで再最適化したものではありません。

## 実測時間とログ

- 初期mesh/seed 2.20秒、初期非線形求解 41.14秒、8成分感度 3.81秒。
- 新配置の勾配チェック 33.85秒、最適化 731.93秒、最終cold評価 67.89秒。
- メッシュ/境界/ROI検証 305.55秒、作図 17.30秒。
- NGSolve/BLAS/OMP 1スレッド、BELOW_NORMAL。接続待ち・実装準備時間は求解時間に含めません。
- `results/status.json`, `evaluations.jsonl/csv`, `iterations.jsonl/csv`, `optimizer_calls.jsonl`, `checkpoints/best.json/sol` が途中記録。
- `results/timing_summary.json`, `accuracy_validation.json`, `gradient_validation.json`, `source_integrity.json` に根拠。

## 図・再現手順・保存制限

`A60_z7p5_ROI10_report.pdf`、`A60_z7p5_ROI10_Bnorm.pdf`、`figures/`を参照。
全体図の空気|B|は0..500 mT表示で、超過は上端色。材料内部は模式色。
ROI絶対値図は別カラースケール。ppm図は**各状態のROI中心|B|で正規化**、数値RMSは**面積平均|B|で正規化**。同じ量と混同しないでください。

再計算は明示指示があるときだけ、別の新規runへcode/configをコピーして実行します。
`config/optimization.json`のsource_run・mesh_file・initial_solution・objective_reference_ROIをその新runへ変更し、created_utcを更新。
同じ結果フォルダへの上書き再実行は禁止。`pipeline.py`には既存mesh/履歴/lockによる重複起動防止があります。
数値環境は`config/environment.json`参照。NGSolveの既存venvで `python -B -u -X utf8 code/pipeline.py` を実行すると
初期評価→方向勾配検証→最大30反復→cold確認。続いて `code/pipeline.py validate_final8.py`。
保存解の図だけなら `code/make_figures8.py` と `code/plot_Bnorm_ROI10.py`、まとめは `code/assemble_report.py`。
PDF結合・プレビュー生成は既存のレポート用Python（PyMuPDF/Pillow）で `code/package_review.py prepare`。
図を実表示して `results/visual_review.json` に確認結果を記録した後、`code/package_review.py finalize` でハッシュ/ZIPを検証します。
数値用とレポート用のPython環境は別で、両方のバージョンをconfig内に記録しています。新規インストールは行っていません。
全計算の承認と元の物理条件を新ケースごとに確認してください。制御停止は `control/stop_request.json` にstop_requested=trueとreasonを記入（評価境界で停止）。

このrunの原本: `C:\Users\shiro\Documents\Codex\2026-10-20\task-3\A60_four_inner3_outer2_inner_original_z7p5_ROI10x2_strength300_opt30_20261022`
前ケース: `C:\Users\shiro\Documents\Codex\2026-10-20\task-3\A60_four_inner3_outer2_inner_original_ROI10x2_strength300_opt30_20261021`
今回repo取り込み、commit/push、Libraryアップロード、外部転送は行っていません。
元コードの未使用report/packagingエントリポイントは今回実行していません。上記の実行済み手順を使用してください。
Gitのみではmesh/solution等の完全バックアップになりません。軽量ZIPには生のmesh/solution/配列キャッシュを含めず、原本とハッシュ索引を保持します。
