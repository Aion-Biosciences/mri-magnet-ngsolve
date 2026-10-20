H25 半径方向一様・厚み分散正則化 10%→30%

対象: D100 / H25 / 初期厚8 mm / 10係数±4.5 mm / No.45 steel。
主材Sensors2024、感度材Ma2015、単調PCHIP H(B)、vacuum_c1外挿δ=.05 T。
既存NGSolve専用venvを使用し、FEMM/ClassEや製造CADは変更していない。

目的: J_total=(線形除去RMS_ppm/100)^2 + λ Var_dr(t)/(1 mm)^2。
λはcalibration/lambda_candidates.csvから完全精度で固定読み込み。
10%: 0.0012309266893507417、30%: 0.003692780068052225。
10%/30%は正則化なし元形状での値スケール校正比であり、動的な比率ではない。
49頂点48線分の実厚み=前面z-(-8 mm)をdr/Rで厳密積分する。
面積重み、平均厚み自体、傾斜、曲率の罰則はない。
背面z=-8 mm、外周厚8 mm、磁石z=-18〜-8 mm、ROI H25・D10/T3は固定。
ゼロ/負肉厚に達するとrun全体が失敗し、クリップや継続ペナルティに変えない。

10%の初期値は最新の正則化なし解。30%は完了した10%の最良実行可能形状。
総目的のSLSQP収束: ftol=1e-9、最大120反復。RMS<100 ppmによる終了はない。
異なる初期値の局所解比較であり、大域的最適解ではない。

主要出力
deliverables/H25_radial_variance_regularization_report.html : 図埋込みレポート
deliverables/comparison_common_precision.csv : 磁場項と厚み項を分離した数値表
deliverables/cross_objective_comparison.csv : 同一λで全形状を比較する表
deliverables/optimization_history.csv : 反復履歴
deliverables/profiles_all_cases.csv : 上下面と厚み
study/phase10, study/phase30 : 最適化全履歴、最良実行可能形状、停止理由、検証
results/common_* : 全形状・両材質で同一の精密基準メッシュを使ったROI磁場
results/phase*_primary_* 等 : 形状ごとの独立再メッシュ検証

精度: 最適化はh=1/p3/n24。比較は同一保存基準メッシュh=.25/p4/n192。
L=4.8 mの有限空気領域、非線形許容値1e-11。独立再メッシュh=1/p3、.5/p4、.25/p4と
許容値1e-13も照合。Kelvin境界との無条件同等性は主張しない。
common_*のsolution.solは基準メッシュ座標の解である。固定ROI以外で評価するには
変形写像とModel.Bpを使う。単純にaxisym.Bを使わない。全体磁場図は独立物理メッシュから作成。
旧SHAPE_GRADIENT_NEXT_STAGE.jsonの説明にはD80/T5が残るが、参照するのは検証済みノットと節点だけ。
今回の実寸法・境界はstudy/conditions.jsonとinputs/D100_H25_T8_flat/reference.jsonを正とする。

再現: Python 3.11.9 / NGSolve 6.2.2608。詳細はrequirements-lock.txt。
既存プロジェクト内で最適化を再実行すると既存run保護で停止する。
新しい保存先への再現:
  python reproduce_regularized.py --destination C:\dev\h25_regularization_reproduction
このスクリプトは独立入力をコピーし、試験→勾配検証→10%→10%結果表示→30%→図の順で実行する。
現在の完成結果や元の非正則化プロジェクトを上書きしない。
保存済み結果から図だけ再生成する場合:
  python report_regularized.py

厚み分散は平均厚みの一様変化や上下面共通変形を抑えない。現在は背面・外周が固定されている。
厚みを滑らかにする傾斜・曲率罰則とは異なり、微細な振動を直接抑える項ではない。
材質データは実ロット・熱処理の保証値ではない。
