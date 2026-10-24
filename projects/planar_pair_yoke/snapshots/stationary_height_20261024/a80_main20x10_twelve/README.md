# A80主磁石20×10mm・12小磁石・停留点高さ25変数：上限70mm

最終候補 z=47.984833830 mm、独立coldの中心|B|=14.02638825 mT。
停止理由: Optimization terminated successfully。初期可行化を含むSLSQP反復26、状態評価28。
70 mm上限到達=False。有限探索範囲の局所解であり、最高停留点や大域最適の証明ではありません。
生FEM h=0.025 mmの全検証通過=True、近似設定変更の全検証通過=True。

## 原本と変更

原本: `C:\Users\shiro\Documents\Codex\2026-10-20\task-3\A80_main20x10_eight_inner_stationary_height17_upper70_20261024_043917`。前回A80・8個構成のcheckpoints/best.json（39.403506mm、28.262872mT）を読み取り、既存8個の角度と強度を初期化しました。追加4個は対応上段の磁化を引き継ぎました。上限を超えた丸め差最大1.2e-9だけを3へ投影し原値を保存しています。互換性のない旧メッシュ解はロードしていません。
物理変更は下段に4個の3mm角を追加することのみ。主磁石20×10mmとヨーク幅80mmは不変。評価点x=0、下限10mm、12角度と12強度0..3、平均磁場下限なし、固定本体・固定位置・主磁石固定です。
局所細密領域x±1.6mm,z10..71mmを維持。周囲の空気メッシュ領域x±50mmを維持しました。新メッシュに前回解を直接ロードせず、同じ磁化でcold再計算しました。旧高さと新構成の複数停留点はinitial_diagnosis.jsonに分けて記録しています。

主磁石: 左x[-40,-20],z[0,10]mm,+z磁化、右x[20,40],z[0,10]mm,-z磁化。ヨークx[-40,40],z[-5,0]mm（幅80mm）。
小磁石は全て3×3mm軸平行。N40 Hc969969A/m、recoil μr1.05、ma2015 PCHIP H(B)とvacuum_c1延長。2D Ay無限奥行き近似であり、有限60mmの3D結果ではありません。
主磁石の強度は1固定。小磁石s=0でもμr1.05領域を残します。強度3倍を製造可能なN40と主張しません。左右対称拘束はありません。
最小形状間隔1.5mm。角度0は+x、正角は+xから+z。番号1..8は前回と同一、9..12は今回追加の下段4個を左から並べています。配置は上下6個ずつです。

|番号|x mm|z mm|最終角deg|最終強度|
|---|---:|---:|---:|---:|
|1|-16.33333333|7.50|-72.83847945|3.000000000|
|2|-7.16666667|7.50|-49.81831841|3.000000000|
|3|7.16666667|7.50|49.81880788|3.000000000|
|4|16.33333333|7.50|72.83837554|3.000000000|
|5|-11.75000000|7.50|-65.27371697|3.000000000|
|6|11.75000000|7.50|65.27378742|3.000000000|
|7|-16.33333333|3.00|-67.12483805|3.000000000|
|8|16.33333333|3.00|67.12374106|3.000000000|
|9|-11.75000000|3.00|-75.86220112|3.000000000|
|10|-7.16666667|3.00|-68.99802723|3.000000000|
|11|7.16666667|3.00|68.99830747|3.000000000|
|12|11.75000000|3.00|75.86191766|3.000000000|

## 制約・微分と枝の追跡

目的は高さ最大化。gx=∂|B|/∂xとgz=∂|B|/∂zの独立等式を使います。勾配ノルム=0は使いません。
内部座標mx=s cosθ,mz=s sinθ、12個の円板mx²+mz²≤9とz/10。25物理変数と同じ可行集合で、s=0時の角度退化を避けます。
収束した非線形残差のAD接線を因数分解し、24本の直接陰的感度を解きます。随伴1本ではなく、全Newton履歴のADでもありません。
|B|近似はx±0.8mm9点4次多項式、z9..71mmを0.05mm間隔で評価し5次B-splineへ投影。節点間隔0.5mm、位置微分は解析的。新構成の初期候補高さと69mmでCartesian25方向と物理角度・強度方向を中央差分/Taylor照合しました。
最大方向相対差0.00016049%、Taylor次数=[1.9995742094902373, 1.9994360607329191, 1.999151309523965, 1.999813040174169]。
最適化前の拡張領域較正はresults/preoptimization_calibration.jsonに保存。後の結果に合わせて許容値を緩めていません。
生FEM物理許容値はgx=1.111774912,gz=1.805295332µT/mm。内部近似等式許容1e-9T/mm、SLSQP ftol1e-10、制約尺度1e-3T/mm。
非線形相対残差2e-14、最大55Newton。ゼロ磁場の数値非微分性を検出し、無言の分母クリップや物理的磁場下限は追加していません。
各SLSQP候補の根・Hessian・角度・強度・時間・可行性を保存。新構成で前回39.404mmに最も近い非零の縦極大を初期候補として、負の縦曲率の局所枝を追跡しました。形状変更前後の枝の一意性は証明していません。遠方の単なる低勾配を停留点と認定していません。
SLSQP途中には円板強度制約を超える候補が含まれますが、最良保存には強度・勾配の両方の可行性を要求しています。途中反復数と可行解数は同義ではありません。branch_history_audit.jsonに区別を残しました。

