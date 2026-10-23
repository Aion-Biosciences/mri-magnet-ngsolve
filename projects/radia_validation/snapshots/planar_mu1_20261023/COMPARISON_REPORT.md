# Radia 5.3.3 と NGSolve：現行配置での固定磁化 2D 比較

2026-10-23 / Deer。**粗い比較と限定した診断を実行済み。API の適合と固定ヨークの再利用は確認できたが、精度は未収束であり、本番ソルバーの置換はまだ支持できない。**

本書が実行後の報告である。[準備時点の報告](PREPARATION_REPORT.md)と `inputs/case.json` の PREPARED_NOT_RUN は準備時の記録として残した。実際の実行許可は [execution_release.json](inputs/execution_release.json)、現在状態は [current_status.json](metadata/current_status.json)、数値の集約は [summary.json](results/summary.json) を参照。

## 結果と判断

| 計算 | 三角形 / 未知数 | ROI 平均 \|B\| mT | CV ppm | 中心 Bx mT | 中心 Bz mT | 中心 \|B\| mT |
|---|---:|---:|---:|---:|---:|---:|
| NGSolve FEM P2、粗い比較 | 2910 / 5897 | 56.905419 | 4780.584 | 56.928695 | 0.071865 | 56.928740 |
| Radia BDM1、鉄材 maxh 2 mm | 124 / 438 | 52.375444 | 2821.126 | 52.458611 | 0.157310 | 52.458847 |
| NGSolve FEM P3、同じメッシュの診断 | 2910 / 13210 | 56.850452 | 2628.393 | 56.879715 | 0.029879 | 56.879723 |
| Radia BDM1、鉄材 maxh 1 mm の診断 | 722 / 2296 | 55.366044 | 2569.937 | 55.419001 | 0.002534 | 55.419001 |

すべて同じ保存済み配置・6 磁石・固定磁化 μr=1 の結果。最後の2行は初回の差を切り分けるための小規模診断で、収束解とは扱わない。数値は [CSV](results/field_metrics.csv)、全40,000点のベクトル場・重み・中心値は各 run の NPZ に保存した。

| Radia − FEM | 初回：2 mm − P2 | 診断：1 mm − P3 |
|---|---:|---:|
| 平均場の差 | −4.529975 mT | −1.484408 mT |
| FEM 平均に対する平均場の相対差 | −7.960534% | −2.611075% |
| ベクトル場の面積加重 RMS 差 | 4.540871 mT | 1.487538 mT |
| 成分別の最大絶対差 | 5.414905 mT | 1.638691 mT |
| CV の差 | −1959.458 ppm | −58.456 ppm |
| 各自の平均で正規化した ppm 分布の RMS 差 | 3493.265 ppm | 754.056 ppm |

差は2つの未収束近似解の差であり、どちらかの真の誤差上限ではない。FEM の次数を変えるだけで CV が大きく変わり、Radia も鉄材の細分化で平均場が約3 mT変わった。CV の値が近くなっても、総 B や空間分布が一致したことにはならない。

![ROI 総磁場](figures/ROI_total_field.png)

図は表示のみ4点ごとに間引き、統計は全40,000点で計算した。カラースケールは4図で共通。

![ROI 中央水平線](figures/ROI_centerline.png)

中央水平線は保存済み求積点のうち z=18 mm の点から作った。FEM の要素境界での微分場の不連続も平滑化せず表示した。

## 同一条件に揃えた範囲

参照元は `C:\dev\ngsolve-magnet-design\projects\planar_pair_yoke\snapshots\a60_stage2_angle_x_height12_roi10_20261022`。初期 config の配置ではなく `results/final_parameters.csv` の最終配置を使用した。ヨーク x=[−30,30], z=[−5,0] mm、両端の10 mm主磁石2個、および内側5/3/3/5 mm磁石4個の**全6個**を含む。主磁石とヨークの接触も保持した。[完全な入力](inputs/case.json)と[形状図](inputs/geometry_preview.svg)に寸法・全頂点・磁化ベクトルを保存。

