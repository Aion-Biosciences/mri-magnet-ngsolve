# 8小磁石・停留点高さ17変数：上限70 mmの継続試行

最終候補 z=50.773673604 mm、独立coldの中心|B|=6.01343206 mT。
停止理由: Optimization terminated successfully。初期可行化を含むSLSQP反復28、状態評価29。
70 mm上限到達=False。有限探索範囲の局所解であり、最高停留点や大域最適の証明ではありません。
生FEM h=0.025 mmの全検証通過=True、近似設定変更の全検証通過=True。

## 原本と変更

原本: `C:\Users\shiro\Documents\Codex\2026-10-20\task-3\A60_stage1_eight_inner_stationary_height17_upper45_20261023_193638`。修正後のcheckpoints/best.json（45mm、10.669869649mT）を正確に読み込みました。失敗した1mm節点近似の解は初期値に使っていません。
物理変更は評価点高さ上限45→70mmのみ。評価点x=0、下限10mm、8角度と8強度0..3、平均磁場下限なし、固定本体・固定位置・主磁石固定です。
前回と同じ局所細密幅x±1.6mmをz10..71mmへ延長。新メッシュに前回解を直接ロードせず、同じ磁化でcold再計算しました。前回best.solのコピーは由来保全専用です。

主磁石: 左x[-30,-20],z[0,10]mm,+z磁化、右x[20,30],z[0,10]mm,-z磁化。ヨークx[-30,30],z[-5,0]mm。
小磁石は全て3×3mm軸平行。N40 Hc969969A/m、recoil μr1.05、ma2015 PCHIP H(B)とvacuum_c1延長。2D Ay無限奥行き近似であり、有限60mmの3D結果ではありません。
主磁石の強度は1固定。小磁石s=0でもμr1.05領域を残します。強度3倍を製造可能なN40と主張しません。左右対称拘束はありません。
最小形状間隔1.5mm。角度0は+x、正角は+xから+z。順序1..4は既存、5/6は追加上段、7/8は追加下段です。

|番号|x mm|z mm|最終角deg|最終強度|
|---|---:|---:|---:|---:|
|1|-16.33333333|7.50|-79.22718115|3.000000000|
|2|-7.16666667|7.50|-50.64858218|3.000000000|
|3|7.16666667|7.50|50.64859904|3.000000000|
|4|16.33333333|7.50|79.22705141|3.000000000|
|5|-11.75000000|7.50|-68.34793223|3.000000000|
|6|11.75000000|7.50|68.34786544|3.000000000|
|7|-16.33333333|3.00|-82.62357698|3.000000000|
|8|16.33333333|3.00|82.62325709|3.000000000|

## 制約・微分と枝の追跡

目的は高さ最大化。gx=∂|B|/∂xとgz=∂|B|/∂zの独立等式を使います。勾配ノルム=0は使いません。
内部座標mx=s cosθ,mz=s sinθ、8個の円板mx²+mz²≤9とz/10。17物理変数と同じ可行集合で、s=0時の角度退化を避けます。
収束した非線形残差のAD接線を因数分解し、16本の直接陰的感度を解きます。随伴1本ではなく、全Newton履歴のADでもありません。
|B|近似はx±0.8mm9点4次多項式、z9..71mmを0.05mm間隔で評価し5次B-splineへ投影。節点間隔0.5mm、位置微分は解析的。45mmと69mmでCartesian17方向と物理角度・強度方向を中央差分/Taylor照合しました。
最大方向相対差0.00017161%、Taylor次数=[2.0001445137116467, 1.9992650405427694, 2.0014508428754145, 1.9994964701535929]。
最適化前の拡張領域較正はresults/preoptimization_calibration.jsonに保存。後の結果に合わせて許容値を緩めていません。
生FEM物理許容値はgx=1.111774912,gz=1.805295332µT/mm。内部近似等式許容1e-9T/mm、SLSQP ftol1e-10、制約尺度1e-3T/mm。
非線形相対残差2e-14、最大55Newton。ゼロ磁場の数値非微分性を検出し、無言の分母クリップや物理的磁場下限は追加していません。
各SLSQP候補の根・Hessian・角度・強度・時間・可行性を保存。負の縦曲率の前回45mm枝を継続しました。遠方の単なる低勾配を停留点と認定していません。
SLSQP途中には円板強度制約を超える候補が含まれますが、最良保存には強度・勾配の両方の可行性を要求しています。途中反復数と可行解数は同義ではありません。branch_history_audit.jsonに区別を残しました。

## 独立検証

最適化本体はorder3、全域h_factor0.65、境界±960mm、局所最大h0.143mm。
mesh_refinedは全域0.50、局所h0.110mm、境界±960mm。boundary_expandedは本体と同じh_factor0.65で境界だけ±1920mmへ変更した独立固定候補です。全てゼロからcold再求解、最適化再実行はしていません。
境界拡大は独立再メッシュを伴うため、差には離散化差も含まれ、純粋な境界誤差の厳密上限ではありません。基準に対する中心場差-12.392611µT、近似局所根の高さ差-0.002979901mm。最適化本体の条件や解を境界検証結果で置き換えていません。