## 独立検証

最適化本体はorder3、全域h_factor0.65、境界±960mm、局所最大h0.143mm。
mesh_refinedは全域0.50、局所h0.110mm、境界±960mm。boundary_expandedは本体と同じh_factor0.65で境界だけ±1920mmへ変更した独立固定候補です。全てゼロからcold再求解、最適化再実行はしていません。
境界拡大は独立再メッシュを伴うため、差には離散化差も含まれ、純粋な境界誤差の厳密上限ではありません。基準に対する中心場差-14.982786µT、近似局所根の高さ差-0.000973838mm。最適化本体の条件や解を境界検証結果で置き換えていません。

|検証|DOF|中心mT|生FEM gx µT/mm|生FEM gz µT/mm|近似2D根z mm|
|---|---:|---:|---:|---:|---:|
|base|519,397|14.02638825|0.002027|-0.000353|47.98483382|
|mesh_refined|868,507|14.02617736|0.000273|0.001827|47.98490291|
|boundary_expanded|926,455|14.01140547|0.000888|-0.051671|47.98385998|

|検証|差分半幅mm|gx µT/mm|gz µT/mm|
|---|---:|---:|---:|
|base|0.025|0.002027|-0.000353|
|base|0.050|0.000435|0.001272|
|base|0.100|-0.000091|0.013423|
|base|0.200|0.000071|0.055140|
|base|0.400|-0.000150|0.225334|
|base|0.800|-0.000008|0.904950|
|mesh_refined|0.025|0.000273|0.001827|
|mesh_refined|0.050|0.000033|0.005629|
|mesh_refined|0.100|-0.000039|0.015853|
|mesh_refined|0.200|0.000299|0.058772|
|mesh_refined|0.400|0.000108|0.228661|
|mesh_refined|0.800|-0.000016|0.908404|
|boundary_expanded|0.025|0.000888|-0.051671|
|boundary_expanded|0.050|0.000582|-0.049055|
|boundary_expanded|0.100|0.000526|-0.036434|
|boundary_expanded|0.200|0.000683|0.004942|
|boundary_expanded|0.400|0.000523|0.175322|
|boundary_expanded|0.800|0.000608|0.854897|

大きな差分半幅には打切り誤差が含まれます。点制約の判定幅は事前指定の0.025mmであり、全差分幅が点制約許容値内とは主張しません。回復半幅/次数/節点0.25/標本0.025mmの比較、局所2D根、Hessianはfinal_validation_*.json参照。

|生FEM検証|x mm|z mm|gx µT/mm|gz µT/mm|
|---|---:|---:|---:|---:|
|base|-0.200|47.984834|-10.252643|-0.163263|
|base|0.000|47.984834|0.002027|-0.000353|
|base|0.200|47.984834|10.256421|-0.169488|
|base|0.000|47.784834|0.000037|10.422540|
|base|0.000|48.184834|-0.000399|-10.083282|
|mesh_refined|-0.200|47.984834|-10.251803|-0.166273|
|mesh_refined|0.000|47.984834|0.000273|0.001827|
|mesh_refined|0.200|47.984834|10.250371|-0.166234|
|mesh_refined|0.000|47.784834|-0.000114|10.428479|
|mesh_refined|0.000|48.184834|0.000281|-10.081620|
|boundary_expanded|-0.200|47.984834|-10.247944|-0.218432|
|boundary_expanded|0.000|47.984834|0.000888|-0.051671|
|boundary_expanded|0.200|47.984834|10.251787|-0.214032|
|boundary_expanded|0.000|47.784834|0.000091|10.376021|
|boundary_expanded|0.000|48.184834|0.000614|-10.133233|

上下の縦勾配と左右の横勾配の符号反転を確認します。中央線の70..71mm部分は固定解の診断用です。70mmを超える最適化は行っていません。

|鋼の標本|最大T|B-H表上限1.91T超過数/総数|超過標本率|
|---|---:|---:|---:|
|base|2.6015799|9856/53683|18.359630%|
|mesh_refined|2.6321504|17436/93429|18.662300%|
|boundary_expanded|2.6214232|8200/45171|18.153240%|

