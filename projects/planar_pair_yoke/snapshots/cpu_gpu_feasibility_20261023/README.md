# NGSolve CPU・GPU・3D移行のローカル実測資料

作成日: 2026-10-23 UTC。対象: A60・第2段階・角度/高さ/横位置12変数、ROI 10×2 mm の保存済み最終参照メッシュ。

**まずCPU並列化が有効だった。** Deer の同じ313,594自由度・同じ40,000 ROI点・同じ非線形残差基準で、前進計算と完全な12変数勾配の評価は **223.319秒 → 32.239秒（6.927倍）**。1スレッド/TaskManagerなしと8スレッド/TaskManagerありの比較である。今回のA100実測値はない。現行NGSolveはGPU APIをimportできるが、実際はhost backendで、CUDA/MPIを無効にしたビルドだった。

数値計算はすべて独立した調査コピーで逐次実行した。元run全338ファイルとコピーしたコード・条件31ファイルのSHA-256一致を確認。最適化反復、3D求解、インストール、認証変更、Lambda起動、外部送信、commit/pushは行っていない。

## 1. 結論を支える本番サイズの比較

| 項目 | 1スレッド、TaskManagerなし | 8スレッド、TaskManagerあり |
|---|---:|---:|
| 自由度 / 三角形要素数 | 313,594 / 69,530 | 同一 |
| 評価時間（前進＋目的＋勾配） | 223.318953 s | 32.239438 s |
| 評価前の準備 | 5.089367 s | 2.190033 s |
| Newton更新回数 | 3 | 3 |
| 最終相対残差 | 7.67515e-15 | 7.57147e-15 |
| RMS | 2543.467783577 ppm | 2543.467783576 ppm |
| ROI平均 | 55.962323726113 mT | 55.962323726113 mT |
| 目的用ROI評価のみ | 0.003676 s | 0.003849 s |
| NPZ＋解ファイル出力（評価時間外） | 0.150753 s | 0.161193 s |
| プロセスCPU時間 | 215.375 s | 232.141 s |
| ピーク常駐ワーキングセット | 0.630108 GiB | 0.665821 GiB |
| ピークprivate commit | 1.205227 GiB | 2.720993 GiB |
| 他の処理の平均CPU負荷推定 | 0.765論理コア | 0.806論理コア |
| 独立プロセスでの反復測定数 | 1 | 1 |

private commitは確保した私有メモリの指標であり、同時にRAMに常駐した量ではない。OSのプロセスピーク値と0.1秒周期のRSS/private標本を両方保存した。ピークにはimport、準備、評価、出力が含まれる。3Dの疎行列分解メモリをこの2D値から自由度比例で予測してはいけない。

精度差は、8スレッドから1スレッドを引いて以下のとおりだった。

- ROI全点Bx/Bzの最大絶対差: 9.15934e-16 / 9.05871e-16 T。
- ROI磁場ベクトルの相対L2差: 9.29697e-15。
- RMS差: −1.82035e-9 ppm、平均磁場差: −1.38778e-17 T。
- p2p差: −1.33859e-8 ppm。
- 12成分勾配の相対L2差: 2.12526e-11。角度を1 rad、位置を1 mm単位にそろえて比較。最大絶対差はこのスケールで3.91671e-17。
- 各設定の随伴勾配と接線感度による勾配の相対L2差: 3.57e-13 / 2.80e-13。
- 過去の保存解とのRMS差: 3.264e-9 / 1.443e-9 ppm。物理条件・目的・許容誤差は変えていない。

これは同一離散化の数値一致確認であり、新しい3Dモデルの検証や新規のFD/Taylor検証ではない。既存12変数ケースのFD/Taylor記録は原本のまま保全した。

測定条件はFP64、H1次数3、外境界±960 mm、従来BH則、非線形残差閾値2e-14、BLAS1スレッド、BELOW_NORMAL優先度。NumPyとSciPyのOpenBLAS実行時getterでも1スレッドを確認。8スレッドはNGSolveの実際のGetNumThreads()値を保存している（原コード由来policyメタデータには既定1という記述も残るため、上位のactive_NGSolve_threadsを参照する）。