本番の磁石は `H=B/(μ0 μr)−Hc d`、μr=1.05、Hc=969969 A/m。したがって Br=1.279843943536132 T。本比較は **Br を保持して全磁石を μr=1** とし、固定 M と FEM の Hc をともに 1018467.45 A/m とした。元の Hc を据え置いて Br を変える比較ではない。本番 μr=1.05 の保存済み結果は真値や今回の比較値として使っていない。

鋼材は元の ma2015 の表、PCHIP **H(B)**、1.91 T以降の同じ C1 外挿（真空勾配へ移行、transition=0.05 T）。元の `material_law.py` を読み取りコピーし、FEM は同じ CF を使う。Radia 側はその H(B) を数値反転し `M(H)=B(H)/μ0−H` と割線 χ を与えた。反転の brentq 許容値は xtol/rtol=1e−13。標準 `PlanarSolve(bh_table=...)` の PCHIP B(H) に置換すると補間法が変わるため、本比較は同 API の下位実装 **`vim.PlanarDemagBody.solve_nonlinear`** を使用した。wheel の修正・monkeypatch はない。材料データの実測ロット適合性まで検証したものではない。

ROI は中心(0,18) mm、全幅10 mm・全厚2 mmの固定楕円。元の `t=r²` Gauss-Legendre 100点×角度400点の面積求積を共有し、`CV=10^6 sqrt(Σw(|B|−mean)^2)/mean`。一次傾斜除去・平均場下限・分母クリップはない。すべて2D無限奥行きであり、本番の有限3D奥行きやROI体積は定義していない。

Radia の空気中の場は **`B_total=μ0(H_PM + H_iron)`**。鉄材だけの反磁場を総場として扱っていない。主磁石とヨークが接触するので、固定磁石源には多角形各辺の一定磁荷の解析線積分を用いた。ソースCFを鉄材に射影し、ROI側も同じ解析式で加算する。独立128点Gauss辺積分との最大成分差は 1.63e−9 A/m（鉄材内・ROIの6点）、NGSolve CFとNumPy版の差は2.91e−11 A/m（鉄材内3点）。[source_preflight.json](runs/20261023T064754449729Z/source_preflight.json)に保存。

源だけの追加診断では、同じ FEM 幾何で鋼材の構成則だけを真空へ置き換え、6磁石の解析源場と比較した。FEM平均22.489565 mT、解析平均22.464790 mT。ベクトル RMS 差0.270805 mT（解析平均の1.20546%）であり、粗いP2 FEMの微分場はこの時点でも高精度参照ではない。解析源式の符号・単位確認と、粗いFEMの離散化誤差確認を区別する。

版固定ソースの追加指摘も確認した。今回 `planar_charges.magnet_field` / `magnet_field_cf` の点磁荷求積は呼んでおらず、ngauss=4/8/16/32スイープは行わなかった。既定ngauss=4の誤差を今回の差の原因とはしない。またROIには**全BDM係数 state を渡す `body.H_at(P,state)`**を使い、要素平均磁化 `result['M']` を `exterior_field` に渡す置換はしていない。元の構成則と総場の呼出経路は [材料・場経路の監査](results/material_audit_corrected.json)にも記録。

保存済み状態を使い、新しい非線形求解なしで材料応答も照合した。RadiaのHは `E[H_ext−Mm⁻¹ BᵀGBm]` から回復した投影局所場の要素平均。ここでBは電荷作用素で、磁束密度Bと表記が重なる。FEMは各鋼材三角形の内部7点（各1393点）で保存済み磁束密度を評価した。