|検証|DOF|中心mT|生FEM gx µT/mm|生FEM gz µT/mm|近似2D根z mm|
|---|---:|---:|---:|---:|---:|
|base|464,497|6.01343206|0.000526|0.000858|50.77367360|
|mesh_refined|763,432|6.01318855|0.000228|0.008111|50.77401587|
|boundary_expanded|875,047|6.00103945|0.001199|-0.059435|50.77069370|

|検証|差分半幅mm|gx µT/mm|gz µT/mm|
|---|---:|---:|---:|
|base|0.025|0.000526|0.000858|
|base|0.050|0.000150|0.001445|
|base|0.100|0.000012|0.006432|
|base|0.200|0.000053|0.023011|
|base|0.400|0.000010|0.090737|
|base|0.800|0.000046|0.361220|
|mesh_refined|0.025|0.000228|0.008111|
|mesh_refined|0.050|0.000228|0.008664|
|mesh_refined|0.100|-0.000154|0.012854|
|mesh_refined|0.200|-0.000265|0.029766|
|mesh_refined|0.400|-0.000141|0.097600|
|mesh_refined|0.800|-0.000156|0.368090|
|boundary_expanded|0.025|0.001199|-0.059435|
|boundary_expanded|0.050|0.000765|-0.058469|
|boundary_expanded|0.100|0.000611|-0.053378|
|boundary_expanded|0.200|0.000606|-0.036889|
|boundary_expanded|0.400|0.000567|0.030875|
|boundary_expanded|0.800|0.000616|0.301324|

大きな差分半幅には打切り誤差が含まれます。回復半幅/次数/節点0.25/標本0.025mmの比較、局所2D根、Hessianはfinal_validation_*.json参照。

|生FEM検証|x mm|z mm|gx µT/mm|gz µT/mm|
|---|---:|---:|---:|---:|
|base|-0.200|50.773674|-4.022290|-0.064786|
|base|0.000|50.773674|0.000526|0.000858|
|base|0.200|50.773674|4.021948|-0.066385|
|base|0.000|50.573674|-0.000035|4.089826|
|base|0.000|50.973674|-0.000087|-3.952813|
|mesh_refined|-0.200|50.773674|-4.021002|-0.059058|
|mesh_refined|0.000|50.773674|0.000228|0.008111|
|mesh_refined|0.200|50.773674|4.020430|-0.059603|
|mesh_refined|0.000|50.573674|0.000396|4.097615|
|mesh_refined|0.000|50.973674|-0.000624|-3.947129|
|boundary_expanded|-0.200|50.773674|-4.020410|-0.123335|
|boundary_expanded|0.000|50.773674|0.001199|-0.059435|
|boundary_expanded|0.200|50.773674|4.022742|-0.126807|
|boundary_expanded|0.000|50.573674|0.000322|4.030175|
|boundary_expanded|0.000|50.973674|0.000532|-4.012362|

上下の縦勾配と左右の横勾配の符号反転を確認します。70mmを越える近傍点は固定候補の局所診断であり、探索上限を拡大した最適化ではありません。

|鋼の標本|最大T|B-H表上限1.91T超過数/総数|超過標本率|
|---|---:|---:|---:|
|base|2.0998363|493/39333|1.253400%|
|mesh_refined|2.1106333|847/70049|1.209154%|
|boundary_expanded|2.1093827|483/33474|1.442911%|

鋼三角形ごと7個の内部重心座標標本です。標本最大値は角部の厳密上限ではなく、超過標本率は面積重み付き割合ではありません。既存の表外延長則は変更していません。
原FEMと近似場は区別して表示しています。局所点制約が離散検証を通過しても、連続体で厳密ゼロと数学的に証明したものではありません。

## 参考ROIと時間

最終候補中心の10×2mm楕円は面積重み付き、一次傾斜未除去。平均6.07234736mT、平均基準RMS10156.57088ppm、標本p2p41384.07500ppm。
ROI均一度は今回の目的ではありません。50×200、100×400、160×640の面積積分を比較しました。図のppmは中心場正規化、RMSは平均場正規化です。
1 NGSolve/BLASスレッド、BELOW_NORMALをAGENTSの既定資源方針から継承しました。別条件での8スレッド改善はこの計測と混同しません。

|計時範囲|秒|
|---|---:|
|initial_total_s|128.487|
|initial_mesh_s|5.531|
|initial_nonlinear_s|116.668|
|gradient_validation_and_calibration_s|244.785|
|optimizer_total_s|1519.154|
|optimizer_nonlinear_s|1094.325|
|optimizer_sensitivity_s|415.174|
|optimizer_other_s|9.655|
|final_base_checks_s|134.691|
|final_mesh_refined_checks_s|216.633|
|final_boundary_expanded_checks_s|260.610|
|mesh_refined_generation_s|9.409|
|boundary_expanded_generation_s|10.433|
|figures_and_PDF_s|40.962|
|local_profile_PNG_from_CSV_s|0.291|

initial_totalにはmesh/初期cold/準備を含みます。optimizer_totalには下位のnonlinear/sensitivity/otherを含み、これらを二重加算しません。接続待ち・実装作業時間は含みません。検証・図は別計時です。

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

The source-free local air strip extends to z=71 mm. Its surrounding near-air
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
