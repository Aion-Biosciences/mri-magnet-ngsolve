# A80主磁石20×10mm・8小磁石・停留点高さ17変数：上限70mm

最終候補 z=39.403506074 mm、独立coldの中心|B|=28.26287160 mT。
停止理由: Optimization terminated successfully。初期可行化を含むSLSQP反復18、状態評価18。
70 mm上限到達=False。有限探索範囲の局所解であり、最高停留点や大域最適の証明ではありません。
生FEM h=0.025 mmの全検証通過=True、近似設定変更の全検証通過=True。

## 原本と変更

原本: `C:\Users\shiro\Documents\Codex\2026-10-20\task-3\A60_stage1_eight_inner_stationary_height17_upper70_20261024_034110`。前回A60のcheckpoints/best.json（50.773674mm、6.013432mT）の磁化を正確に読み込みました。互換性のない旧メッシュ解はロードしていません。
物理変更は主磁石各10×10→20×10mm（外側へ10mmずつ延長）、ヨーク幅60→80mmのみ。評価点x=0、下限10mm、8角度と8強度0..3、平均磁場下限なし、固定本体・固定位置・主磁石固定です。
局所細密領域x±1.6mm,z10..71mmを維持。周囲の空気メッシュ領域をx±50mmへ広げ、A80形状を包含しました。新メッシュに前回解を直接ロードせず、同じ磁化でcold再計算しました。旧高さと新構成の複数停留点はinitial_diagnosis.jsonに分けて記録しています。

主磁石: 左x[-40,-20],z[0,10]mm,+z磁化、右x[20,40],z[0,10]mm,-z磁化。ヨークx[-40,40],z[-5,0]mm（幅80mm）。
小磁石は全て3×3mm軸平行。N40 Hc969969A/m、recoil μr1.05、ma2015 PCHIP H(B)とvacuum_c1延長。2D Ay無限奥行き近似であり、有限60mmの3D結果ではありません。
主磁石の強度は1固定。小磁石s=0でもμr1.05領域を残します。強度3倍を製造可能なN40と主張しません。左右対称拘束はありません。
最小形状間隔1.5mm。角度0は+x、正角は+xから+z。順序1..4は既存、5/6は追加上段、7/8は追加下段です。

|番号|x mm|z mm|最終角deg|最終強度|
|---|---:|---:|---:|---:|
|1|-16.33333333|7.50|-85.99768509|3.000000001|
|2|-7.16666667|7.50|-55.29278486|3.000000001|
|3|7.16666667|7.50|55.29242406|3.000000000|
|4|16.33333333|7.50|85.99752546|3.000000001|
|5|-11.75000000|7.50|-74.74543194|3.000000000|
|6|11.75000000|7.50|74.74522213|3.000000000|
|7|-16.33333333|3.00|-79.74722861|3.000000000|
|8|16.33333333|3.00|79.74734617|3.000000000|

## 制約・微分と枝の追跡

目的は高さ最大化。gx=∂|B|/∂xとgz=∂|B|/∂zの独立等式を使います。勾配ノルム=0は使いません。
内部座標mx=s cosθ,mz=s sinθ、8個の円板mx²+mz²≤9とz/10。17物理変数と同じ可行集合で、s=0時の角度退化を避けます。
収束した非線形残差のAD接線を因数分解し、16本の直接陰的感度を解きます。随伴1本ではなく、全Newton履歴のADでもありません。
|B|近似はx±0.8mm9点4次多項式、z9..71mmを0.05mm間隔で評価し5次B-splineへ投影。節点間隔0.5mm、位置微分は解析的。新構成の初期候補高さと69mmでCartesian17方向と物理角度・強度方向を中央差分/Taylor照合しました。
最大方向相対差0.00013560%、Taylor次数=[1.9992600830540943, 2.0001224258785526, 1.9993878176658928, 1.99943722027858]。
最適化前の拡張領域較正はresults/preoptimization_calibration.jsonに保存。後の結果に合わせて許容値を緩めていません。
生FEM物理許容値はgx=1.111774912,gz=1.805295332µT/mm。内部近似等式許容1e-9T/mm、SLSQP ftol1e-10、制約尺度1e-3T/mm。
非線形相対残差2e-14、最大55Newton。ゼロ磁場の数値非微分性を検出し、無言の分母クリップや物理的磁場下限は追加していません。
各SLSQP候補の根・Hessian・角度・強度・時間・可行性を保存。新構成で前回50.774mmに最も近い非零の縦極大を初期候補として、負の縦曲率の局所枝を追跡しました。形状変更前後の枝の一意性は証明していません。遠方の単なる低勾配を停留点と認定していません。
SLSQP途中には円板強度制約を超える候補が含まれますが、最良保存には強度・勾配の両方の可行性を要求しています。途中反復数と可行解数は同義ではありません。branch_history_audit.jsonに区別を残しました。

## 独立検証

