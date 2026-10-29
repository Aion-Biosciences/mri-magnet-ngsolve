# 今回の引き継ぎ準備の検証結果

- D05対応ケース、z40補正後初期角、最終z35採用角を照合。
- 初期形状・材料・磁化一致テスト: 最大頂点差7.11e-15 mm。変更対象ROI40→35 mmを保持。
- dry-run、依存import、40 Pythonファイル構文検査に成功。
- 元の値/勾配分離モックとscaled-variable連鎖則テストに成功（FEMなし）。
- 初期/cold/p5/outerの保存ROI再集計は既存値と丸め誤差内で一致。
- 材料係数の極小unit-cubeテスト: native B誤差8.88e-16 T、native AD微分相対差2.57e-12。
- p5保存mesh/potentialを独立フォルダからWindowsで読込成功、DOF=1,771,576。
- 軸B成分最大差2.44e-15 mT、ROI平均差-2.49e-12 mT、目的RMS差-1.61e-8 ppm。
- 保存データのマップと軸グラフを再生成し、2 PNGとも元とSHA256一致。
- 新規run作成とstatus読み取りを確認。packaging_smokeは準備のみでFEM未開始。
- コピー元113件は不変・SHA256一致。秘密鍵/トークン/認証補助を含まず、実行コードに旧ケース絶対パス依存なし。
- 初回の絶対パス検査は検査器自身の検索文字列を誤検出。検索式の記述を修正し再検査済み。数値コードの不具合ではない。

実施環境: Deer Windows、Python3.11.9、NGSolve/Netgen-mesher6.2.2608、NumPy2.4.6、SciPy1.17.1。
軽量確認は1 NGSolve thread、BLAS1。原本FEM検証はEC2で実施済みの記録を収録し、今回新しい大規模FEM/最適化は実行していない。
Linux手順は相対パスとプラットフォーム分岐を確認したが、新プロジェクトをLinuxで実行する追加試験は未実施。
GPU性能・GPUメモリ・GPU数値等価性は未検証。GPU導入、EC2操作、Git操作なし。

記録: validation/*smoke*.json、project_audit.json、runs/packaging_smoke/validation/case_change_test.json。
