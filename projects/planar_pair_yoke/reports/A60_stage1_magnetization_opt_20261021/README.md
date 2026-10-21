# A60・5磁石 第1段階 磁化角最適化

第1段階のみ実行。5個の正方形本体は軸平行で固定し、5磁化角を独立に最適化した。初期角はすべて0°。平均磁場の物理的下限、対称拘束、一次傾斜除去はいずれも使用していない。

RMSは 4894.516793 → 3670.421120 ppm（25.010%低減）、ROI平均|B|は 73.64320622 → 68.10362823 mT（-7.522%）。主結果は±960 mm領域、固定メッシュ上の保存最良解をcold startで検証した値。停止は26反復時のABNORMAL: （success=False）であり、収束成功ではない。

## 形状・材料・評価定義

- A=60 mm。ヨークx=−30..30,z=−5..0 mm。左主磁石x=−30..−20,z=0..10,+z磁化、右x=20..30,z=0..10,−z磁化。
- 3×3 mm小磁石5個、中心z=5 mm、x=−43/3,−43/6,0,43/6,43/3 mm。初期間隙6か所25/6 mm。形状角は全0°のまま。
- 固定楕円ROIは中心(0,18) mm、全幅5 mm、全厚2 mm。中心を極大位置に移していない。
- N40、μr=1.05、Hc=969969 A/m。既存45# steel ma2015 B–H、単調PCHIP、vacuum_c1末尾延長を継承。材料設定はconfig/case.jsonとcode/material_law.pyに保存。
- 平面2D Ayの非線形磁静解析、B=(−∂zAy,∂xAy)。実物奥行き60 mmの端部効果は含まない。
- 正角は+xから+zへの反時計回り。角度は周期変数としてソース計算・保存時に[−π,π)へ折り返す。

| 左から | 中心x [mm] | 磁化角 [deg] |
|---|---:|---:|
| 1 | -14.333333 | -79.97125046 |
| 2 | -7.166667 | 35.44918949 |
| 3 | 0.000000 | 0.00007538 |
| 4 | 7.166667 | -35.44857205 |
| 5 | 14.333333 | 79.97185466 |

## 結果

| ケース | ROI平均 [mT] | RMS [ppm] | 中心磁束密度 [mT] |
|---|---:|---:|---:|
| initial_L960 | 73.64320622 | 4894.516793 | 73.37358332 |
| final_cold_L960 | 68.10362823 | 3670.421120 | 67.91317586 |
| mesh_refined | 68.10304827 | 3670.425982 | 67.91257972 |
| boundary_expanded | 68.08964385 | 3671.990597 | 67.89918280 |

最終中心Bx=67.913175861 mT、Bz=0.000062577 mT。楕円内・境界の51685点による標本p2p=17357.10942 ppm、1.1820821 mT。p2pは連続空間の厳密極値保証ではない。

目的関数はJ=Σw(|B|−μ)²/μ²、μ=Σw|B|、Σw=1。報告RMS=10⁶√J。面積重みは楕円への極座標変換とGauss積分（半径100×角度400=40,000点）。最適化ではJを10⁶倍してL-BFGS-Bに渡す。分母の無言のクリップは行わず、零平均・非有限値・norm微分が未定義な点は明示エラー。一次傾斜を含む解析的線形場でJ>0となる軽量テストを保存した。

## 勾配・求解・停止

同じ収束非線形残差R(u,θ)=0の整合Jacobian K=∂R/∂uを使用し、K du/dθi=−∂R/∂θiを5本解く暗黙感度法。1回のJacobian組立・sparsecholesky分解を5右辺で共有し、d|B|=B·dB/|B|からJを微分した。場の固定評価位置だけを再利用し、磁場値や非線形解を角度変更後に流用していない。近傍角の収束解はNewtonの初期値にのみ使用。

- H1次数3、固定メッシュ自由度312388。Newton+backtracking、同じゼロ場ソース残差基準で相対残差<1e−11。
- 5成分の中央差分h=0.001 rad、うち2成分はh=0.0005 radでも確認。14個の差分状態を計算した。
- 暗黙感度と中央差分のベクトル相対差=1.2491335e-05、最大成分絶対差=1.0123647e-10/rad。事前許容5e−4/5e−9を満たす。
- L-BFGS-B gtol=1e−5（生Jでは1e−11/rad）、ftol=1e−12、maxls=20、最大合計30反復。
- 実際の反復数=26、SciPy目的/勾配呼出数=71/71。呼出数はキャッシュ利用を含み、Newton回数・新規FEM状態数とは異なる。
- 終了success=False、status=2、理由: ABNORMAL: 。
- 全0から到達した局所解であり、全域最適性の証明ではない。

## 精度確認

- 同じ最良角のcold start: warm/cold ROIベクトル最大差1.1608e-15 T、RMS差2.10912e-09 ppm。主結果はcold値を使用。
- ROI積分50×200 / 100×400 / 160×640のRMS: 3670.422382814, 3670.421120357, 3670.422254153 ppm。
- mesh_refined: mean Δ=-0.5800 µT (-8.516 ppm), RMS Δ=0.004861 ppm, ROI vector max Δ=0.8234 µT, normalized ppm residual RMS Δ=0.522809 ppm.
- boundary_expanded: mean Δ=-13.9844 µT (-205.340 ppm), RMS Δ=1.569477 ppm, ROI vector max Δ=14.5864 µT, normalized ppm residual RMS Δ=4.367507 ppm.

