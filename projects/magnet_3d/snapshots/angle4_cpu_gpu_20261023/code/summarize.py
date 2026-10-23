"""Read saved results only; generate compact report, comparison CSV and audits."""
import json,csv,hashlib,ast,math
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
R=Path(__file__).resolve().parents[1]
def read(tag):return json.loads((R/'results'/tag/'result.json').read_text())
names=['production_nearby_1','production_nearby_8','hybrid_nearby_8','fast_CPU8','fast_GPU8','fast_CPU8_repeat']
rows=[];details={};resources={}
for tag in names:
    d=read(tag);f=d.get('base',d.get('forward'));g=d['gradient'];total=f['wall_s']+g['wall_s'];mem=d['memory'];parts={**f['timing_s'],**g['timing_s']}
    row={'case':tag,'DOF':d.get('DOF',498093),'threads':d.get('threads',8),'forward_s':f['wall_s'],'gradient_s':g['wall_s'],'prepared_evaluation_s':total,'module_total_s':d['module_entry_total_s'],'Newton':f['Newton_updates'],'forward_CG':f['CG_total'],'adjoint_CG':g['adjoint_CG_iterations'],'mean_mT':f['mean_mT'],'CV_ppm':f['CV_ppm'],'relative_residual':f['nonlinear_residual'],'peak_RSS_GiB':mem['peak_RSS_bytes']/2**30,'peak_private_GiB':mem['peak_private_bytes']/2**30}
    rows.append(row);details[tag]={'exclusive_parts_s':parts,'prepared_other_s':total-sum(parts.values()),'raw_result':str((Path('results')/tag/'result.json').as_posix())}
    path=R/'results'/tag/'resources.jsonl'
    if path.exists():
        data=[json.loads(l) for l in path.read_text().splitlines()][1:];own=np.array([e['CPU_percent_one_core100']/100 for e in data]);host=np.array([e['host_CPU_percent']*.32 for e in data]);resources[tag]={'samples':len(data),'mean_own_busy_logical_cores':float(own.mean()),'mean_host_busy_logical_cores':float(host.mean()),'mean_other_busy_logical_cores_approx':float(np.maximum(host-own,0).mean())}
