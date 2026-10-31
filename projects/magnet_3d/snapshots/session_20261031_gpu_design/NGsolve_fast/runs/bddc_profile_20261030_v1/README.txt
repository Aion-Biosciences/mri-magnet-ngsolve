このrunの目的: 接線行列組立・BDDC構築の内訳測定（2026-10-30、完了）
==================================================================

実測結果: output/SETUP_PROFILE_RESULTS.txt
機械可読データ: output/setup_profile_results.json
判断と限界: output/MEASUREMENT_FINDINGS.txt
Windows時計による主要工程の図: output/host_setup_phases.png
保全監査: validation/integrity.json

保存済みの初期・重い途中・最終設計の収束場を使用し、同じメッシュ・p4・FP64・
材料則・積分則の接線とBDDCを再構築した。1スレッドと8スレッド、BLAS1、同時実行1本。
新しい非線形求解、最適化、再メッシュは行っていない。
75回の組立を検証し、行列作用の相対差0、前処理作用の最大相対差8.382e-17。
reference/の110ファイル、入力9ファイル、凍結した計測コードは不変。

全体時間および大域直接解法の主要工程にはWindows NTFS時刻を使用した。
要素ごとの細分計時にはLinux CLOCK_REALTIMEを用いたが、ホスト時計との差があるため
その割合は概数。8スレッドのworker累積時間を壁時計時間へ足していない。
difficult_t1/instrumented_1は別ライブラリの短いコンパイルが重なったため性能集計から
除外した。数値検証には保持し、すべての生データも保持している。

NGSolve 6.2.2608本体は変更せず、別ライブラリによる転送・計時を使用した。
計測拡張のビルド用にWSL Ubuntu 24.04へg++ 13等のコンパイラ依存を追加した。
既存CUDA対応Python環境を再利用し、GPUライブラリの新規導入はしていない。
大域逆演算子構築の追加計測はcode/libprofile_cholesky.soのLD_PRELOADを使用。
結果はresults/{initial,difficult,final}_coarse_t8/に保存。

以下は基底テンプレートからコピーされた過去のCUDA/随伴法の共通手順。
このrunの測定結果・実行範囲は上記を参照すること。

RTX 5090 CUDA / 2右辺随伴法の実装
================================

今回の実測報告はプロジェクトルートから
runs/gpu_adjoint_20261029T123102Z/output/RESULTS.txt、判定は同runのvalidation/acceptance.json。
このファイルは新規runにもコピーされる操作手順です。新規runの結果は各results/<label>/に
生成され、過去の結果はコピーしません。reference/は読み取り専用の証拠です。

後続の最適化全体の実装・計測は optimization_acceleration/README.txt を参照。
後続計測でWSLのmonotonic時計とWindows実時間に差を確認したため、上記の過去報告の
秒数・速度比はWSL内部タイマー値として扱う。数値一致・残差検査の結果は変わらない。
最適化全体の時間はWindowsホスト側で測定する。

実装範囲
--------
code/accelerated_solver.py
  LinearBackend('gpu') がFP64の疎行列積、BDDC適用、CGベクトル演算をCUDAへ移す。
  CPUで構築した接線行列をNewton更新ごとに、BDDCを更新時だけ転送する。
  線形求解の終了時には解をCPUへ戻し、元の行列で真の残差を検査する。
  組立、BDDC構築・数値分解、非線形残差、線探索、ROI、反復制御はCPU。
  CPUフォールバックは禁止。実CUDAデバイスとFP64対応を検査する。

code/adjoint.py
  CPU上で目的関数Jと平均磁場mu [T]の2右辺を解く。出力勾配の単位は/rad。
  ROIの4万点、重み、|B|、平均、一次傾斜fit、0.4の重みをそのまま微分する。
  収束済みphiで最終接線Kを再組立し、同じBDDCを2本の随伴で共用する。
  K^T lambda_J = J_phi, K^T lambda_mu = mu_phi
  dJ/dtheta_j = -lambda_J^T R_theta_j（muも同じ）。Kは対称。
  磁石形状、磁化Br、主磁石位置、ヨーク切削の連動をすべて含む。
  residual_shape()の積分則は元のBFIと同じ四面体次数2pを明示指定する。

  GeometryMotionは保存メッシュの固体境界を正確に回転・変形する。
  固体の節点変位を拘束し、空気中をP1調和延長。外境界は固定。
  ROI点を含む全要素を固定するので、固定物理ROIの明示的形状微分項は0。
  形状パラメータの微分は解析的ALE。Newton反復・CG反復・再メッシュのADではない。
  大きな設計移動に対するメッシュ更新戦略と既存SLSQPへの接続は今回の範囲外。
  template/code/run_optimize.py の従来FD実装は変更していない。

