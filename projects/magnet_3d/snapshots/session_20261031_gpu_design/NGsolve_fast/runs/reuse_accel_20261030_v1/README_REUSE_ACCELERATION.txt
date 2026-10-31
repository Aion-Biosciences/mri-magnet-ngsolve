RTX 5090: 順解析・随伴の共有、残差再利用、GPU CSR保持
2026-10-30 — 実装・固定条件比較・全最適化・独立最終検証を完了

実装した3項目
1. 候補ごとに1つのプロセスを保持し、必要になった場合だけ随伴を計算する。
   同じメッシュ/FES、幾何・基底、疎構造、並べ替え/記号解析、GPUメモリを共有。
   随伴用の接線と前処理の数値分解は、収束したphiで必ず更新する。
   最後のNewton接線や古い数値分解をそのまま随伴方程式へ流用しない。
   設計変更時・終了時に旧プロセスを解放。設定/ソース/解の同一性を検査。
   保持していない保存解は、新しいプロセスで安全に再読込する。
2. 線探索で受理した元のNGSolve残差ベクトルを次のNewton反復に再利用。
   初期値ゼロでは、正規化用R(0)も最初の反復へ再利用する。
   棄却した試行の残差は再利用しない。非ゼロ初期値にも対応。
3. 元のNGSolve DeviceSparseMatrixが所有するFP64 CSRバッファへGPUで直接加算。
   同じバッファを元のGPU行列積で使用し、組立値のCPU→GPU再転送を省く。
   CPUで真の残差を確認するためのホスト側行列とダウンロードは維持。
   グラフと初回ゼロ値の転送、BDDC局所データの転送も残る。

目的・単位・幾何・材料則・積分則・Newton/CG・随伴精度・物理制約は変更なし。
元のSLSQPは25反復、反復上限の場合だけ追加最大10反復、ftol=1e-5を維持。
実測は1 worker、8 NGSolve threads、BLAS1、p4、scale1.3、extent480mm。
小規模/プロトコル検証は1 worker、1 NGSolve thread、BLAS1。

全最適化の実測
旧: opt_setup_gpu_20261030_v1    1244.195385秒 = 20.736590分
新: opt_reuse_gpu_20261030_v1    1011.937991秒 = 16.865633分
追加高速化1.229517倍、時間短縮18.667277%。約3.87分を短縮。
両方式ともSLSQP成功、30反復、33場、264Newton更新、30保存勾配・60随伴右辺。
最終RMS: 9580.518270 → 9580.530239 ppm（相対差約0.000125%）。
平均磁場: 52.624584 → 52.624603 mT。全物理制約を満たす。
Windows NTFSのbaseline/requestからbenchmark completeまでを計測。
メッシュ生成・プロセス起動/終了・線探索・保存を含む。
独立最終検証4.466分は最適化時間と別枠。WSL内部時計は診断用。
CPU有限差分の未完走時間からの推定や外挿は使用していない。

実際の再利用
共有随伴29状態、初期場の明示的な再読込1状態。
33の常駐セッションは全て正常終了。不要な勾配の先行計算なし。
順解析の残差評価297回。同じ反復履歴を旧方式で計算すると594回。
組立済みCSR値の再転送回避294回、163.248GB。
初回ゼロ値転送18.874GBを差し引くと144.374GB（値のみの計数上の削減）。
これはPCIe通信全体の実測値ではなく、同じ更新を毎回再転送する経路との比較。

検証
- 残差再利用: 小規模のcold/warm両方で解、Newton/CG回数、線探索係数が一致。
- GPU CSR: p4/p5、対称/全CSR、転置、4接線更新、寿命、世代・ポインタ検査に合格。
- 元のGPU行列積との作用差0、CPU接線作用との差最大3.14e-15。
- 実プロトコル: 遅延随伴、共有、保存解再読込、終了、設定変更拒否に合格。
- 同一保存メッシュ3設計と3機能別比較、計9件に合格。
  順解析＋随伴は初期30.676→25.153秒、重い途中67.680→61.956秒、最終29.810→24.201秒。
  共有無効ケースは随伴準備も独立cudssへ戻すため、共有だけの単一因子比較ではない。
- 最終形状を元のCPU組立・BDDC＋GPU CG、残差再利用なしで再計算。
  ポテンシャル相対差6.88e-15、ROI磁場成分差2.22e-16T。
- p5および外側領域960mmで独立検証。全て物理制約と収束精度に合格。
- reference110ファイル、前回コード57ファイル、新最適化コード68ファイルを保全。
- 試作時の失敗はresults/resident_csr_smoke_p4*に保持。採用結果はp4/p5の_v3。
  小規模テストのCG停止条件だけを厳しくして作用一致を調べた。本番許容誤差は不変。

成果物
output/REUSE_ACCELERATION_RESULTS.txt: 固定メッシュ比較
output/reuse_acceleration_comparison.json/.png: 生集計・図
../opt_reuse_gpu_20261030_v1/output/REUSE_OPTIMIZATION_RESULTS.txt: 全最適化比較
../opt_reuse_gpu_20261030_v1/output/reuse_optimization_comparison.json/.png: 生集計・収束曲線
../opt_reuse_gpu_20261030_v1/validation/production_reuse_audit_complete.json: 全保存結果の監査
../opt_reuse_gpu_20261030_v1/independent_checks/endpoint_stock_v1/results.json: 独立検証

主な実装
code/accelerated_solver.py: 受理残差再利用と収束コンテキスト。
code/adjoint_runtime.py: 共有構造を使い、収束点で接線・数値分解を更新。
code/persistent_worker.py, evaluate_gpu_candidate.py, gpu_search.py: 遅延実行とプロセス管理。
code/gpu_resident_csr.cpp/.so, gpu_assembly.py, setup_runtime.py: native CSRバッファの直接利用。
code/gpu_resident_csr_build.py/.json: ビルド条件。

再現（プロジェクトルートから。準備だけでは求解しない）
python -B tools/prepare_setup_optimization.py --prepare UNIQUE_NAME --source-name reuse_accel_20261030_v1 --setup-backend gpu-assembly --adjoint-setup-backend gpu-assembly
明示的に再実行するときは、新runのlinux_python.shで以下を起動:
tools/run_end_to_end.py --name UNIQUE_NAME --method gpu-adjoint
完了後の独立検証は同じwrapperで:
tools/validate_reuse_endpoint.py --name UNIQUE_NAME --execute
Windows側集計:
python -B tools/report_reuse_optimization.py --new-run UNIQUE_NAME --old-run opt_setup_gpu_20261030_v1 --verify-files --require-endpoint
既存runの結果は上書きしない。

環境と制限
NGSolve6.2.2608 / Python3.11.15 / WSL Ubuntu24.04 / CUDA12.9 / cuDSS1.0.0.35 / RTX5090。
既存の検証済み環境を利用し、今回は新たなGPUパッケージのインストールなし。
native C++拡張はこのwheelのABIとライブラリ配置に依存。別環境へ移す際は再ビルドが必要。
今回のGPU組立対象は既存のaffine四面体・実数H1モデル。任意のNGSolve積分器のGPU化ではない。
メッシュ生成、元の残差評価、BDDC局所処理、形状微分、SLSQP等はCPU処理を含む。
A100・複数GPUでの性能は未測定。