同じaccepted_029解からaccepted_030の設計を評価した。過去の接線予測子はシリアライズされていないため復元せず、両設定とも3 Newton更新となった。元最適化の最後の評価は予測子を使い2更新だった。したがって6.927倍を30反復全体の短縮率と断定しない。

import/メッシュ読込/ROI作用素/形状場/式の構築を準備時間として分離した。数値ウォームアップを除外していない。CPU affinityは固定せず、32論理CPU上でOSが割り当てた。ホストuser+system CPU時間から自プロセスCPU時間を引いた量を壁時間で除して競合負荷を推定した。他プロジェクトの内容やプロセス名は収集していない。平均負荷は両測定で近く、強い継続的競合は見えないが、短いバースト負荷、周波数変動、P/Eコア割当の影響までは除けない。各1回なので信頼区間や一般保証は付けない。

[本番タイミング図 PNG](figures/production_cpu_profile.png) / [PDF](figures/production_cpu_profile.pdf) /
[全比較 CSV](results/benchmark_comparison.csv) / [精度差 JSON](results/final_summary.json)

## 2. 新規計測で分離できた内訳

同一の本番サイズ。秒。以下は互いに重複しない評価内部の時間である。

| 処理 | 1 thread | 8 threads |
|---|---:|---:|
| 形状変形・非干渉/メッシュ品質評価 | 0.068723 | 0.068174 |
| 状態残差＋Newton line search残差 | 60.580523 | 7.670263 |
| 状態の整合接線行列組立（3回） | 69.684565 | 8.901072 |
| 状態行列の疎Cholesky分解（3回） | 5.499826 | 2.643418 |
| 状態の線形補正解（3回） | 0.425712 | 0.138578 |
| 勾配用の収束点接線行列組立（1回） | 23.033081 | 3.003186 |
| 勾配用の疎Cholesky分解（1回） | 1.811727 | 0.856592 |
| 目的RHS作成＋随伴解（1回） | 0.150126 | 0.056364 |
| 12本の残差パラメータ微分評価 | 60.290006 | 8.426338 |
| 予測子用12本の磁場接線解 | 1.688087 | 0.395114 |
| ROI目的・中心・標本p2p | 0.003676 | 0.003849 |
| その他（縮約、コピー、ログ等） | 0.082901 | 0.076490 |
| 合計 | **223.318953** | **32.239438** |

状態残差、状態/勾配の接線組立、パラメータ微分の要素計算は1スレッドの**95.64%**、8スレッドでも**86.85%**。1スレッドの行列分解は計7.312秒（3.27%）で、今回の主要な律速ではない。これは313k自由度の2D問題での結果であり、3Dで分解や前処理が律速にならないとは意味しない。

新規計測では本番メッシュ生成を再実行していない。保存メッシュをSHA一致確認してコピーした。形状変形に使う調和拡張場の準備は約0.49秒、ROI作用素構築は約0.86秒だった。歴史的な再メッシュ時間は次節に分けてある。

[処理内訳 CSV](results/production_timing_components.csv) /
[1 thread raw JSON](results/production_1_noTM_load/result.json) /
[8 threads raw JSON](results/production_8_TM_load/result.json)

## 3. 過去の最適化ログの集計（今回の再実行ではない）

元runは30受理反復・56目的/勾配評価・7回再メッシュ・8参照メッシュ。停止は30反復上限で、収束達成ではない。最適化区間は11,001.509秒＝183.359分。自由度は参照メッシュごとに312,316〜315,286。

