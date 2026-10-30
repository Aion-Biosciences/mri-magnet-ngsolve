最適化全体ベンチマーク
======================

2026-10-30: ユーザーの依頼によりCPU完走比較を停止し、途中実測からの推定へ変更。
GPUは30反復・51.701分で完走。CPUは14反復・350.339分で停止（次の勾配計算途中）。
反復数換算14.520倍、完了14反復の境界だけを使う換算14.344倍。いずれもCPU完走時間の推定。
同じ目的J <= 初期10%までの実測13.978倍、初期5%まで13.080倍。
最終cold/p5/外境界拡大の共通検証は未実施。CPUと待機ジョブ、ホスト監視は停止済み。
報告: runs/opt_e2e_gpu_v2_20261029T1900Z/output/PARTIAL_OPTIMIZATION_COMPARISON.txt
詳細: 同output/partial_optimization_comparison.json、partial_optimization_progress.png
停止記録: CPU runのuser_stop.json。CPUのend_to_end完了結果は作成しない。
再集計（FEM求解なし）:
  tools/report_partial_optimization.py --gpu-run opt_e2e_gpu_v2_20261029T1900Z --cpu-run opt_e2e_cpu_v2_20261029T1900Z

計測用の実行: runs/opt_e2e_gpu_v2_20261029T1900Z と runs/opt_e2e_cpu_v2_20261029T1900Z。
初回GPU run（opt_e2e_gpu_20261029T1805Z）はROI再読込の一致検査で停止した記録として保存。
再読込時の要素探索で40,000点中3点の参照要素が変わったため、順解析で使った要素番号と
局所座標をROI.npzへ保存して随伴でも再利用する修正を実施。許容誤差は緩和していない。
停止設計の再検証: v2 GPU runのvalidation/roi_mapping_regression.json。
修正・事前検証の時間は成功した最適化の計測時間に含めない。
実行中は各runのbenchmark_status.json、status.json、heartbeat.jsonを参照。
完了後の比較: GPU runのoutput/END_TO_END_RESULTS.txtとend_to_end_comparison.json。
完了判定はcomplete=trueと最終独立検証の成功。heartbeatだけでは数値収束を意味しない。

比較内容
--------
CPU: 元のSLSQP、再メッシュした10個の片側有限差分、2 worker x 8 NGSolve threads。
GPU: 同じSLSQP、CUDA CG/BDDC適用、現在のメッシュ上での2本の随伴、1 worker x 8 CPU threads。
両方BLAS1、Linux nice0。CPU基準にも並列FDを使い、逐次FDとの比較だけで倍率を出さない。
2方式は同時実行せずGPU→CPUの順。CPU96-vCPU用profileは利用しない。
GPU/CPUのカーネル差に加え、FDを随伴へ変更した効果が含まれる。
CPUは元のNewton毎checkpoint保存を保持し、GPUは最終場と反復履歴を保存する。
保存処理の差も含めた実装全体の比較であり、純粋なCUDAカーネルだけの速度比ではない。

元の初期設計から最大25反復。SLSQPが反復上限に達した場合だけ最良可行点から最大10反復。
ftol=1e-5、5ステップで最良Jの改善0.1%未満という元の停滞判定を維持する。
目的関数・平均>=28mT・gap>=0.5mm・残厚>=3mm・変数bounds・材料則・精度を維持。
全候補で元のOCC幾何とmesh scale1.3を用いて新しいメッシュを作り、phi=0からcold solve。
大きな設計変更で既存メッシュを変形し続けない。随伴のALE変形は局所微分のためだけに使う。
最終候補は共通CPU backendでcold p4、p5、外境界960mmを独立に検証する。

計時上の重要事項
----------------
今回WSL内time.monotonic/perf_counterの経過時間がWindowsホストより短くなる現象を確認。
20秒sleepの検査でWSL monotonic=20.000秒、Windows Stopwatch=21.891秒だった。
そのため全体時間はtools/monitor_benchmark_host.ps1でWindows側のファイル更新時刻を取得する。
旧単一求解レポートの94.4秒/55.9秒などはWSL内部タイマー値。数値一致検査は影響を受けない。
全体の比較ではvalidation/host_clock.jsonを正とし、end_to_end.jsonのWSL monotonic値と区別する。
GPU初期場の境界はrequest.json〜baseline_preflight.jsonのホスト更新時刻。フォルダ準備の
ごく短い区間は含まれない。最適化中の品質曲線はUTCログをホスト初期場時間に合わせる。
同じ目的値までの時間と最終p5品質も併記する。異なる局所解の時間比を同品質の倍率と混同しない。

再実行
------
新しいrunを作成する（この操作だけでは計算・インストールしない）:
  python -B tools/prepare_optimization_benchmark.py --prepare --gpu-name 新GPUrun --cpu-name 新CPUrun

既存の検証済みWSL環境:
  /home/yashiro/.local/share/ngsolve-fast-envs/gpu_adjoint_20261029T123102Z
全コマンドでNGSOLVE_FAST_ENVをこの環境に指定できる。別環境はacceleration/README.txt参照。

WSLのGPU runのlinux_python.shをPython起動wrapperとして、以下を順に呼ぶ:
  tools/run_end_to_end.py --name 新GPUrun --method gpu-adjoint --baseline-only
  新GPUrun/baseline/code/evaluate_gpu_candidate.py --mode validate-gradient
（本計測のv2では停止設計でCPU/GPU随伴比較を実施済みのため、初期点の重複検証は省略。）

Windows側でtools/monitor_benchmark_host.ps1 -GpuRun 新GPUrun -CpuRun 新CPUrunを開始する。
GPU最適化phase1開始前またはphase1中に開始すること。ホスト側の監視は終了まで継続する。
次の2つは別プロセスで起動する（finalizerは依存待ちし、重い計算を重ねない）:
  tools/benchmark_sequence.py --gpu-run 新GPUrun --cpu-run 新CPUrun
  tools/finalize_end_to_end.py --gpu-run 新GPUrun --cpu-run 新CPUrun

sequenceはGPUの全最適化後にCPUの全最適化を開始する。
finalizerは両方のcompleteを待ち、独立検証、時間・品質比較、図を生成する。
ホスト時計が完了していない場合、reportは速度倍率を生成せずエラーにする。
既存run、評価folder、ログは上書きしない。失敗時はfailure.jsonとworkerログを確認する。

実装
----
code/adjoint_runtime.py: 2右辺、最終接線の再構築、GPU/CPU一致確認、10角の勾配。
code/evaluate_gpu_candidate.py: 独立workerのcold field/保存場のgradient。
code/gpu_search.py: 元のrun_optimize.Searchを継承し、field評価とgradientだけ置換。
元のCPUソースは各GPU runのrun_optimize_cpu.pyに保持。referenceとtemplateは変更しない。
tools/prepare_optimization_benchmark.py: manage.py経由の独立run作成と実行資源設定。
tools/run_end_to_end.py: 元の終了条件まで実行し、reference SHA256と結果を保存。
tools/validate_end_to_end.py: 元と同じ必要時の微小margin補正と独立3条件の検証。
tools/report_end_to_end.py: 実時間、評価数、到達品質、同じ改善目標までの時間、進捗図。