最適化本体はorder3、全域h_factor0.65、境界±960mm、局所最大h0.143mm。
mesh_refinedは全域0.50、局所h0.110mm、境界±960mm。boundary_expandedは本体と同じh_factor0.65で境界だけ±1920mmへ変更した独立固定候補です。全てゼロからcold再求解、最適化再実行はしていません。
境界拡大は独立再メッシュを伴うため、差には離散化差も含まれ、純粋な境界誤差の厳密上限ではありません。基準に対する中心場差-26.196422µT、近似局所根の高さ差-0.001214645mm。最適化本体の条件や解を境界検証結果で置き換えていません。

|検証|DOF|中心mT|生FEM gx µT/mm|生FEM gz µT/mm|近似2D根z mm|
|---|---:|---:|---:|---:|---:|
|base|515,401|28.26287160|-0.000417|0.018477|39.40350607|
|mesh_refined|862,144|28.26262398|-0.004724|0.014939|39.40354017|
|boundary_expanded|920,956|28.23667518|-0.003064|-0.128201|39.40229143|

|検証|差分半幅mm|gx µT/mm|gz µT/mm|
|---|---:|---:|---:|
|base|0.025|-0.000417|0.018477|
|base|0.050|-0.000111|0.018477|
|base|0.100|0.000620|0.044705|
|base|0.200|-0.000215|0.151135|
|base|0.400|0.000705|0.576070|
|base|0.800|-0.000210|2.276271|
|mesh_refined|0.025|-0.004724|0.014939|
|mesh_refined|0.050|-0.002589|0.022434|
|mesh_refined|0.100|-0.002024|0.051454|
|mesh_refined|0.200|-0.001760|0.156148|
|mesh_refined|0.400|-0.002111|0.580224|
|mesh_refined|0.800|-0.002141|2.280890|
|boundary_expanded|0.025|-0.003064|-0.128201|
|boundary_expanded|0.050|-0.002503|-0.128201|
|boundary_expanded|0.100|-0.001559|-0.102441|
|boundary_expanded|0.200|-0.002281|0.003207|
|boundary_expanded|0.400|-0.001445|0.428280|
|boundary_expanded|0.800|-0.002307|2.128811|

大きな差分半幅には打切り誤差が含まれます。点制約の判定幅は事前指定の0.025mmであり、全差分幅が点制約許容値内とは主張しません。回復半幅/次数/節点0.25/標本0.025mmの比較、局所2D根、Hessianはfinal_validation_*.json参照。

|生FEM検証|x mm|z mm|gx µT/mm|gz µT/mm|
|---|---:|---:|---:|---:|
|base|-0.200|39.403506|-24.328604|-0.409421|
|base|0.000|39.403506|-0.000417|0.018477|
|base|0.200|39.403506|24.326024|-0.406306|
|base|0.000|39.203506|-0.001005|24.777617|
|base|0.000|39.603506|0.008011|-23.894247|
|mesh_refined|-0.200|39.403506|-24.331811|-0.402085|
|mesh_refined|0.000|39.403506|-0.004724|0.014939|
|mesh_refined|0.200|39.403506|24.326547|-0.409130|
|mesh_refined|0.000|39.203506|-0.002951|24.788525|
|mesh_refined|0.000|39.603506|-0.013797|-23.897192|
|boundary_expanded|-0.200|39.403506|-24.330511|-0.551588|
|boundary_expanded|0.000|39.403506|-0.003064|-0.128201|
|boundary_expanded|0.200|39.403506|24.322169|-0.548754|
|boundary_expanded|0.000|39.203506|0.001687|24.631078|
|boundary_expanded|0.000|39.603506|-0.006802|-24.037068|

上下の縦勾配と左右の横勾配の符号反転を確認します。中央線の70..71mm部分は固定解の診断用です。70mmを超える最適化は行っていません。

|鋼の標本|最大T|B-H表上限1.91T超過数/総数|超過標本率|
|---|---:|---:|---:|
|base|2.5392967|7622/53683|14.198163%|
|mesh_refined|2.5684468|13513/93429|14.463389%|
|boundary_expanded|2.5540507|6375/45171|14.113037%|

鋼三角形ごと7個の内部重心座標標本です。標本最大値は角部の厳密上限ではなく、超過標本率は面積重み付き割合ではありません。既存の表外延長則は変更していません。
原FEMと近似場は区別して表示しています。局所点制約が離散検証を通過しても、連続体で厳密ゼロと数学的に証明したものではありません。

## 参考ROIと時間

最終候補中心の10×2mm楕円は面積重み付き、一次傾斜未除去。平均28.61926949mT、平均基準RMS13036.53869ppm、標本p2p53126.04197ppm。
ROI均一度は今回の目的ではありません。50×200、100×400、160×640の面積積分を比較しました。図のppmは中心場正規化、RMSは平均場正規化です。
1 NGSolve/BLASスレッド、BELOW_NORMALをAGENTSの既定資源方針から継承しました。別条件での8スレッド改善はこの計測と混同しません。