鋼三角形ごと7個の内部重心座標標本です。標本最大値は角部の厳密上限ではなく、超過標本率は面積重み付き割合ではありません。既存の表外延長則は変更していません。
原FEMと近似場は区別して表示しています。局所点制約が離散検証を通過しても、連続体で厳密ゼロと数学的に証明したものではありません。

## 参考ROIと時間

最終候補中心の10×2mm楕円は面積重み付き、一次傾斜未除去。平均14.17678423mT、平均基準RMS11110.83397ppm、標本p2p45293.72034ppm。
ROI均一度は今回の目的ではありません。50×200、100×400、160×640の面積積分を比較しました。図のppmは中心場正規化、RMSは平均場正規化です。
1 NGSolve/BLASスレッド、BELOW_NORMALをAGENTSの既定資源方針から継承しました。別条件での8スレッド改善はこの計測と混同しません。

|計時範囲|秒|
|---|---:|
|initial_total_s|136.505|
|initial_mesh_s|6.001|
|initial_nonlinear_s|123.735|
|gradient_validation_and_calibration_s|315.382|
|optimizer_total_s|1516.978|
|optimizer_nonlinear_s|927.531|
|optimizer_sensitivity_s|579.412|
|optimizer_other_s|10.035|
|final_base_checks_s|128.302|
|final_mesh_refined_checks_s|223.516|
|final_boundary_expanded_checks_s|228.667|
|mesh_refined_generation_s|9.560|
|boundary_expanded_generation_s|11.245|
|figures_and_PDF_s|52.554|
|final_figure_pass_s|52.554|
|local_profile_PNG_from_CSV_s|0.292|
|geometry_label_plot_s|1.339|
|previous_comparison_PNG_s|0.205|
|independent_PDF_render_s|1.177|

initial_totalにはmesh/初期cold/準備を含みます。optimizer_totalには下位のnonlinear/sensitivity/otherを含み、これらを二重加算しません。接続待ち・実装作業時間は含みません。検証・図は別計時です。
重複しない主要計測区間の合計は2625.720秒です。スクリプト準備・対話・未計測の起動時間は含みません。各区間と合計対象はsummary.jsonのtiming_totalsに明記しています。

## 保存と再現

原本全ファイルSHA256を開始時と終了時に照合。元結果/リポジトリは不変、push/外部転送/GPU/インストールなし。新成果のハッシュはartifact_manifest.json。Gitにバックアップしたという意味ではありません。
再実行は必ず新フォルダへコピーし、config/optimization.jsonのmesh_fileとinitial_solutionをコピー先に更新してください。メッシュ生成時はinitial_solution=null。旧メッシュの解は読込禁止です。
手順: prepare_initial.py → validate_extended_height25.py → optimize_height.py → prepare_initial.py --case mesh_refined / boundary_expanded → final_checks.py --case base / mesh_refined / boundary_expanded → make_trial_report.py → finalize_report.py。
今回の実行は逐次で、反復上限30を超えていません。最適化終了後に同じ実験フォルダで再開すると履歴を混在させるので、再開も別ケースにします。

- [前回・初期・最終比較](results/comparison.csv)
- [前回8個と今回12個の中央線・高さ比較](figures/previous_eight_vs_twelve.png)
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

Final bound handling: any numerical source-disk overshoot was projected back inside3 before saved final validation; intermediate infeasible SLSQP trials are not accepted final designs.

Previous A80 eight-magnet refined steel reference:13513/93429 samples above1.91 T; maximum2.5684468201 T. Counts are sample fractions, not area fractions.

Mesh provenance: all three meshes were generated for this twelve-magnet case before final_checks.py loaded them. The raw mesh_regenerated=false flag refers only to generation inside the final_checks invocation; see each meshes/*/mesh_metadata.json. No previous eight-magnet mesh or solution was reused.

Initial A80 native central-line sign-change candidates (grid dz=0.025mm, linear-interpolation estimates; low branches are not point-certified):
[
  {
    "z_mm": 12.317262952795662,
    "kind": "vertical_maximum",
    "B_interpolated_mT": 261.9307936308987,
    "bracket_mm": [
      12.3,
      12.325
    ]
  },
  {
    "z_mm": 32.74159658370937,
    "kind": "vertical_minimum_or_low_field_cusp",
    "B_interpolated_mT": 0.035684682628094544,
    "bracket_mm": [
      32.725,
      32.75
    ]
  },
  {
    "z_mm": 47.51133074387704,
    "kind": "vertical_maximum",
    "B_interpolated_mT": 15.604688976182127,
    "bracket_mm": [
      47.5,
      47.525
    ]
  }
]