| 保存状態での検査 | 結果 |
|---|---|
| Radia 2 mm：124要素の \|H\| 範囲 | 89.484–17324.250 A/m |
| 同：H→逆関数のB→元H(B) の最大絶対差 | 6.79e−9 A/m |
| Radia 1 mm：722要素の \|H\| 範囲 | 3.376–14685.415 A/m |
| 同：H→B→H の最大絶対差 | 3.07e−9 A/m |
| FEM P2/P3：保存B→元H(B)→Radia逆関数B の最大差 | 両方5.71e−14 T |
| FEMのnative CFと元Python H(B) の最大差 | 両方9.10e−13 A/m |
| Radia側のBでnative CFと元Python H(B) を比較 | 最大3.64e−12 A/m |

Radia 2 mmでは124要素中2要素の材料応答Bが表端1.91 Tを越え（最大1.92494 T）、同じC1尾部が使われた。Radia 1 mmは最大1.90427 T。FEMの標本最大はP2で1.75570 T、P3で1.73706 Tであり、これは角点の上限保証ではない。材料関数そのものの一致は確認できたが、**FEMの積分点での構成則と、Radiaの要素平均Hに基づく割線χの離散化は同じではない**。

監査の最初の集約では、NGSolveスカラーCFの配列形状(N,1)と(N,)の差がNxNへbroadcastされ、FEMの比較誤差2項目だけが誤集計された。保存配列を平坦化して再集計し、上表の値を確認した。未修正のrun JSONも残し、訂正理由・対象フィールドは `material_audit_corrected.json` に明記した。求解結果・場・CVは変更していない。

## 分割、境界、非線形収束

FEM は H1 P2（診断はP3）、界面 maxh=1.8 mm、鋼材2.6 mm、磁石3.2 mm、近傍空気4.8 mm、遠方空気100 mm。近傍空気の矩形境界の指定は12 mm。外側は元と同じ ±960 mm 正方形で Ay=0。Radia は鉄材だけのHDiv BDM1、空気メッシュ不要、2D開境界。有限FEM境界の感度はまだ分離していない。2Dと有限3Dのモデル差は今回には含まれない。

| 計算 | 非線形停止指標 | 反復数 | 線形条件 |
|---|---:|---:|---|
| FEM P2 | 1.32461e−13 | Newton更新8回 | sparsecholesky、line search |
| FEM P3 | 2.38838e−14 | Newton更新9回 | 同上 |
| Radia 2 mm | 6.44449e−8 | 24 | cg_tol=1e−10、cg_maxit=1500 |
| Radia 1 mm | 9.68437e−8 | 40 | 同上 |

FEM 指標は自由DOFでの残差ベクトルの Euclidean ノルムをゼロ初期解の残差ノルムで割った値。要求は1e−10。Radia は要素ごとの割線感受率に対する `||χ*(H)−χ||₂/||χ*(H)||₂`、要求1e−7。**両者は別の残差定義**で、場の誤差やCV誤差を直接表さない。全ケースで停止条件を満たしたが、今回の非線形許容値スイープは未実行。

ChargeGram は幾何に依存する。粗い鉄材は256電荷、19 dense block、低ランク0、0.500 MiB。1 mm診断は982電荷、94 dense block＋24低ランクblock、最大rank11、2.767 MiB（同じサイズの全面密行列換算7.357 MiB）。大きな全面密行列は作成していない。細分化診断には離散化の変更と圧縮の有無の変更が同時にあるため、2.61%差を圧縮誤差と断定できない。H行列の既定パラメータを使い、圧縮だけを切り分けたROI誤差試験は未実行。空気領域を省ける利点と、鉄材の非局所作用素のメモリ・近似誤差は別の問題である。

## 固定ヨークの再利用と時間

同じ粗い body に、内側左端磁石の**形状とMをともに+0.25°回転し、xを+0.1 mm平行移動**した源を与え直した。これは実装確認用の1回の摂動で、最適化候補の探索ではない。

