D20 ROI・固定λ・完全平坦形状からの再最適化

フォルダ: C:\dev\ngsolve_h25_roi20_flat_start_variance30
専用環境: C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe
Python 3.11.9 / NGSolve 6.2.2608。依存関係はrequirements-lock.txt。
旧D20とD25のプロジェクトを保全し、CAD・FEMM・ClassEは変更しない。

初期形状は全10係数が厳密にゼロ。前面z=0、背面z=-8、全半径で肉厚8 mm。
ROI D20/T3 mm、中心H25 mm。磁石と磁極D100、磁石厚10 mm、磁石z=-18～-8 mm。
係数範囲±4.5 mm、固定背面・外周肉厚8 mm。固定ROIは形状と一緒に動かない。
勾配<=1e-10 T/m、磁場下限なし。肉厚0・丸め誤差程度の0・負はrun全体の失敗。

λ=0.003692780068052225を引き継ぎ、初期肉厚分散ゼロから再較正しない。
「30%」は元の較正条件の名称であり、目的項の比率を常時30%に保つ意味ではない。
J_total=(高さ線形傾向除去後RMS_ppm/100)^2 + λ Var_dr(t)/(1 mm)^2。
実形状49節点・48直線区間の肉厚をdr/Rで一様積分する。面積重みなし。
平均肉厚・勾配の大きさ・曲率の罰則なし。各候補の中心磁場でppm正規化。

Gauss t∈[-1,1], q∈[0,1]のテンソル積で体積積分。
r=10sqrt((1-t^2)q), z=25+1.5t [mm]
w=π*100*1.5*(1-t^2)*wt*wq [mm^3]、総体積200π mm^3。
femm_N.csvは互換入力名。座標・重みだけを用い、Br/Bz列の0は仮置きでFEMM解ではない。

主材Sensors2024、感度材Ma2015の45#鋼B-Hを継承。
単調PCHIP H(B)、一貫接線、vacuum_c1外挿は元コードと同一。
N40の反跳透磁率・Hcは保存材料ファイルの値、磁化は+z方向。
SI単位、軸対称A_phi=r*uにより軸r=0の正則性を維持。
細分化円柱半径13 mm、z=21～29 mm。ROI全域は形状変位ゼロ。

最適化: SLSQP、h=1/次数3/n24、L=4.8 m、非線形許容値1e-11。
総目的ftol=1e-9、各実行上限120反復。100 ppm到達による早期停止なし。
optimize_flat20.pyは反復上限の場合だけ、履歴を保全して同条件で最大1回追加実行する。
他のエラーや肉厚失敗を追加実行で隠さない。追加が必要なら別途記録して診断する。
今回の候補選択に以前のD20解を混ぜない。以前のD20解は比較対象としてのみ使用する。

比較対象:
flat_initial : 完全平坦初期形状
previous_d20 : 以前のD20最終形状（D10最適解からの開始）
optimized_flat_start : 今回の平坦開始で得た最良実行可能形状
すべて同じD20 ROIとλで比較し、RMS・総目的・実形状の差から初期値依存を評価。
大域最適性は保証しない。精密メッシュでは前進解析を検証し、再最適化はしない。

精密条件: 全3形状・両材質で同じ保存基準メッシュh=.25/次数4/n192/L4.8。
独立物理メッシュの次数・細分化、非線形許容値、空気領域、積分点数を照合する。
以前のD20解7件と共通メッシュ解2件は、元の検証済みバイトを複製して再利用する。
同一性・条件・係数・メッシュ署名を検証し、過去の計算時間を今回へ加算しない。
再利用元と全ハッシュはverification/reused_results.json。
common_*のsolution.solは変形基準座標の解。ROI外ではModel.Bpと逆変形が必要。
全体磁場図には独立物理メッシュの解を使用する。
有限空気領域をKelvin境界と無条件に同等とは扱わない。

成果物:
deliverables/ROI20_flat_start_comparison.html : 画像埋め込み報告書
deliverables/comparison_same_D20_ROI.csv : 3形状・両材質の全指標
deliverables/profiles_same_D20_ROI.csv : 実形状座標と肉厚
deliverables/coefficients_and_bounds.csv : 係数・上下限への張り付き（番号は0始まり）
deliverables/optimization_history.csv : 総目的を含む反復履歴
study/optimization_summary.json : 停止理由・反復数・時間・射影勾配
study/final_summary.json : 初期値依存と全数値検証
verification/final_checks.json : 試験・固定λ・平坦開始・元データ保全の監査

新規フォルダへ再現:
  C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe reproduce_flat20.py --destination C:\dev\flat20_reproduction
試験→随伴検証→平坦開始最適化（必要なら継続）→精密検証→図表生成を行う。
確認済み初期条件図と旧D20比較解を継承する。既存プロジェクト内への出力は拒否する。
再生成した画像は納品前に実画素確認が必要。
保存結果から図だけ再生成:
  C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe report_flat20.py

初回・定常の前進時間は探索メッシュの条件。精密解析の時間は各結果に別記。
肉厚分散は曲率や細かな振動を直接罰しない。
二つの鋼材入力は実材料ロットの保証値や不確かさの上下限ではない。

Additional convergence procedure: validate_with_refinement.py preserves the initial h-pair result and conditionally runs refine_flat20_validation.py. For the flat shape only, the order-4 fine spatial mesh is loaded unchanged for an order-5 solve. Scalar RMS and residual-map tolerances remain 0.01 ppm and 0.02 ppm. Failed additional checks stop delivery. The original record is kept in study/validation_before_order_refinement.json.
