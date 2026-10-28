# 4角度最適化と有限奥行き60/80 mm検証

外側20×10 mm主磁石・切削ヨークを連動。外側下角x±40 mm、内側下角z0、接触面追従。
α=7～asin(.25)度、外端ヨーク残厚≥3 mm、全幅≤85 mm、意図した接触以外の隙間≥0.5 mm。
内側6磁石の中心は固定、3対の本体と磁化を同時回転。全磁石はN40基準強度1固定。
ROIは全幅15×全高3 mm楕円、中央ヨーク上面からz35 mm。
J=(面積重み付き一次平面除去残差分散+.4×一次傾斜分散)/実際の平均|B|²。
2Dでは平均≥50 mTを必須とした。3Dは同一最終設計を奥行き60/80 mmへ押出した検証のみで再最適化なし。
3DのROIはy0中央断面の参照楕円の面積統計であり、体積統計ではない。50 mTは3Dの必須条件ではない。

## 結果
外側α=14.4775121859度。内側左→右角度[deg]=[-70.02347778237393, -5.5522255422486415, 106.46160151352301, -106.46160151352301, 5.5522255422486415, 70.02347778237393]。
2D中心=55.084812342 mT、平均=55.396180605 mT。
目的RMS:初期=12707.269545→最終=11962.277144 ppm（同じλ=.4）。
終了理由={"reason": "Optimization terminated successfully", "SLSQP_success": true, "strict_KKT_passed": false, "estimated_scaled_projected_Lagrangian_inf": 0.0001210771112897933, "mean_multiplier_estimate": 0.0, "note": "Outer gradient is finite difference; no rigorous strict-KKT claim."}。厳密KKTや大域最適性の証明ではない。
2D cold/fine/拡大外境界で50 mTと残差を独立確認。詳細はindependent_validation.json。
3D p3/p4と外境界拡大の感度、差分刻みの比較は各summary3d.json。

## 保存と再現
NGSolve6.2.2608 / Python3.11.17。EC2環境は変更していない。
最適化中心24スレッド＋外角差分2本×8、独立検証8スレッド/プロセス、BLAS1。
code/run_four.py が初期整合・最適化・独立検証を担当。既存出力を上書きしないため、再実行は新しい空の作業フォルダへコードと入力だけを複製する。
初期値を再現する場合は config/case.json と source を用いて initial→optimize→validate。
最終形状は output/final_configuration.json、最適変数は results/selected_candidate.json、履歴はresults/history.json。
3Dコードはverification3d_60,verification3d_80、各config/case3d.jsonは実際の最終形状・磁化を持つ。
field/meshを含む完全保存先（Deer）: C:\Users\shiro\Documents\Codex\2026-10-26\task-2\A80_stage2_mainangle4_yoke3_gap05_mean50_lambda04_20261027\remote_snapshot
同じファイルのEBS保存先: /mnt/ngsolve/experiments/A80_stage2_mainangle4_yoke3_gap05_mean50_lambda04_20261027
全ファイルのサイズ/SHA256: heavy_and_all_remote_files_sha256.json。原本318ファイル不変を確認。
軽量ZIPにはコード、設定、変数、履歴、ROI数値、検証値を含み、密な全域場・meshは完全保存先に保持する。

## 精度・材料の留保
材料則・Brを変更していない。45#鋼の公表B-H入力は購入材料ロットの実測同定ではない。
最終点1.91 T超は既存C1外挿（遷移0.05 T）を用いる。1.91 Tは物理的な硬い飽和上限ではない。
2D残差目標2e-14。既存の5e-14上限による丸め床受理は残差停滞＋微小補正＋ROI不変の全条件を満たす場合のみで、原目標達成と区別。
外角差分はh=.1度、初期h=.05との感度一致を確認。上端では2次片側差分。
3D軸勾配はx=y=0の符号付き局所d|B|/dz（h=.1mm）で、断面ROI一次フィットgzとは別の量。
外端残厚3 mmは設計上の幾何ガードであり、機械強度・加工公差の保証ではない。
EC2はユーザー指示により稼働維持。停止操作なし。