mesh_refinedは±960 mm領域でh_factor 0.65→0.50。boundary_expandedはh_factor0.65のまま±1920 mmへ拡大。各々最良角を固定したcold solveであり、再最適化していない。境界拡大は独立メッシュなので境界効果に再メッシュ誤差も含む。これらは感度試験であり厳密誤差上限ではない。残る有限領域・メッシュ・材料・2D近似の限界を保持する。

## 実測時間・進捗

準備・実装の経過約507.8秒（09:41:24 UTCの読取り開始から最初のengine_readyまで、ツール往復を含む）。最適化本体の実測1034.568秒=17.243分（line search含む、ログ修正の停止時間は除外）。最終cold確認81.365秒、追加精度検証の計測済み作業293.283秒、図/PDF1.736秒。追加精度検証は保存済み細分ケースと再開プロセスの和。失敗した最初の境界メッシュ作成時間は個別未記録で、修正待ち時間も含めない。

| 評価段階 | 完了目的評価 | 勾配評価 | 評価合計秒 | 成功状態求解秒 | 感度秒 |
|---|---:|---:|---:|---:|---:|
| final_cold_verification | 1 | 1 | 81.365 | 75.431 | 5.912 |
| gradient_validation | 15 | 1 | 191.293 | 184.466 | 6.545 |
| initial | 1 | 1 | 5.652 | 0.422 | 5.208 |
| optimizer | 64 | 64 | 1030.088 | 669.353 | 350.672 |

記録済み総FEM状態求解呼出数=82、目的評価数=81、勾配評価数=67、cache hits=33、Newton更新=122。追加メッシュ/境界cold solve2件はこれらとは別。失敗した試行時間は成功状態求解欄に含まれず、評価合計時間には含まれる。個々の時刻・残差・角度はevaluations.jsonl、採択反復はiterations.jsonl、読みやすい表は同名CSV。

NGSolveは1スレッド、BELOW_NORMAL設定。OMP/OPENBLAS/MKL環境設定は1。ただし実行済みrun_stage1.pyはNumPy/SciPyのimport後に環境変数を設定していたため、当該プロセス内BLASの実際のスレッド数は未計測。今後の再現入口は数値ライブラリimport前に環境変数を設定する。今回の計測をCPU構成の異なる環境へそのまま一般化しない。

results/status.jsonは最終更新UTC・段階・反復・評価数・現在/最良指標を保存する。logs/events.jsonl、results/evaluations.jsonl、results/iterations.jsonlは追記ごとにflush/closeし、計算中に読める。図は最後に一括作成した。

## 中断と記録上の注意

勾配検証終了時のNumPy bool JSON化エラーを、保存済み評価ログからJSON再構成して修復（差分計算の重複なし）。第1採択反復のlogger UTCキー重複を修復し、その保存解から残り最大29反復で再開。この1回だけL-BFGSの記憶をリセットした。元の全0初期値・第1反復・失敗ログを保持しており、反復数は両区間合計。

Windowsのstatus.json置換アクセスエラーが一度、状態求解失敗として扱われ、実行中コードの既存fallbackが同じ候補をcold startで再試行した。rawログを保持。物理モデルの不収束ではない。再試行・line searchは評価回数・実測時間に含めた。最終コードの進捗書込はこの一時エラーを数値求解に波及させないよう修正している。実行時版はreferenceに保存。

±1920 mmの最初のメッシュ作成後、Integrateによる面積総和が固定許容1e−12 m²を超えて検査が停止した。磁場求解は未開始。完了済み細分ケースは再利用し、この未求解メッシュだけ再作成した。直線三角形の幾何面積をmath.fsumで独立に確認する分岐を追加し、同じ1e−12 m²許容を維持した。各磁石・ヨークの面積検査も維持。誤差の実値はlogs/geometry_area_audits.jsonl、初回失敗はlogs/accuracy_failure.logに保存。

## 保存物と再現

- README.md、stage1_optimization_report.pdf、figures/*.png。
- results/summary.json、comparison.csv、evaluations/iterationsのCSVとJSONL、gradient_validation.json、cold_verification.json、accuracy_validation.json、timing_summary.json。
- code/、config/、reference/、logs/。checksums_manifest.jsonは新規成果物のSHA-256索引。
- final_warm.sol、final_cold.sol、checkpoints/best.solと検証メッシュ/解はローカル保持。軽量ZIPは大きいvol/sol/npzを除外するため、完全なFEMアーカイブではない。
- 6個の参照元ファイルのSHA-256再照合は全件一致。元run・repo・予約フォルダは変更せず、Library書込み・外部転送も行っていない。

再実行は既存run内で行わない。code/prepare_repeat.pyで許可作業領域内の新規フォルダを作り、その生成先に表示されるコマンドで実行する。参照元runのmesh.vol/solution.solとPython環境が必要で、config/provenance.jsonのハッシュで同一性を確認する。図だけの再現は最終解と参照メッシュを保持した状態でmake_figures.pyを使う。

stage1はshape_angles=0, magnetization_angles=θ。将来stage2は両方θだが、今回は実行していない。本体回転ではメッシュと評価点対応キャッシュを破棄する必要があり、同じθでも目的値が変わる。3D・形状微分・自動最適化の全域探索も今回の実行対象外。