| 元ログの項目 | 56評価合計 | 1評価平均 | 実際の内容 |
|---|---:|---:|---|
| state_s | 5317.580 s（88.626分） | 94.957 s | 非線形残差、接線組立、分解、補正、line search、status |
| factor_s | 1425.669 s（23.761分） | 25.458 s | 勾配用接線組立＋分解 |
| adjoint_s | **8.415 s** | **0.150 s** | 目的RHS＋随伴の逆作用素適用 |
| shape_partial_and_contraction_s | 3620.383 s（60.340分） | 64.650 s | 12残差微分＋縮約＋12磁場接線解＋予測子コピー |
| ROI_s | **0.188463 s** | **0.003365 s** | 40,000点の目的用ROI評価、中心、標本p2p |
| 評価内のその他 | 4.291 s | 0.0766 s | 形状品質確認等の差分 |
| 評価合計 | 10376.527 s | 185.295 s | 上記の合計 |

**8.415秒は随伴1回ではなく56評価の合計。** factor_sも線形解だけではない。原ログの集約タイマーから過去の要素評価と接線解をさらに分解したと主張せず、前節の新規計測で役割を切り分けた。

7回の再メッシュ/cold rebaseは合計542.623秒。その内訳はメッシュ生成26.756秒、cold状態計算508.482秒、残り約7.385秒。8回の参照準備で別途記録されたメッシュ読込2.438秒、ROI作用素13.038秒、調和形状場6.641秒。最適化総時間との差60.243秒は式構築、optimizer管理、チェックポイント/ログ等の未分離分で、すべてをI/Oとは呼べない。

RHSや形状導関数は磁場状態の収束点で計算する。数学的役割は以下のとおり。

- 非線形残差 R(u,p)=0、K=∂R/∂u、目的微分 q=∂J/∂u。
- 随伴: Kᵀλ=q。現行モデルのKは対称なので同じ分解を使う。
- 各パラメータの残差微分 R_p を評価し、勾配 −λᵀR_p を求める。
- さらに du/dp=−K⁻¹R_p を12本求め、次の評価のwarm start予測子に保存する。
- 12本は**磁場解の各パラメータ感度**であり、調和メッシュ変形問題ではない。
- gradient(tangents=False)でも12本は実行される。tangents=Trueは勾配一致検算を追加するだけ。
- したがって随伴方式でも、現行コードの勾配処理全体が線形解1本だけになるわけではない。

コード根拠: [shape_adjoint.py](case_copy/code/shape_adjoint.py) の _build_map、_build_form（約112〜136行）、metrics（188〜190行）、gradient（199〜211行）。
ROI_sは密な全体分布図やROI画像描画を含まない。元図生成全体の独立ログは21.709秒で、評価点作成と描画/保存を完全分離した値ではない。ROI作用素の準備13.038秒も0.188秒の外側。初期/勾配検証2618.279秒、最終検証398.819秒も最適化183.359分とは別区間であり、内包する評価時間との二重加算はしない。

[元ログ集計 JSON](results/saved_timing_breakdown.json) /
[元ログ集計コード](scripts/summarize_saved_run.py)

## 4. Compile・Diff・ネイティブJITの確認

現行コードは既に residual integrand.Compile() と integrand.Diff(p).Compile() を使う。接線は同じ残差formのAssembleLinearization(u)。状態変数uで何度もsymbolic Diffして高階の接線式を作る実装ではない。

小規模コピーの式構築だけを測定し、最適化や追加の状態求解は行わなかった。

| 項目 | 実測 |
|---|---:|
| 12回のsymbolic Diff構築合計 | 0.004913 s |
| 13回の通常Compile合計 | 0.009961 s |
| 残差のcompiled steps | 320 |
| 角度微分のcompiled steps | 540 ×4 |
| 高さ/横位置微分のcompiled steps | 465 ×8 |

Diffの式構築は参照メッシュの準備時に行い、毎評価で再構築しない。compiled stepsは均一な計算量の単位ではないが、各微分式が残差より大きいことを示す。12個の別formをApplyするので、F、detF、逆行列、材料係数等の共通計算をform間で毎回共有できているとはいえない。通常Compileは各式内部の実行順序を整理するが、12form横断の評価キャッシュではない。構築時間は小さく、今回重要なのは毎評価の12微分式の要素積分60.29秒である。