実行環境
--------
WindowsのCUDA非対応NGSolveとは分離し、WSL2 Ubuntu 24.04内にPython 3.11.15と
CUDA対応Linux版NGSolve 6.2.2608、CUDA 12.9系の実行ライブラリを用意した。
requirements-gpu-linux.txt が全Python依存の固定バージョン。
環境の標準場所: $HOME/.local/share/ngsolve-fast-envs/<run名>
NGSOLVE_FAST_ENV を指定すれば既存の同等環境を明示利用できる。
Windows NVIDIAドライバをWSLから使う。Linux用カーネルドライバは入れない。
nvccのソースビルドは不要だった。使用GPUはRTX 5090、VRAM 32607 MiB。

新しい実験の準備（軽量、インストール・FEM求解なし）
--------------------------------------------------
Windowsのプロジェクトルートで:
  C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe -B tools/prepare_acceleration.py
  C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe -B tools/prepare_acceleration.py --prepare 新しいrun名

prepare_acceleration.py は tools/manage.py のprepareを使ってlocal profileで作成し、
acceleration/のコードを上乗せする。既存runは上書きしない。
スモークは1 worker、NGSolve 1 thread、BLAS1。
実ベンチマークは明示的な --threads 8、1 workerで測定した。EC2 profileは使わない。

新環境を明示的にインストールする場合、WSLでrunディレクトリに移動し:
  bash setup_linux_env.sh
このスクリプトにはuvが必要。既存ホストの ~/.local/bin/uv を利用した。
新しいUbuntuで必要なOSライブラリはsetup_linux_env.sh冒頭に記載。
今回の既存環境ではインストール済みなので繰り返す必要はない。

検証コマンド（ここからFEM計算を実行する）
--------------------------------------
WSL内のrunディレクトリで、以下を順番に実行する。同時実行しない。
結果labelは新しい名前が必要。既存結果は上書き不可。

  bash linux_python.sh code/probe_environment.py
  bash linux_python.sh code/gpu_smoke.py
  bash linux_python.sh code/accelerated_solver.py --case cold --backend cpu --threads 8 --label p4_cpu_t8_v2
  bash linux_python.sh code/accelerated_solver.py --case cold --backend gpu --threads 8 --label p4_gpu_t8
  bash linux_python.sh code/accelerated_solver.py --case p5 --backend cpu --threads 8 --label p5_cpu_t8
  bash linux_python.sh code/accelerated_solver.py --case p5 --backend gpu --threads 8 --label p5_gpu_t8
  bash linux_python.sh code/compare_results.py
  bash linux_python.sh code/profile_fixed_tangent.py --state p4_cpu_t8_v2 --threads 8 --label fixed_tangent_p4
  bash linux_python.sh code/adjoint.py --state p4_cpu_t8_v2 --threads 8 --label adjoint_p4_v1 --validate-solves
  bash linux_python.sh code/validate_geometry.py

--case cold は保存された最終設計のp4、--case p5は同じ保存メッシュのp5。
compare_results.pyには別label用の --cpu-p4/--gpu-p4/--cpu-p5/--gpu-p5 がある。
adjoint.pyで --validate-solves を省くと9回の検証用非線形再求解を省略する。
2本の随伴と10個の勾配、状態微分・残差微分の検証は実行する。
別の収束済み場を使う際は、同じp4保存メッシュ・設定の場であることが必要。

保存結果と限界
--------------
results/<label>/result.json, potential.sol, ROI.npz, Newton_history.json。
随伴には gradients.json, lambda_J.npy, lambda_mean_T.npy, Taylor_checks.json。
heartbeat.jsonは生存・メモリ監視であり、収束の証拠にはしない。
status.jsonと数値残差を確認する。失敗はfailure.jsonに保存する。
今回の比較は固定済みメッシュのcold solve。メッシュ作成、import、描画、最適化全体の
速度ではない。CG同期・転送・真の残差確認を含む求解区間を別々に記録している。
CPUはi9-14900KF上のWSL、8 NGSolve threads、BLAS1。CPU thread数の最適化や
A100での実測、複数GPUの並列化、混合精度は今回実行していない。
profile_fixed_tangentのnative timer診断値はこのビルドで非単調・不整合だったため
定量評価に採用しない。perf_counterによる区間実測と対の差分推定を採用する。
接線単独と接線+BDDCの時間差はBDDC追加コストの推定であり、分解単体時間ではない。
