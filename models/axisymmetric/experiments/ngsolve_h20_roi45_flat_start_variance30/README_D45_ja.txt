D45/T3/H20 平坦開始最適化・3形状の同一ROI比較

実行環境: Python 3.11.9、NGSolve 6.2.2608。
専用既存環境: C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe
インストール済み厳密バージョンは requirements-lock.txt。
NGSolve公式: https://ngsolve.org/installation.html

条件:
D100磁石/磁極、磁石厚10、磁極外周厚8、背面z=-8、磁石z=-18..-8 mm。
初期前面z=0を基準に固定ROI D45/T3/H20 mm。N40は+z磁化。
Sensors2024 45#主材料、Ma2015感度。軸対称、SI単位。
各候補の|B|から体積重み付き高さ線形傾向を除き、各候補中心磁場でppm化。
J=(RMS_ppm/100)^2+λ*実際の区分線形肉厚の一様dr/R分散/(1mm)^2。
λ=.003692780068052225を継承固定。「30%」は以前の較正名で、今回の比率ではない。
係数10個はすべてゼロから開始、各±4.5mm。比較用旧D35最適解は初期値ではない。
高さ勾配<=1e-10 T/m。勾配大きさ罰則・磁場下限なし。非正/丸めゼロ肉厚はrun停止。
SLSQP ftol=1e-9。1段階120反復到達時のみ同条件・全段階最良実行可能点から継続。
100ppm早期停止なし。探索 h1/p3/L4.8m/n>=96、非線形許容値1e-11。
最終精度はstudy/final_summary.jsonの全6ケース共通値を参照。

ファイル:
run_d45.py             平坦開始・同条件継続・最良実行可能点選択
preflight_d45.py       D45固有の平坦/旧D35形状の積分点収束
validate_d45.py        h/次数/非線形許容値/空気領域/積分/勾配/共通対独立メッシュ
gradient_d45.py        固定ROI/候補中心正規化を含む最終随伴勾配検証
precompute_known_d45.py 旧形状のD45再評価と共通細密解析（最適化と並行可能）
finalize_d45.py        試験・条件・目的関数・保全・軸正則性の監査
report_d45.py          図8枚・全評価点CSV・自己完結HTML生成
audit_d45_delivery.py  実画素目視後だけ実行、PNG/HTML同一バイトと構文を記録
study/conditions.json 正式条件
baseline/previous_D35.json 旧D35最適形状・由来・ハッシュ、比較専用
deliverables/D45_H20_flat_start_comparison.html 最終報告
deliverables/all_physical_evaluation_points.csv 6ケースの同一物理点/体積重み/Br/Bz/|B|/残差ppm
verification/         条件図の最適化前QA、単体試験、数値検証、保全、図QA

再現（既存フォルダ上書きは禁止）:
& 'C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe' reproduce_d45.py --destination 'C:\dev\ngsolve_d45_reproduction_new'
このスクリプトは新しい独立ディレクトリを要求し、現在と保護対象配下を拒否する。
入力/材料/係数/較正値/基底/必要な共通参照メッシュを複写して検証と最適化を順番に実行。
旧D35物理解が利用可能なら保全SHA一致を確認して新D45点に再評価。利用できなければ新規解析。
既存のスカラーRMS値は再利用しない。旧共通変形解をD45へ外挿しない。
旧メッシュのROI細分範囲と新D45細密共通メッシュとの差を検証し、必要ならD45独立メッシュ再解析。
主検証とprecompute_known_d45.pyを同時実行しない（同じ保存先の衝突を防ぐ）。
条件図は初回実画素QA済みの同一内容を保存し、再現でもSHA確認してから最適化する。
新しい最終画像は実画素確認後にaudit_d45_delivery.pyを実行する。Library登録は別処理。
全複製再実行は今回行っていない。ソースの構文検査と実解析・各検証のログは保存した。

検証基準:
h/次数と領域倍増: RMS差<.01ppmかつ残差分布の体積重みRMS差<.02ppm。
共通対独立: RMS差<.02ppmかつ残差分布差<.05ppm。
非線形許容値: RMS差<.001ppm。ROI積分192→384と探索n→384: RMS差<.01ppm。
未達の中間結果を削除せず、必要な追加次数・新メッシュの検証で最終判定。
最終勾配: 中心/2次片側差分の刻み列、誤差閾値2e-7+1e-3*|随伴値|と誤差減少。
有限空気領域でありKelvin境界との無条件同等性は主張しない。
主材料の局所最適化、細密メッシュは前進検証。細密再最適化/大域最適性/実ロット保証は未実施。

保全:
旧D35/H40/H25各プロジェクトの全ファイル集合・SHAを照合。
既存FEMM/ClassE/CADプロセス・ファイルは変更しない。COMを使用しない。
inputs内femm_*.csvは歴史的なファイル名の積分点コンテナであり、ゼロのBr/Bz列はFEMM解ではない。
initial_model.femはN40材料値の取得元で、D45幾何の解ではない。
図は全て数値解析から生成。Library IDはdeliverables/library_delivery_status.jsonに保存。
