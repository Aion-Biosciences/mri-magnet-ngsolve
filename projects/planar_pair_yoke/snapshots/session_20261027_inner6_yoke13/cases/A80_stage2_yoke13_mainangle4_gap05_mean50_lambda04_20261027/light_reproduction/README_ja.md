# 4角度最適化と有限奥行き60/80 mm検証

外側20×10 mm主磁石・切削ヨークを連動。外側下角x±40 mm、内側下角z0、接触面追従。
中央ヨーク厚13 mm（上面0、底面−11 mm）。α=7～asin(.5)度、外端ヨーク残厚≥3 mm、全幅≤90 mm、意図した接触以外の隙間≥0.5 mm。
内側6磁石の中心は固定、3対の本体と磁化を同時回転。全磁石はN40基準強度1固定。
ROIは全幅15×全高3 mm楕円、中央ヨーク上面からz35 mm。
J=(面積重み付き一次平面除去残差分散+.4×一次傾斜分散)/実際の平均|B|²。
2Dでは平均≥50 mTを必須とした。3Dは同一最終設計を奥行き60/80 mmへ押出した検証のみで再最適化なし。
3DのROIはy0中央断面の参照楕円の面積統計であり、体積統計ではない。50 mTは3Dの必須条件ではない。

## 結果
外側α=30.0000000000度。内側左→右角度[deg]=[-103.61084516922531, 29.721891433740026, 120.76099046658818, -120.76099046658818, -29.721891433740026, 103.61084516922531]。
2D中心=49.928434319 mT、平均=50.113397210 mT。
目的RMS:初期=10426.291912→最終=9757.888169 ppm（同じλ=.4）。
終了理由={"reason": "PRACTICAL_FEASIBLE_STAGNATION: best feasible objective unchanged through seven completed evaluations; recent objective spread below0.2%, line search near active mean constraint. Stop at next evaluation boundary and independently verify retained best feasible candidate. Strict KKT not certified.", "strict_KKT_passed": false}。厳密KKTや大域最適性の証明ではない。
2D cold/fine/拡大外境界で50 mTと残差を独立確認。詳細はindependent_validation.json。
3D p3/p4と外境界拡大の感度、差分刻みの比較は各summary3d.json。

## 保存と再現
NGSolve6.2.2608 / Python3.11.17。EC2環境は変更していない。
最適化中心24スレッド＋外角差分2本×24（最大72 vCPU）、独立検証8スレッド/プロセス、BLAS1。
code/run_four.py が初期整合・最適化・独立検証を担当。既存出力を上書きしないため、再実行は新しい空の作業フォルダへコードと入力だけを複製する。
初期値を再現する場合は config/case.json と source を用いて initial→optimize→validate。
最終形状は output/final_configuration.json、最適変数は results/selected_candidate.json、履歴はresults/history.json。
3Dコードはverification3d_60,verification3d_80、各config/case3d.jsonは実際の最終形状・磁化を持つ。
field/meshを含む完全保存先（Deer）: C:\Users\shiro\Documents\Codex\2026-10-26\task-2\A80_stage2_yoke13_mainangle4_gap05_mean50_lambda04_20261027\remote_snapshot
同じファイルのEBS保存先: /mnt/ngsolve/experiments/A80_stage2_yoke13_mainangle4_gap05_mean50_lambda04_20261027
全ファイルのサイズ/SHA256: heavy_and_all_remote_files_sha256.json。原本1273ファイル不変を確認。
軽量ZIPにはコード、設定、変数、履歴、ROI数値、検証値を含み、密な全域場・meshは完全保存先に保持する。

## 精度・材料の留保
材料則・Brを変更していない。45#鋼の公表B-H入力は購入材料ロットの実測同定ではない。
最終点1.91 T超は既存C1外挿（遷移0.05 T）を用いる。1.91 Tは物理的な硬い飽和上限ではない。
2D残差目標2e-14。既存の5e-14上限による丸め床受理は残差停滞＋微小補正＋ROI不変の全条件を満たす場合のみで、原目標達成と区別。
外角差分はh=.1度、前ケースでh=.05との感度一致を確認済みの同じ実装を使用し、定例検査は省略。上端では2次片側差分。
3D軸勾配はx=y=0の符号付き局所d|B|/dz（h=.1mm）で、断面ROI一次フィットgzとは別の量。
外端残厚3 mmは設計上の幾何ガードであり、機械強度・加工公差の保証ではない。
EC2はユーザー指示により稼働維持。停止操作なし。

## 最終候補の選び直し
最適化の生の終点は外境界拡大で50mT未満になったため採用しなかった。履歴の既評価点から場の余裕がある最良候補を選び直し、cold/細分/外境界の全条件を再確認した。閾値50mTは変更していない。生の終点、未達の検証、選択根拠はresults/*raw*とfeasibility_selection.jsonに保存。

ROI高さ走査は20〜50mm、1mm刻み。各高さで同じ15×3mm楕円の平均・一次fitを再計算し、除去後/前RMSをppmとmTで保存。最適化対象は固定z35mmのみ。