- 変更前からの総Bの最大成分差は247.189607 μT。非線形状態も変更された。
- 同じ変更条件を新規bodyで計算した場と、再利用bodyの場は40,000 ROI点＋中心で最大差0 T（保存精度）。
- 元の源条件へ戻すと元の場へ最大差0 Tで戻った。平均場は52.375444 → 52.261153 → 52.375444 mT。
- 候補間の非線形状態を初期値に渡す warm start は使っていない。固定幾何のGramや射影用逆行列は再利用する。線形CGは一つの非線形求解の内部では前反復の値を初期値に使う。
- [変更入力](runs/20261023T065031279744Z/changed_source_case.json)、[全場](runs/20261023T065031279744Z/reuse_update_fields.npz)、[結果](runs/20261023T065031279744Z/result.json)を保存。再読込した .vol を用いるため、この診断の基準場と初回場は約1e−10 Tだけ異なるが、比較対は同じ再読込メッシュ同士である。

| 処理区間 | 実測秒 | 試行・範囲 |
|---|---:|---|
| Radia 2 mm：鉄材メッシュ | 0.00334 | 1回 |
| 同：源CF構築 | 0.00144 | 初回1回 |
| 同：body構築 | 0.13481 | 初回1回、Gram等を含む |
| 同：射影 / 非線形求解 / 全ROI＋中心 | 0.00708 / 0.46809 / 0.27315 | 初回合計0.74832、CF・body構築を除く |
| 同じbody・同じ源の再評価 | 1.67897 / 1.72735 / 1.74224 | 3回、各回射影＋求解＋全ROI、場は初回と一致 |
| FEM P2：メッシュ / setup / 求解 / ROI | 0.14349 / 0.01869 / 0.98640 / 0.08931 | 1回、合計1.23790 |
| FEM P3：メッシュ / setup / 求解 / ROI | 0.07754 / 0.01224 / 1.70478 / 0.09244 | 1回、合計1.88700 |
| Radia 1 mm：body構築 | 3.86395 | 1回、メッシュ生成時間は別計測なし |
| 同：CF / 射影 / 求解 / 全ROI | 0.00319 / 0.06368 / 10.49056 / 1.13282 | 各1回 |
| 源変更：既存bodyでの再評価 | 1.66978 | CF＋射影＋求解＋全ROI、1回 |
| 同じ源変更：新規body構築 / 評価 | 0.31422 / 1.63186 | 評価区間は上行と同じ、1回 |

タイマーは Python `perf_counter`。上記の区間はimport・ログ/NPZ保存を除く。初回と再評価に大きな時間差があり、その原因は同定していない。**再利用でbody構築を省けることは確認したが、再評価自体が速くなったとは主張しない。** ソルバー間の精度・DOF・仕事量が揃っておらず、単発値でもあるので速度倍率は算出しない。基礎試験の28–32 ms / 約3.8 msは3点評価・小形状の別区間であり、本結果に外挿しない。

## 実行時間、メモリ、他プロセス負荷

NGSolve側の性能測定終了を親タスクが確認した後、2026-10-23 06:47:54 UTCに実行解除。ソルバーは逐次、NGSolve/BLAS 1スレッド、BELOW_NORMAL。32論理CPUホスト。1 GiB RSS・180秒の停止ガードに到達せず、3 runともexit code 0。

| run | プロセス全体wall | 最大プロセス群RSS（サンプリング） | worker OS記録の最大working set | worker OS最大commit | ホスト全CPU負荷の標本平均 / 最大 |
|---|---:|---:|---:|---:|---:|
| 初回＋同条件再評価3回＋FEM P2 | 9.886秒 | 158.262 MiB | 153.980 MiB | 422.602 MiB | 7.21% / 10.7% |
| 源だけ・FEM P3・Radia 1 mm・源更新診断 | 27.800秒 | 189.395 MiB | 184.770 MiB | 454.559 MiB | 8.71% / 21.9% |
| 保存状態の材料監査（新たな非線形求解なし） | 6.827秒 | 182.094 MiB | 204.973 MiB | 379.793 MiB | 8.29% / 12.5% |

