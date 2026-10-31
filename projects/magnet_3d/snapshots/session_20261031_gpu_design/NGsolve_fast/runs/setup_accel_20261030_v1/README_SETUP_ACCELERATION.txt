RTX 5090: 接線組立・BDDC構築の追加高速化
2026-10-30

実装済みの3段階
1. cache_bddc: 同じFES/メッシュ/自由度/グラフでBDDCの疎構造と大域分解の記号構造を再利用。
   接線の数値は毎回更新し、数値分解をやり直す。構造・拘束・分割の変更は検査して再構築。
2. gpu_coarse: 大域疎行列をcuDSSでFP64数値分解。三角求解もGPU上で実行する。
   並べ替えはCPU。CG中のcoarse適用ではベクトルをCPUへ往復させない。
   CPU数値分解へのfallback、混合精度、FP64 emulation、pivot補正は使わない。
3. gpu_assembly: H1の基底・積分則・要素幾何を一度準備し、材料接線評価・要素積分・
   CSRへの加算をGPUで実行。固定した空気・磁石の接線は同じメッシュ内で再利用する。
   BDDC局所処理へ渡す行列と、真の残差検査用の疎行列はCPUへ転送する。

原モデルの目的・単位・幾何・材料則・積分則・Newton/CG精度・物理制約は変更していない。
要素組立は、このモデルで使うaffine四面体・実数スカラーH1が対象。p4/p5を検証。
一般のNGSolveの全積分器や任意の自動微分式をGPU化する機能ではない。
メッシュ生成、元の非線形残差、線探索、観測・形状微分、SLSQPはCPUで実行する。

固定入力の比較（31件、完了）
詳細: output/SETUP_ACCELERATION_RESULTS.txt
生データ/検査値: output/setup_acceleration_results.json
グラフ: output/setup_acceleration_comparison.png
Windows host時刻: validation/host_times.json
保全監査: validation/integrity.json

8 NGSolve threads、BLAS1、同時実行1、同じ保存メッシュ・p4・FP64。
初期/重い途中/最終のcold求解は、従来のCPU準備+GPU CGの66.044/185.735/63.080秒から、
GPU組立を含む19.795/44.646/19.090秒へ短縮した。これらは最適化全体の時間ではない。
随伴は1回しか接線を作らないため、初回準備を抑えたcudss構成が3ケースとも最速だった。
そのため最適化には field=gpu-assembly、adjoint=cudss を明示して使用する。

全最適化の新しいrun
runs/opt_setup_gpu_20261030_v1
元の終了条件まで完走し、独立cold/p5/outer検証も全て合格。
同じ初期メッシュSHA256、同じ初期目的値/平均、元のSLSQP終了条件を使用。
以前の完走GPU+随伴法は opt_e2e_gpu_v2_20261029T1900Z、実時間3102.0880423秒。
新方式のWindows実時間は1244.195385秒（20.73659分）。旧51.70147分に対して
2.49325倍、59.89168%の時間短縮。両方式ともSLSQP成功、30反復・33場・264Newton更新。
最終RMSは旧9580.496508ppm、新9580.518270ppm（約0.000227%差）。
同じJ目標への到達時間比は、初期Jの10%で2.644倍、5%で2.578倍。
再メッシュ、線探索、随伴、保存、worker起動を含み、独立最終検証4.336分は別計時。
これは前回のGPU CG+2随伴法に対する追加高速化で、CPU有限差分からの推定倍率ではない。
詳細: ../opt_setup_gpu_20261030_v1/output/SINGLE_SETUP_OPTIMIZATION_RESULTS.txt
図: ../opt_setup_gpu_20261030_v1/output/single_setup_optimization_comparison.png
同条件監査: ../opt_setup_gpu_20261030_v1/validation/comparability_audit.json
新runの実行コード57ファイルとreference110ファイルのSHA256保全を再確認済み。

切り替えと再現
code/setup_runtime.py: stock / cached / cudss / gpu-assembly を明示選択。
code/accelerated_solver.py: 元のNewtonとGPU CG、真の残差検査を保持。
code/adjoint_runtime.py: 元の2右辺・形状微分を保持し、接線準備だけを切り替える。
code/benchmark_acceleration.py: 固定入力の接線・cold・随伴の比較。
code/run_validation_sequence.py --phase all: 保存済みの成功結果を保持して逐次検証。

新しい最適化runの準備だけを行うコマンド（計算は開始しない）:
  python -B tools/prepare_setup_optimization.py --prepare UNIQUE_NAME --setup-backend gpu-assembly --adjoint-setup-backend cudss
準備後、そのrunのlinux_python.shでtools/run_end_to_end.py --name UNIQUE_NAME --method gpu-adjoint を実行。
再実行には明示的な依頼が必要。既存runやreferenceを上書きしない。

実行環境
NGSolve 6.2.2608 / Python3.11.15 / WSL Ubuntu24.04 / CUDA12.9 / RTX5090。
既存の検証済みPython環境を保持し、cuDSS1.0.0.35等の依存を次へ分離した:
  /home/yashiro/.local/share/ngsolve-fast-deps/setup_accel_20261030_v1
code/*_build.py と *_build.json にビルド条件を記録。NGSolve本体は変更していない。
拡張はこのNGSolve wheelのABIに合わせたもの。他バージョンへは無検証で流用しない。
cuDSSの利用条件・通知はcode/cudss_LICENSE.txt。

計時と検証上の注意
- Windows NTFSの開始/終了マーカーを速度比の根拠とする。WSL内部時計は診断用。
- 初回の幾何/基底/疎構造準備、CPU/GPU転送、実残差検査を含めて比較する。
- GPU組立の最初の全サイズ試行で並列BDDC加算の競合を検出した。
  元と同じ要素色分けに修正し、1/8スレッド・p4/p5と全サイズを再検証した。
  失敗記録tangent_initial_gpu_assembly_v1は保持し、成功結果に含めない。
- 数値許容誤差を緩和していない。未収束場は採用しない。
- 構造再利用は各固定メッシュのNewton更新内で有効。独立workerで起動する随伴へは
  forwardの分解オブジェクトを引き継がない。新しいメッシュには新しい準備が必要。
- 実測はRTX5090。A100や複数GPUでの速度は未測定。