未適用という前提ではなかったため、通常Compileを外す追加求解は実施しなかった。通常Compileによる追加速度向上を今回の成果として主張しない。目的/勾配の一致は現行Compileを保持したCPU比較で確認済み。

realcompile=TrueはC++ネイティブJITで、通常Compileとは異なる。現Python環境にはngscxx.bat/ngsld.batがあるが、同梱ラッパが指定するVisual Studio 2022 Communityのvcvarsall.batとC:/Python311/includeは存在しなかった。現在PATHからcl/clang/g++は見つからない。cmake/ninjaは存在する。PC全体に別のコンパイラが一切ないとは断定しないが、同梱ラッパをそのまま利用できる準備は確認できない。コンパイル試行、導入、PATH/設定変更は行っていない。

通常Compileとnative JITの区別は[公式CoefficientFunction解説](https://docu.ngsolve.org/latest/i-tutorials/unit-1.2-coefficient/coefficientfunction.html)に基づく。AssembleLinearizationの前進AutoDiffとsymbolic Diffの木の膨張の区別は[NGSolve開発者の説明](https://forum.ngsolve.org/t/slow-assembling-of-linear-and-bilinear-forms-using-assemble/3166)と整合する。これらの一般例の速度を今回の速度予測へ転用していない。

[診断 JSON](results/compile_audit.json) /
[診断コード](scripts/audit_compile.py) /
[ネイティブJIT準備状況](results/additional_readonly_evidence.json)

## 5. 小規模スレッド試験

同じ物理配置/材料/境界、粗い26,002自由度・5,738三角形のスモーク。各設定を別プロセスで測り、各2回をcold start。すべて10 Newton更新。除外した数値ウォームアップはない。

| NGSolve threads / TaskManager | 各回時間 s | 平均 s |
|---|---|---:|
| 1 / なし | 26.399、26.811 | 26.605 |
| 1 / あり | 44.722、46.523 | 45.622 |
| 4 / あり | 11.439、12.022 | 11.731 |
| 8 / あり | 6.151、6.706 | 6.429 |

粗メッシュRMSは2618.941993 ppmで、同じ粗メッシュの設定間では一致した。本番メッシュの2543.467784 ppmと同精度とは扱わない。最初の小規模試験は競合CPU負荷の積算をまだ記録していないため、探索的な傾向確認。1 thread＋TaskManagerの遅延の原因は未特定で、TaskManagerが常に遅いとの結論は出さない。

同一スレッド設定の適用範囲を守る必要がある。SetNumThreadsだけではなくTaskManagerの対象領域を明示して計測した。今回は本番で8 threadsを有力候補と確認したが、30 vCPUのLambdaでも8が最適とは限らない。

## 6. Deerと想定Lambdaノード

| 項目 | Deerで確認 | ユーザー提示Lambdaプラン |
|---|---|---|
| CPU | i9-14900KF、24物理/32論理 | 30 vCPU、実CPU型/共有条件未確認 |
| ホストRAM | 63.851 GiB | 200 GiB |
| GPU | RTX 5090 | A100 SXM4 ×1 |
| VRAM | nvidia-smi 32607 MiB ≈31.843 GiB | 表示40 GB |
| SSD | 今回の比較に必要な測定は未実施 | 0.5 TiB |
| 料金 | 対象外 | 1.99 USD/時（提示画像の値） |
| 複数ノード同時利用 | 対象外 | 未確認 |

DeerのOSはWindows build26200/25H2。OS API/レジストリの製品名はWindows 10 Homeと返るため、名称だけで判断しない。Python3.11.9、NGSolve/Netgen6.2.2608、git build v6.2.2608-0-g37cb7f904、NumPy2.4.6、SciPy1.17.1。

GPUドライバ610.88、nvcc13.2（V13.2.51）、GPU compute capability12.0は確認できた。一方、実NGSolveはUSE_CUDA=False。ngsolve.gpuのimportは成功するもののbackend='host'、device='GPUDevice CPU reference'。HasGPUDevice()もhostでtrueになるためCUDA使用の判定には使えない。ngscudaファイルが存在してもCUDAビルドとは限らない。

GPU import時の警告:
> ngsolve.ngscuda is present but could not be loaded: ngscuda was imported, but CUDA support is not enabled in this build of NGSolve.

Netgen USE_MPI=False/USE_MPI4PY=False。mpi4py、petsc4py、ngsPETSc、CuPy、PyTorch、JAXはこのvenvにはない。USE_MKL/MUMPS/PARDISO/HYPREはfalse、USE_UMFPACK/LAPACKはtrue。ただし今回実際に呼ぶ線形解法はsparsecholesky。外部AMG/分散直接ソルバーが既に使われているとは解釈しない。

[環境 JSON](results/environment.json) / [ユーザー指定プランと未確定条件](results/input_constraints.json)

## 7. 次の高速化で優先すべき部分

1. **同じCPU実装のTaskManager適用とスレッド数測定を先に行う。** 今回の8 threadsは有効。将来Lambdaでもまず同一問題、同じ精度、1/4/8/適度な上限を順次比較する。vCPU数が多いだけで全数を使わず、BLASとNGSolveの二重並列も避ける。Deerの既定リソース方針をこの調査で恒久変更していない。
2. **形状/材料の要素計算を共通化する余地を調べる。** 12個のR_pを個別Applyする代わりに、共通の場・F・材料接線を使った一括縮約や形状勾配密度を検討できる。式の意味、固定ROI、平均正規化、磁化回転項を保持し、混合方向/Taylorで検証する必要がある。未実装なので速度は未提示。
3. **native JITは別の検証候補。** 既存通常Compileからの追加改善量は未測定。承認済みの適切なビルド環境が必要。元コードやNGSolve環境をその場で更新する方式にはしない。
4. **予測子用12接線解を単純削除する優先度は低い。** 今回の1 threadでは1.69秒/223秒。削除すると次のNewton反復が増える可能性がある。実際の反復全体で比較して採否を決める。
5. **独立した候補・初期値・検証条件の並列化**はCPU/GPUの大規模分散より導入しやすい。ただし各workerのパラメータと状態は隔離し、メモリ/スレッド予算を管理する。今回の実験は逐次のみ。複数GPUインスタンスの同時利用可否は未確認。
6. **MPI化は現コードをmpiexecで呼ぶだけでは成立しない。** global NumPy係数、FreeDofsノルム、SciPy CSRのROI作用素、serial mesh/頂点番号、直接分解、ログ書込みを所有権・集約に対応させる必要がある。分散組立/前処理、通信時間、冷スタートでの再現性を別々に測る。

GPU移植では、要素計算のカーネル化/行列フリー化は測定結果に合う対象。ただし現状のPythonのNumPy配列をCuPyへ置き換えるだけでは、NGSolveの残差・形状微分・接線組立はGPU化されない。FP64、非線形BH接線、形状変形、12成分縮約、十分な前処理、deviceに留めるデータと転送頻度を含む設計が必要になる。

公式の[行列フリーGPU例](https://docu.ngsolve.org/latest/i-tutorials/unit-5.6-gpu/matrixfree.html)ではH1拡散作用素などの性能を扱う。しかしその作用素適用速度は今回の非線形求解・随伴・最適化の収束時間ではない。2000回等の固定反復上限も収束達成の証拠ではない。A100の性能は同じ収束残差と目的精度で将来実測するまで未確定。

感度分析の例として、8 threadsで86.85%を占める要素計算だけを仮に2/5/10倍へ高速化でき、他が変わらない場合、全体は1.768/3.277/4.580倍になる（Amdahl則）。**これはA100の予測ではなく仮定の計算。** GPU転送、前処理、同期、実装コストを加えておらず、GPU効果の保証には使わない。3Dでは時間配分自体が変わる。

## 8. 有限奥行き3Dへの準備とH1案

現在のコードは2DベクトルポテンシャルAyのH1要素で、B=(-∂zAy, ∂xAy)。3Dでそのままscalar H1のAyだけを使えば一般の有限長磁場は表現できない。ROI作用素も直線三角形、2成分を前提にしている。

自由電流がなく、等方的・単価値・単調BH則を維持する今回の前提では、3Dは磁気スカラーポテンシャルを第一候補にできる。以下は方程式からの設計上の判断で、3D実測ではない。

- H=-∇φ、∇·B(H)=0。連続H1ポテンシャルの弱形式を組む。
- 永久磁石はB=μ0μr H+Br m。現在のHc表現と一致させるBrはμ0μr Hc=1.279843943536132 T。
- 鋼では既存H(B)の正しい逆関数B(H)と整合接線を使う。単調性が保たれれば対称正の接線が期待できるが、境界条件/ゲージと離散化で確認する。
- h=|H|、B=b(h)H/hなら接線は (b/h)I+(b'−b/h) HHᵀ/h²。h=0の極限を明示的に扱う。既存のノルム正則化も照合対象とする。
- 3DベクトルポテンシャルH(curl)ではB=curl Aと既存H(B)を直接使いやすい。一方、ゲージ/零空間とvector DOF、前処理が必要。独立した小規模照合には価値があるが、今回実装していない。
- 自由電流、非単価値の磁気回路、異方性やヒステリシスを追加する場合は、このH1候補の前提を再検討する。

材料則だけの新規軽量診断を実施した。既存SteelLawのH(B)を変えず、B=0..2.2 Tの1001点で数値反転したところ、往復最大誤差は7.32747e-15 T。標本上dH/dBは98.18〜793532.61 A/(m·T)で正だった。表上限は1.91 Tで、上側は従来と同じC1接続の延長を使用した。

一方、B-H表の軸を入れ替え、別のPCHIPを作っただけでは、同じHに対するBの差が2001点の試験で最大0.092733 T、RMS0.014137 Tになった。これは補間則の差の診断であり、装置磁場誤差の予測ではない。既存材料則は一切変更していない。GPU向けに逆関数を実装する場合も、逐点root solverをそのままGPUカーネルへ移すのではなく、逆写像と微分を誤差保証して表現する必要がある。

[材料則診断](results/scalar_material_feasibility.json)

本番3Dを始める前の未確定条件は、全固体の実奥行きと端部形状、ROIの3方向目の長さ/形（楕円断面を押し出す体積か等）、外部空気領域と境界条件。以前の「実物奥行き60 mm」という2D留保を、そのまま新3Dの確定入力にはしない。2Dの±960 mm境界やφ/Aの境界条件を無条件に引き継ぐこともしない。

作業量は実行時間の仮定値ではなく、必要工程で整理する。

| 工程 | 必要な作業 / 完了条件 |
|---|---|
| 条件確定 | 奥行き、端部、3D ROI体積重み、外境界/対称性。ROIの定義を固定 |
| CPU H1初版 | 材料逆関数と接線の単体検証、粗い四面体メッシュ、非線形冷スタート、Bx/By/Bz/ROI値 |
| 3D数値検証 | メッシュ/境界/ROI積分、磁束連続、必要な別定式化照合。2Dとの差は物理差と離散化差を分ける |
| 最適化準備 | 3D変形場と品質監視、非干渉、形状と磁化微分、随伴FD/Taylor |
| GPU/MPI検証 | 同一離散モデル、収束/目的精度をそろえた前進/随伴/転送/メモリ計測 |
| 認定 | Lambda結果の設計をDeerで独立にcold solveして再確認 |

現行2Dの3D化はメッシュの次元を変える小修正ではない。今回3D求解を行っていないため、3Dの自由度・所要時間・RAM・高速化率は未測定である。

## 9. Deerで再検証できることを維持する運用

Lambdaの200 GiB RAMを使えても、最終認定用メッシュはDeerのホストRAMでcold再計算可能な範囲にする。DeerでGPUを使うなら約31.84 GiBのVRAM制約も別に確認する。CPU検証だけならDeerのCUDAビルドは必須ではない。雲側の探索用メッシュが大きい場合も、Deerで確認できた精度の主張だけを認定し、同じ問題を再現できると誤記しない。

保存すべきものは設計全精度、寸法/座標/角度単位、材料補間と延長、Br/Hc規約、目的正規化、ROI座標/重み、境界条件、メッシュ/解のhash、ソフトウェア版とbuild flags、CPU/GPU精度、反復/残差、計測範囲、停止理由。WindowsとLinuxでbitwise一致を約束するより、定義した数値許容で独立冷スタートを比較する。

受入判定は中心|B|だけでなくBx/By/Bz、ROI空間分布、未除傾斜の平均基準RMS、p2p、必要な磁束/残差、勾配FD/Taylorを含める。GPUのFP32/混合精度を無条件に採用しない。性能比較は同じ問題・同じ収束基準で行う。

## 10. 保存物と再実行方法

元run:
../A60_stage2_angle_x_height12_ROI10x2_opt30_20261022

元repo:
C:/dev/ngsolve-magnet-design
HEADファイルから確認したmain:
434b445782fb2ba647a067930eff093d42d42d91

この環境のread-only git statusは、明示work-tree指定でも「fatal: this operation must be run in a work tree」と返った。Git設定は変更していない。このためこの調査でのgit status cleanは主張せず、原本338ファイルのhash保全を独立に確認した。

主な成果物:

- README.md: 本資料。
- results/environment.json: OS、CPU、RAM/VRAM、Python/NGSolve、実backend。
- results/saved_timing_breakdown.json/csv: 過去ログの集計。
- results/benchmark_comparison.csv: 小規模・本番の全測定。
- results/production_timing_components.csv: 本番内訳。
- results/final_summary.json: 精度照合、速度、限界。
- results/compile_audit.json: Compile/Diffの構築時間と式段数。
- results/scalar_material_feasibility.json: 材料逆関数の診断。
- results/source_preservation_check.json / source_baseline.json: 元338ファイルとコピー31ファイルのhash。
- figures/production_cpu_profile.png/pdf: 実測図。
- scripts/: 計測・集計・診断コード。
- case_copy/code, config: 原本と同一bytesの局所コピー。

再現コマンド例（PowerShell、調査ディレクトリで実行）。既存tagへ上書きしないため、毎回新しいtagを指定する。実行は逐次。これは手順の記録であり、この報告作成時に再度実行してはいない。

~~~powershell
$ngpython = 'C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe'
& $ngpython -B -u -X utf8 .\scripts\benchmark_cpu.py --tag production_1_recheck_NEW --scale production --threads 1 --repeats 1
& $ngpython -B -u -X utf8 .\scripts\benchmark_cpu.py --tag production_8_recheck_NEW --scale production --threads 8 --task-manager --repeats 1
~~~

本番スクリプトは同階層の元runのaccepted_029/030 checkpointと原メッシュを読む。原runを削除しない。調査内にも測定に使ったmesh/解/ROI配列を保存しているが、この資料だけを別PCへコピーして全依存が揃うとは主張しない。将来の移送には許可と完全な入力manifestの作成が必要。

**solution.solは参照メッシュ上のH1係数。** 物理磁場にはcheckpointのbase designとdesignから得るFの逆転置が必要で、参照メッシュの生の勾配をそのまま物理Bと扱わない。ROI要素は固定されているため今回のGはその前提のもとで再利用できる。

今回の本番比較RMS2543.467784 ppmはoptimizerの変形参照メッシュ上の値。元runの独立cold remesh値2543.841190 ppmと区別する。今回のベンチマーク値を最終cold検証値へ置換していない。

現時点の制限: 現行ビルドでCUDA/MPI数値実行は未対応、native JITラッパはそのまま使える状態を確認できず、3D条件は未確定。どれも権限拒否を迂回していない。A100の速度と3Dの計算量は次の承認済み環境・確定条件での実測対象となる。