プロセス群RSSはWindows venv launcherと子Pythonを合計し約0.1秒ごとに監視、負荷・フェーズは約0.5秒ごとに記録した。workerのOS peakは累積peak、RSS群はサンプリングpeakなので定義が違う。commitは物理RAM常駐量ではない。空きRAMの観測最小は初回30.84 GiB、診断31.01 GiB、材料監査30.13 GiB。材料監査のOS peakには上記の一時的なNxN集計も含まれる。

他プロセスのCPU差分は前後とも生存して読み取り可能なものに限る。診断で記録できたのは pwsh.exe 0.03125 CPU秒、材料監査では0.015625 CPU秒。初回の生ログにはPID0 Idleが混入していたため、集約では除外した。短命プロセス・権限で読めないものは漏れるので、GUIタスクの無負荷やベンチマークの隔離は証明していない。各runに `host_load.json`、`process.json`、`run.log` があり、[負荷とRSS図](figures/host_load_memory.png)も保存した。

## 環境、出典、既存データの保全

隔離環境 `../radia_validation_20261023/.venv` の Python 3.12.13、Radia 5.3.3、NGSolve/Netgen 6.2.2608 を使用。既存プロジェクトの環境は変更していない。wheel METADATA が2608を要求し、READMEの2607より優先した。wheel SHA256は `0e2a43900f6b7331dd3bc4a2aa8ba917545e9dc56be50514de840b5e66d34f23`、対応ソースは `9ffb933fe933153fa51831b223ee45d5d2eae90e`。配布メタデータ・wheel・ソース・依存関係・ライセンスは [基礎検証報告](../radia_validation_20261023/REPORT.md)とその保存資料にある。ライセンス表記は `Apache-2.0 AND LicenseRef-ESRF-Radia AND MIT AND MPL-2.0`。古典的ESRF Radiaだけの仕様に基づく評価ではない。

参照した元ファイル13点は、準備時のSHA256・作業コピー・実行後の元ファイルSHA256がすべて一致した。[source_integrity_after_run.json](metadata/source_integrity_after_run.json)が証拠。これは読んだファイルの確認範囲であり、元プロジェクト全ファイルを走査した監査ではない。既存環境や保存済み結果への書き込み、Git commit/push、外部へのデータ送信は行っていない。

途中報告で近傍空気のmaxhが未適用と誤認したが、保存した元スクリプトには既に `SetDomainMaxH(2, 0.0048)` の指定があり、前後SHA256は同一だった。意味を変える修正や追加求解は行わず、誤認を訂正した。確認用コピーは `metadata/historical_scripts/` に残した。

## 実行済み・失敗・未実行と採用範囲

| 項目 | 状態と意味 |
|---|---|
| 公式小角柱、符号・SI単位・遠方場・剛体変換 | 基礎試験で実行済み。角柱軸上解析解との差1.39e−17 T。詳細は基礎報告 |
| 現行配置を基にした μr=1 の総B/CV比較 | 実行済み。処理の失敗なし。精度一致・収束の認定は未達 |
| 固定ヨークbodyの再利用と条件更新 | 実行済み。新規bodyと全ROIで一致、元へ戻す操作も一致 |
| 同一BH法則 | コピーした H(B)を保った経路で実行済み。保存状態の応答まで照合。標準bh_tableへの置換なし |
| 監査集約の失敗 | 配列broadcastによる2項目の誤集計を保存配列から修正。元データ・訂正記録を保持。物理求解失敗ではない |
| 2D全6体の μr=1.05 相互結合 | 未実行。基礎試験で2D CoupledBodyは非対応エラー。無理な迂回なし |
| 単独2D磁石のrecoil | 基礎試験で `vim.Solve(..., mu_r=1.05, B_r=...)` は動作済み。2D recoil全般が不可という意味ではない |
| 12変数最適化、全成分の有限差分勾配 | 未実行。今回の一つの姿勢摂動は勾配精度検証ではない |
| この2D非線形CVの剛体位置・回転随伴/AD | 未検証。密度随伴や3D形状随伴の存在から対応済みとは判断しない |
| 候補の並列実行・GPU・性能倍率 | 未実行。1スレッド逐次のみ |
| 外部境界・メッシュ/次数・圧縮・反復許容値の十分な収束分離 | 未実行。今回の限定診断のみ |