|計時範囲|秒|
|---|---:|
|initial_total_s|145.960|
|initial_mesh_s|5.331|
|initial_nonlinear_s|136.559|
|gradient_validation_and_calibration_s|308.680|
|optimizer_total_s|821.993|
|optimizer_nonlinear_s|513.046|
|optimizer_sensitivity_s|301.012|
|optimizer_other_s|7.935|
|final_base_checks_s|134.319|
|final_mesh_refined_checks_s|295.599|
|final_boundary_expanded_checks_s|279.303|
|mesh_refined_generation_s|10.146|
|boundary_expanded_generation_s|6.768|
|figures_and_PDF_s|94.733|
|final_figure_pass_s|47.817|
|local_profile_PNG_from_CSV_s|0.276|
|independent_PDF_render_s|1.854|

initial_totalにはmesh/初期cold/準備を含みます。optimizer_totalには下位のnonlinear/sensitivity/otherを含み、これらを二重加算しません。接続待ち・実装作業時間は含みません。検証・図は別計時です。
重複しない主要計測区間の合計は2099.631秒です。スクリプト準備・対話・未計測の起動時間は含みません。各区間と合計対象はsummary.jsonのtiming_totalsに明記しています。

## 保存と再現

原本全ファイルSHA256を開始時と終了時に照合。元結果/リポジトリは不変、push/外部転送/GPU/インストールなし。新成果のハッシュはartifact_manifest.json。Gitにバックアップしたという意味ではありません。
再実行は必ず新フォルダへコピーし、config/optimization.jsonのmesh_fileとinitial_solutionをコピー先に更新してください。メッシュ生成時はinitial_solution=null。旧メッシュの解は読込禁止です。
手順: prepare_initial.py → validate_extended_height17.py → optimize_height.py → prepare_initial.py --case mesh_refined / boundary_expanded → final_checks.py --case base / mesh_refined / boundary_expanded → make_trial_report.py → finalize_report.py。
今回の実行は逐次で、反復上限30を超えていません。最適化終了後に同じ実験フォルダで再開すると履歴を混在させるので、再開も別ケースにします。

- [前回・初期・最終比較](results/comparison.csv)
- [最終角度と強度](results/optimal_magnets.csv)
- [条件図](figures/configuration_initial_final.png)
- [絶対磁束密度分布](figures/Bnorm_initial_final.png)
- [空間勾配分布](figures/spatial_gradient_initial_final.png)
- [中央線の生FEMと近似](figures/central_line_comparison.png)
- [停留点近傍の縦方向拡大](figures/stationary_local_profiles.png)
- [参考ROI ppm](figures/final_ROI_center_ppm.png)
- [反復履歴](figures/optimization_history.png)
- [図付きPDF](stationary_height_trial_report.pdf)

PNGの実表示結果とPDF独立再表示の可否はresults/visual_QA.jsonに記録します。診断曲線は両側確認用に71mmまで描き、70..71mmは探索外と明示しています。

### Numerical grading and material limits

The source-free local air strip extends to z=71 mm. The near-air half-width is 50 mm, containing the extended magnets and yoke. Its surrounding near-air
grading region extends to z=85 mm so that the strip remains contained. Both are
air with the same permeability; these are mesh subdivisions, not new physical
objects or a change to the outer boundary at +/-960 mm.

The inherited steel table ends at B=1.91 T and H=15000 A/m. Its vacuum_c1 extension
preserves the endpoint value and slope and approaches vacuum differential
reluctivity with a 0.05 T transition. The sampled counts in the table above are
not area fractions. A small number of samples outside the table does not prove
that the extrapolation has negligible effect. No alternate material-tail
optimization or measured-lot validation was performed in this trial.

The original files remain in place; their before/after hashes are recorded in
results/source_preservation_audit.json. Owned process completion is recorded in
results/execution_sessions.json. Saved-record branch checks are in
results/branch_history_audit.json. Local files are not backed up by a new Git push.

Previous A60 refined steel reference:847/70049 samples above1.91 T; maximum2.110633336 T. Counts are sample fractions, not area fractions.

Initial A80 native central-line sign-change candidates (grid dz=0.025mm, linear-interpolation estimates; low branches are not point-certified):
[
  {
    "z_mm": 14.022176583283885,
    "kind": "vertical_maximum",
    "B_interpolated_mT": 96.19888231548244,
    "bracket_mm": [
      14.0,
      14.025
    ]
  },
  {
    "z_mm": 25.248341096014123,
    "kind": "vertical_minimum_or_low_field_cusp",
    "B_interpolated_mT": 0.017762477086601836,
    "bracket_mm": [
      25.225,
      25.25
    ]
  },
  {
    "z_mm": 39.3117240425403,
    "kind": "vertical_maximum",
    "B_interpolated_mT": 27.821076021438635,
    "bracket_mm": [
      39.3,
      39.325
    ]
  }
]