with (R/'results/performance.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
small=read('small_validation_8_v2');cold=read('production_cold_8');gpu=read('gpu_production_8');native=read('native_pullback');contract=read('scalar_contraction_check_v2');pair=json.loads((R/'results/FD_process_comparison.json').read_text());candidate=read('candidate_independent_cold_8')
checks=[]
for e in json.loads((R/'provenance.json').read_text()):
    src=hashlib.sha256(Path(e['source']).read_bytes()).hexdigest();cp=hashlib.sha256((R/e['copy']).read_bytes()).hexdigest();assert src==e['sha256']
    checks.append({'source':e['source'],'source_sha256':src,'source_unchanged':True,'copy':e['copy'],'copy_current_sha256':cp,'copy_is_modified_derived_code':cp!=src})
for p in (R/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf-8'))
dump=lambda p,x:p.write_text(json.dumps(x,indent=2)+'\n',encoding='utf-8')
dump(R/'results/source_hash_audit.json',checks)
Gdir=R/'results/production_nearby_8';c=np.load(R/'results/candidate_independent_cold_8/base_data.npz')['coeff'];w=np.load(Gdir/'base_data.npz')['coeff']
coldcheck={'candidate_CV_ppm':candidate['base']['CV_ppm'],'warm_CV_ppm':rows[1]['CV_ppm'],'CV_difference_ppm':candidate['base']['CV_ppm']-rows[1]['CV_ppm'],'coefficient_relative_L2':float(np.linalg.norm(c-w)/np.linalg.norm(c)),'nonlinear_residual':candidate['base']['nonlinear_residual'],'cold_forward_s':candidate['base']['wall_s']}
assert abs(coldcheck['CV_difference_ppm'])<.001 and coldcheck['coefficient_relative_L2']<1e-10
smallg=small['gradient']['gradient_per_rad'][0];fd0=(pair['serial8_v2']['evaluations'][0]['base']['J']-pair['serial8_v2']['evaluations'][1]['base']['J'])/.0005
summary={'utc':datetime.now(timezone.utc).isoformat(),'completed':True,'performance':rows,'exclusive_timing':details,'resource_samples':resources,'CPU_thread_speedup_prepared':rows[0]['prepared_evaluation_s']/rows[1]['prepared_evaluation_s'],'CPU_thread_speedup_module':rows[0]['module_total_s']/rows[1]['module_total_s'],'GPU_linear_trial':gpu,'FD_process_speedup_p2':pair['speedup'],'coarse_component0_refined_FD_relative_error':abs(fd0-smallg)/abs(smallg),'production_mixed_FD_relative_error':cold['mixed_FD']['relative_error'],'native_pullback_residual_error':native['native_deformed_mesh_vs_reference_pullback_residual_scaled_error'],'cold_candidate_check':coldcheck,'source_files_unchanged':len(checks),'optimization':'One nearby descent candidate evaluated repeatedly; no optimizer loop or final optimized design','sampling_limit':'Shared workstation; background CPU/GPU activity present. Observations are not uncontended representative benchmarks.'}
dump(R/'results/summary.json',summary)
table='\n'.join(f"| {x['case']} | {x['forward_s']:.2f} | {x['gradient_s']:.2f} | {x['prepared_evaluation_s']:.2f} | {x['module_total_s']:.2f} | {x['peak_RSS_GiB']:.2f}/{x['peak_private_GiB']:.2f} |" for x in rows)
text=f'''# 3D・4角度の CPU/GPU 高速化検証（2026-10-23）

**CPU 1→8スレッドで、同一の近傍前進＋4角度勾配は153.34→31.55秒（約4.86倍）。RTX 5090の実GPU演算も確認しました。ただし部分GPU化の全体時間は改善が安定せず、現時点で本番採用する根拠は不足しています。**

これは共有負荷下の観測値です。CPUの背景負荷は単独試験でも平均約2～3論理コア分、GPUにも既存アプリの負荷がありました。専有状態の代表ベンチマークや統計的保証とは扱いません。GPUの影響だけで変化しないはずのCPU組立時間にも変動があるため、異なる行の差をそのまま因果的なGPU効果と断定しません。

## 固定した物理・離散化

最新12変数解の位置・高さ・サイズを固定。内側4個は左から5/3/3/5 mm角、本体と磁化を中心回りに同時回転（正角度は+xから+z）。主磁石2個・ヨーク固定、全て奥行60 mm、Br原値・recoil mur=1.05・元の非線形鋼H(B)と逆関数を保持。材料則や求解許容値を変更していません。

本番規模はp4 H1磁気スカラーポテンシャル、498,093 DOF、46,462四面体、外境界±480 mm、外面phi=0。p2/58,078 DOF/±160 mmは開発検証と小規模プロセス比較専用です。粗いケースを本番精度の結果として扱いません。

仮目的はy=0中央断面の楕円10×2 mm、中心(x,z)=(0,18) mmの4,320点・面積重み付き平均|B|基準CV。一次傾斜を除去せず、平均磁場下限を追加せず、ゼロ除算はエラーにします。**3D目的体積は未指定のままです。**

BLAS/OpenMP=1、NGSolveスレッド数だけを変更し、各計算はBELOW_NORMAL。独立プロセス試験以外は逐次実行。外部転送、インストール、設定変更、Lambda起動、repo変更、pushは実施していません。

## 同一候補の実測

全行とも同じ保存済み基準解から同じ微小角度候補へのwarm開始。前進はNewton2回/CG合計82回、随伴CG69回です。勾配は平均正規化分散の4角度微分。最終非線形残差は約2e-15、設定許容値1e-12です。

| ケース | 前進秒 | 勾配秒 | 準備済み評価器合計秒 | Pythonモジュール全体秒 | peak RSS/private GiB |
|---|---:|---:|---:|---:|---:|
{table}

`production_nearby`は4本のR_thetaベクトルを組み立てて随伴との内積を取る方法。`hybrid`は行列作用だけCUDAで、組立・BDDC・他のベクトル処理はCPUです。`fast`は等価なスカラー随伴積分でR_thetaベクトル組立を省きます。`repeat`は時間変動を確認するCPU再測定です。CPU/GPUの計算範囲を揃え、GPU初期化・JIT・CSR変換・行列/ベクトル転送は評価時間に含めています。

準備済み評価器の合計はmesh読込、FES/ROI行列/変形基底の初期構築、保存を除きます。モジュール全体にはこれらが含まれますが、OSのPython起動と終了処理は含みません。新規メッシュ生成は全行0回。各部の重複しない内訳と残余時間は[summary.json](results/summary.json)、表は[performance.csv](results/performance.csv)です。GPU更新サブタイマーはCG時間の内数なので二重加算しません。

CPU1対8の同じベクトル組立方式では、準備済み評価器で{summary['CPU_thread_speedup_prepared']:.3f}倍、モジュール全体で{summary['CPU_thread_speedup_module']:.3f}倍でした。CPU8のスカラー方式は33.86～35.42秒、GPU併用は32.68秒でしたが、先のCPU8ベクトル方式31.55秒より速くありません。数秒の差を安定したGPU利得とは判断できません。

小規模中央差分2評価は、逐次8スレッド{pair['serial8_v2']['external_pair_wall_s']:.3f}秒、2プロセス×4スレッド{pair['parallel4_v2']['external_pair_wall_s']:.3f}秒（{pair['speedup']:.3f}倍）。両方とも全NGSolveスレッド予算8で、プロセス起動・準備・保存込みです。p4や多数ノードへの外挿はしていません。

## 形状勾配の検証

基準四面体のP1変形で磁石内部はsin/cosによる厳密な剛体回転、周囲空気のみ局所変形。主磁石・ヨーク・ROI・遠方は固定。変形勾配Fのdet(F)、F^-T grad(phi)、F^-T grad(v)とBrの回転を全て微分します。鋼の接線は元の非線形構成則の整合接線。接触検査、det(F)>0.4、変形条件数<4を求解前に確認します。今回の近傍候補は最小det(F)=0.999112、最小実形状間隔1.579743 mmでした。

目的はJ=Var(|B|)/mean(|B|)^2。固定ROIで直接形状項はゼロ。K^T lambda=J_phiからdJ/dtheta=-lambda^T R_thetaを計算します。状態随伴だけではなく、**形状と磁化の両方を含む4角度微分**を確認しました。

- 4成分の中央差分（p2、h=0.001 rad）の最大相対差0.01374%。小さい第1成分をh=0.00025 radで再確認した差は{summary['coarse_component0_refined_FD_relative_error']*100:.6f}%。
- 混合方向Taylor残差はh=0.01/0.005/0.0025で1.372e-8/3.439e-9/8.609e-10。ほぼ2次。
- 本番p4混合方向の目的微分差は{cold['mixed_FD']['relative_error']*100:.6f}%。残差方向微分の差は3.70e-11。
- 物理メッシュを実際に変形した通常残差と、基準領域の引戻し残差の差は{summary['native_pullback_residual_error']:.3e}（source norm基準、p2）。
- スカラー随伴積分と4本の完全な残差微分ベクトル法の勾配差は5.5e-16相対。積分次数10→12の最大勾配差4.74e-20。8スレッドの4方向積分は中央値4.642秒（1 warmup＋3回）。
- GPU接線作用差7.74e-16相対、GPU随伴を用いた4角度勾配差3.33e-14相対。候補の完全な前進＋勾配でも全ROI磁場成分差<1e-16 T、勾配差<3e-13相対。

今回の変形基準から±0.08 radを超える変更はエラーにします。これは全最適化の物理角度制限ではなく、今回実装した局所変形の信頼範囲です。広い探索の参照更新・再メッシュは未実装・未検証で、本番最適化は開始していません。

## cold独立確認と一つの近傍候補

基準角のcold前進は66.255秒、CV4838.603922 ppm、平均46.118350148 mT。近傍候補は角度約[-104.510824,60.116623,-60.131620,104.554418]度、CV4830.780436 ppm、平均46.113779568 mTでした。これは性能検証のための一つの微小降下候補で、収束した最適解ではありません。

同じ候補をphi全自由度ゼロからCPU FP64で独立に再求解しました。cold前進{coldcheck['cold_forward_s']:.3f}秒、CV差{coldcheck['CV_difference_ppm']:.3e} ppm、状態係数相対差{coldcheck['coefficient_relative_L2']:.3e}、非線形残差{coldcheck['nonlinear_residual']:.3e}。数値一致は物理モデルや空間離散化の誤差をゼロにするものではなく、以前の3D材料・境界・メッシュ留保を引き継ぎます。

## GPU実測の範囲と優先順位

Python3.11.9、NGSolve6.2.2608はCUDA無効/MPI無効、ngsolve.gpu.backend='host'。しかし既存Windows CUDA13.2/NVRTC/driver610.88が使えたため、新規導入なしでRTX5090（compute capability12.0、32GB級）上のFP64 CSR演算を実行しました。CPUエミュレーションではありません。

実接線の37,404,033非ゼロ、CSR約450.84MB。CPU8の行列作用中央値22.968 ms、GPU常駐の同期した反復平均0.282 ms、HtoD＋kernel＋DtoH中央値1.820 ms（1 warmup＋30回）。後者を全FEMや全勾配の速度比として使いません。

同一接線・同一残差基準の随伴CGはCPU6.919秒→hybrid5.091秒、69反復で一致。初回のCSR変換・CUDA初期化/JIT・行列転送まで含むhybrid線形処理は5.882秒。hybrid5.091秒のうちGPU行列作用と転送は合計0.185秒で、残り約4.906秒はCPU前処理・ベクトル演算・制御等です。

推奨順位:

1. 検証済みCPU8、固定ROIキャッシュ、近傍warm start、Newton内BDDC再利用を維持。スカラー随伴積分は同値性を確認した採用候補。ただし全体速度は共有負荷で再測定が必要。
2. GPUを本格化するなら、行列作用だけでなく前処理・Krylovベクトルをデバイス常駐にし、往復とCPU残留を削減。現BDDCをそのままGPUへ移せるとは確認していません。
3. 非線形H1残差・接線のmatrix-free/要素カーネル、材料則、形状AD積分のGPU対応を検証。公式H1拡散例の成功は今回の非線形BH＋形状微分全体の対応証拠にはなりません。
4. Lambda/A100・MPI・複数GPUは未実測。A100の速度予測値を作っていません。同じFP64、同じメッシュ、同じ非線形/線形残差、同じROI磁場成分/目的/勾配をDeer cold検証と比較する計画です。現CUDAラッパーはWindows用で、LinuxへのDLL/APIロード部分の移植と確認が必要です。

NGSolve公式GPU経路は[Matrix-free GPU tutorial](https://docu.ngsolve.org/latest/i-tutorials/unit-5.6-gpu/matrixfree.html)、形状引戻しは[Shape derivative tutorial](https://docu.ngsolve.org/latest/i-tutorials/unit-7-optimization/03b_Shape_Derivative_Laplace_FullyAuto.html)、今回の既存ランタイムAPIは[NVRTC13.2](https://docs.nvidia.com/cuda/archive/13.2.0/nvrtc/index.html)を確認しました。今後の別候補は[PETSc GPU roadmap](https://petsc.org/release/overview/gpu_roadmap/)です。

## 障害・保存・再実行

WSL一覧取得 `wsl --list --verbose` はE_ACCESSDENIEDで読み取れませんでした。再設定や制限迂回はしておらず、Linux/WSLのNGSolve GPU実行は未確認です。既存Windows CUDAで今回の限定実測は完了できたので、追加ユーザー承認は求めていません。将来フルNGSolve GPU環境を導入する場合は独立環境・CUDA対応ビルドと正式な実行権限を別途確認する必要があります。

開発中のCF勾配APIエラー、積分API引数エラー、監視ファイル置換失敗、並列プロセスの共有status競合は生ログを保持。監視は追記式、statusは各run専用に変更し、失敗した並列試験を新tagで再実施しました。初回production_cold_8の監視は途中停止しましたが、求解・勾配・結果保存は完了し、プロセス自身のOSピークメモリを取得しています。

原本{len(checks)}ファイルのSHA256は不変。元結果・repoを上書きせず、このフォルダだけに実験コードと結果を保存しました。`benchmark.py`はコピー後に進捗記録を修正した派生コードで、入力コピーが全て原本と同じとは主張しません。[source_hash_audit.json](results/source_hash_audit.json)で区別しています。実装は独立実験用で、本番評価器への統合・commit/pushはしていません。

再実行は別の独立フォルダへcode/config/inputs/inputs_2dをコピーして行い、既存tagへ上書きしないでください。既存Pythonは`C:/dev/ngsolve_femm_compare/.venv/Scripts/python.exe`です。`angle_shape.py --tag NEW --model depth60_boundary480_p4 --threads 8 --mode production --cold`でcold＋勾配検証、`gpu_fem_trial.py --tag NEW --model depth60_boundary480_p4 --threads 8`で実接線GPU試験を実行できます。Pythonの`-B -u -X utf8`を使用。全性能試験は逐次とし、2×4スレッド差分比較だけ`fd_pair_retry.py`を使用します。`final_trials.py`やfast/hybridスクリプトは先行の保存済み比較データを入力とするため、参照tagを確認してください。

原本のmesh/solutionと新しいstate/adjoint/残差微分配列はローカルに保存し、軽量配布ZIPから除外します。Library障害の再試行も行っていません。
'''
(R/'README.md').write_text(text,encoding='utf-8')
print(json.dumps({'completed':True,'summary':str(R/'results/summary.json'),'sources_unchanged':len(checks),'cold_candidate':coldcheck}))