当面は**固定磁化近似に限った別手法による照合・併用の候補**が妥当。Radia自身がNGSolveに依存するので、完全に独立したライブラリによる検証ではない。粗い候補探索への利用も可能性はあるが、候補順位がメッシュやμr差で変わらないことは未検証。μr=1.05本番の代替は、2D複数体recoilの経路と精度検証が残る。

次段階を行うなら、まず同じ μr=1 モデルでROI近傍FEMメッシュと鉄材Radiaメッシュの収束を個別に調べ、FEM外部境界感度・Radia圧縮精度を分ける。その後、μr=1.05と1のモデル差を現行FEMで評価する順序が必要。本番結果を変更する作業や大規模探索は本段階では実施していない。

## 再現と保存物

保存先：`C:\Users\shiro\Documents\Codex\2026-10-23\task\radia_ngsolve_compare_mu1_prepare_20261023`。

- [初回run](runs/20261023T064754449729Z/result.json)：入力、環境、源検査、Radia/FEM場、mesh/solution、反復履歴、時間・メモリ・負荷。
- [診断run](runs/20261023T065031279744Z/result.json)：源だけ、次数変更、鉄材細分化、源更新・復元、新規bodyとの比較。
- [材料監査run](runs/20261023T070216017717Z/result.json)と[訂正済み集約](results/material_audit_corrected.json)：保存状態ごとのH-B応答、場経路の確認。
- `scripts/`：`comparison_support.py`、`fem_backend.py`、`run_comparison.py`、`diagnostics.py`、`launch_after_release.py`、`audit_saved_material.py`、後処理 `correct_material_audit_summary.py` / `summarize_results.py`。
- `reference/`：参照元の読み取りコピー。`inputs/`：単位付き入力、形状、実行解除記録。`results/`：集約JSON/CSV。`figures/`：PNG 3点。
- [基礎試験数値の補足](../radia_validation_20261023/REPORT_ADDENDUM.md)：3.28 ppmのノルム、分割数、28–32 ms / 3.8 msの区間と試行数。3.28 ppmは面積平均磁化ベクトルの相対Euclidean差であり、ROI場誤差ではない。

再実行すると新しいrunフォルダを作り、既存runは上書きしない。実行は必要なときに手動で行う。現在のrelease記録は今回許可に対応するため、別の性能測定と重なる時期には実行しない。

```powershell
# この比較フォルダを作業ディレクトリとする。
& '..\radia_validation_20261023\.venv\Scripts\python.exe' -B scripts\launch_after_release.py
& '..\radia_validation_20261023\.venv\Scripts\python.exe' -B scripts\launch_after_release.py diagnostics.py
& '..\radia_validation_20261023\.venv\Scripts\python.exe' -B scripts\launch_after_release.py audit_saved_material.py
# 後処理のみ。保存されたrunを読み、求解しない。
& '..\radia_validation_20261023\.venv\Scripts\python.exe' -B scripts\correct_material_audit_summary.py
& '..\radia_validation_20261023\.venv\Scripts\python.exe' -B scripts\summarize_results.py
```

`prepare_case.py` は準備時状態を再生成してreleaseをfalseに戻すので、再現のために不用意に再実行しない。診断と後処理スクリプトは上記の保存済みrun IDを明示しており、新規runを対象にする際は作業コピー側の参照を更新する。

最終のファイルSHA256一覧は `metadata/execution_manifest.json`。報告のリンク・スクリプト構文・実行終了コード・元ファイル保全は `metadata/final_check.json` に記録。
