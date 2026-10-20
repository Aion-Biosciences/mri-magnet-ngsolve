D100磁極・ROI D50/T3/H18：平坦8 mmからの固定λ形状最適化

場所: C:\dev\ngsolve_h18_roi50_flat_start_variance30
Python: C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe
Python 3.11.9、NGSolve 6.2.2608。依存版は requirements-lock.txt。

磁石・磁極直径100 mm、磁石z=-18..-8 mm、磁極背面z=-8 mm、外周前面z=0固定。
ROIはD50/T3/H18 mmの固定回転楕円体。形状係数10個すべて0で開始し、各±4.5 mm。
目的関数: (線形高さ傾向除去後RMS_ppm/100)^2 + .003692780068052225 × 厚さ分散/(1 mm)^2。
厚さ分散は実際の48区分直線形状の一様dr/R積分。λは固定、再較正なし。
非正勾配制約、磁場下限なし、非正厚さは全体停止。100 ppm早期停止なし。
前回D45/H20形状は比較専用。保存済み物理場は、新ROI、新中心磁場で再評価。

主な成果物:
deliverables/D50_H18_flat_start_comparison.html — 図を埋め込んだ報告書
study/final_summary.json — 指標、収束判定、時間、材料感度
deliverables/all_physical_evaluation_points.csv — 共通点のBr/Bz/|B|/残差ppm
deliverables/comparison_same_D50_H18_ROI.csv、profiles_same_D50_H18_ROI.csv
verification/final_checks.json — 保全、目的関数、形状、試験監査
verification/visual_qa.json、deliverables/library_delivery_status.json — 画素確認とLibrary ID

再現は新しい空の保存先を指定:
& 'C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe' '.\reproduce_d50_h18.py' --destination 'C:\dev\ngsolve_h18_roi50_reproduction'
既存フォルダと保全対象への出力は禁止。元フォルダの結果は上書きしない。
preflight → 82単体試験 → 随伴検証と最適化 → メッシュ/次数/許容値/領域/積分検証 → 監査 → 図作成の順。
NGSolve/BLAS 1スレッド、解析プロセス1つ、Windows低優先度。シム電源レビューを優先。
再現時の自動Library保存はなし。全図の実画素を確認してから登録する。
一式の完全な二度目の計算は今回未実施。再現コードは構文と保護条件を確認。

SHAPE_GRADIENT_NEXT_STAGE.json は既存形状基底の入力であり編集しない。
次段階計画は NEXT_STAGE_GRADIENT_PLAN.json に別保存。
有限空気領域を倍増検証するがKelvin境界との無条件の同等性は主張しない。
主材料Sensors2024とMa2015は公表曲線による感度例で、調達ロットの実測誤差範囲ではない。
CAD、既存FEMM、ClassE、他の最適化プロジェクトは変更しない。

今回の3形状比較はNGSolveの比較。inputs内femm_*.csvの名称は継承した評価点形式で、Br/Bzはゼロのプレースホルダ。FEMM計算結果ではない。initial_model.femはN40値の読み取り元であり、新D50/H18の幾何形状ではない。
N40: recoil mur=1.05、Hc=969969 A/m、Br=1.279843943536132 T、+z磁化。
