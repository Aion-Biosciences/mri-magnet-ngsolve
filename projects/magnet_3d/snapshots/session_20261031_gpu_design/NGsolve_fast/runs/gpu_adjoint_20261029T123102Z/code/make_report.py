"""Summarize this recorded experiment without rerunning numerical solves."""
import json,math,statistics,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read(path):return json.loads((ROOT/path).read_text(encoding='utf-8-sig'))
def main():
    cmp=read('validation/CPU_GPU_comparison.json')
    fixed=read('results/fixed_tangent_p4/result.json')
    adj=read('results/adjoint_p4_v1/result.json')
    geom=read('validation/geometry_motion.json')
    assert all(r['complete'] for r in (cmp,fixed,adj,geom))
    for label in ('p4_cpu_t8_v2','p4_gpu_t8','p5_cpu_t8','p5_gpu_t8','fixed_tangent_p4','adjoint_p4_v1'):
        assert read(f'results/{label}/status.json')['stage']=='complete'
    taylor=[]
    for k,name in enumerate(('inner_pair_0','main_and_yoke','mixed_all_10')):
        group=adj['nonlinear_Taylor_checks'][k*3:k*3+3]
        assert len(group)==3
        for key in ('J','mean_T'):
            e=[abs(r['objectives'][key]['Taylor_remainder']) for r in group]
            rates=[math.log(e[i]/e[i+1],2) for i in (0,1)]
            exact=group[-1]['objectives'][key]['adjoint_directional_derivative']
            rich=2*group[-1]['objectives'][key]['FD_forward']-group[-2]['objectives'][key]['FD_forward']
            error=abs(rich-exact)/abs(exact)
            assert min(rates)>1.8 and error<1e-4
            taylor.append(dict(direction=name,objective=key,orders=rates,Richardson_relative_error=error))
    cg={b:statistics.median([r['cg_s'] for r in fixed['CG'] if r['backend']==b]) for b in ('cpu','gpu')}
    apply={r['backend']+'_'+r['operator']:r['median_s'] for r in fixed['apply']}
    assembly={key:statistics.median([r[key] for r in fixed['assembly']]) for key in ('tangent_only_s','tangent_and_BDDC_s','incremental_BDDC_estimate_s')}
    events=[json.loads(line) for line in (ROOT/'results/adjoint_p4_v1/progress.jsonl').read_text().splitlines()]
    get=lambda stage:next(r['elapsed_s'] for r in events if r['stage']==stage)
    adjoint_wall=get('residual_shape_FD')-get('observation_operator')
    residual=max(r['relative_error'] for r in adj['residual_shape_checks'] if r['epsilon']==1e-5)
    geometry=max(r['max_material_volume_relative_error'] for r in geom['checks'])
    acceptance=dict(complete=True,reference_unchanged=cmp['reference_integrity'],CPU_GPU=cmp['comparisons'],
        fixed_tangent=dict(CG_median_seconds=cg,CG_speedup=cg['cpu']/cg['gpu'],apply_median_seconds=apply,assembly=assembly,
            native_timer_deltas_used=False,reason='Native snapshots were nonmonotonic/inconsistent; paired perf_counter wall measurements are used.'),
        adjoint=dict(gradient_wall_seconds=adjoint_wall,gradient_timing_scope='From observation construction through all 10 gradients, includes light state derivative checks; excludes residual finite differences and nonlinear Taylor solves.',
            residual_derivative_max_relative_error=residual,ROI_operator_relative_error=adj['observation_relative_field_error'],
            Taylor=taylor,material_volume_max_relative_error=geometry,gradients_per_radian=adj['gradients_per_radian'],
            scope='CPU p4 adjoints on the saved adopted design; fixed-topology exact-solid ALE. No optimizer/remeshing integration or stationarity certification.'),
        validated_software='WSL2 Ubuntu24.04; Python3.11.15; NGSolve6.2.2608 CUDA; FP64; RTX5090; i9-14900KF; NGSolve8threads/BLAS1',
        limitations=cmp['limitations'])
    (ROOT/'validation/acceptance.json').write_text(json.dumps(acceptance,indent=2)+'\n')
    lines=['RTX 5090 GPU化・2右辺随伴法 実装検証結果','測定日: 2026-10-29（日本時間）','',
        '結論: CGとBDDC適用のGPU化、CPU組立/BDDC構築の切り分け、2右辺随伴法の実装と検証を完了。',
        'referenceの全110ファイルは作業前後のSHA256が一致。最適化本体・物理条件は変更していない。','',
        '同一保存メッシュ・同一精度でのcold非線形求解（秒）',
        '要素次数  自由度       CPU          GPU          全求解倍率   CG区間倍率']
    for r in cmp['comparisons']:
        lines.append(f"p{r['order']}       {r['DOF']:9d}   {r['CPU_seconds']:10.3f}   {r['GPU_seconds']:10.3f}   {r['speedup']:8.3f}x   {r['CG_speedup']:8.3f}x")
    lines += ['', 'CPUはi9-14900KF、WSL2、8 NGSolve threads/BLAS1。GPUはRTX5090、FP64。',
        '全求解はフォーム準備・残差・接線/BDDC構築・転送・CG・真の残差確認・線探索を含む。',
        'import、保存メッシュ読込、メッシュ生成、ROI/保存、最適化全体は分母に含めない。',
        '各次数・backendのcold求解は1回ずつ。別途、同一固定接線で交互に3回測定した。',
        'CPU thread最適化や他のアプリの負荷の完全排除は行っていない。A100の測定ではない。','',
        'CPU/GPU数値一致']
    for r in cmp['comparisons']:
        lines += [f"p{r['order']}: phi相対差 {r['potential_relative_difference']:.3e}; ROI B最大成分差 {r['ROI_max_component_difference_T']:.3e} T; J絶対差 {r['J_absolute_difference']:.3e}",
            f"  非線形残差 CPU {r['CPU_nonlinear_residual']:.3e}, GPU {r['GPU_nonlinear_residual']:.3e}; CG総反復 CPU/GPU {r['CPU_CG_iterations']}/{r['GPU_CG_iterations']}"]
    lines += ['元のNewton収束基準1e-12、CG許容値・継続条件、BDDC更新頻度、鋼の材料則・積分則を保持。',
        'CPU/GPUとも平均磁場はp4で52.61651775372967 mT、p5で52.62089680407955 mT。',
        'Br、長さのm/mm、磁束密度T、ROI面積重み、目的関数と制約を変更していない。','',
        '既存の凍結証拠との比較も実施した。保存phiの相対差は最大約5e-14。',
        '過去ROI配列にはp4最大1.25e-8 T、p5最大2.21e-10 Tの成分差がある。',
        '保存phiを今回と同じ点評価で再評価した場合の最大成分差は:']
    for r in cmp['comparisons']:
        lines.append(f"  p{r['order']}: {r['CPU_vs_frozen_reference_reevaluated_ROI_max_component_difference_T']:.3e} T")
    lines += ['したがってこの過去配列との差はGPU求解由来ではない。点評価・要素境界選択等の差が考えられる。',
        'CPU/GPU比較には同じ実行環境・同じROI点評価を用いた。','',
        '固定接線p4での反復測定（中央値）',
        f"CG（71反復）: CPU {cg['cpu']:.4f}s / GPU {cg['gpu']:.4f}s = {cg['cpu']/cg['gpu']:.3f}倍。",
        f"疎行列積1回: CPU {apply['cpu_sparse_matvec']*1000:.3f} ms / GPU {apply['gpu_sparse_matvec']*1000:.3f} ms。",
        f"BDDC適用1回: CPU {apply['cpu_BDDC_apply']*1000:.3f} ms / GPU {apply['gpu_BDDC_apply']*1000:.3f} ms。",
        f"接線のみ: {assembly['tangent_only_s']:.3f}s; 接線+BDDC構築: {assembly['tangent_and_BDDC_s']:.3f}s。",
        f"対の差から推定したBDDC追加コスト: {assembly['incremental_BDDC_estimate_s']:.3f}s。",
        '追加コストは因数分解単体ではなく、BDDCに必要な局所行列処理・構築等を含む。',
        '内部native timerは非単調・不整合があり、数値評価から除外した。生診断値は証拠として保持。','',
        'GPU化後に残った時間（p5）']
    r=cmp['comparisons'][1];t=r['GPU_timing_s']
    for label,keys in [('CPU接線+BDDC更新',['tangent_and_BDDC_refresh']),('CPU接線のみ',['tangent_only']),
        ('CUDA CG',['cg_s']),('行列+BDDC転送/変換',['matrix_to_device','preconditioner_to_device']),
        ('CPU非線形/線探索残差',['nonlinear_residual','line_search_residual'])]:
        lines.append(f"  {label}: {sum(t[k] for k in keys):.3f}s")
    lines += ['GPUのBDDC適用はDeviceSparseCholeskyとDeviceSparseMatrixで実行される。',
        'BDDCの構築と数値分解はCPU。PythonのCG制御もCPUで、スカラー縮約では同期する。',
        '次のGPU移植候補はCPU組立とBDDC構築。今回の数値一致と分離測定を基準に進められる。','',
        '2右辺随伴法（GPUから独立したCPU実装）',
        'Jと平均磁場mu[T]の右辺を、元の4万点の離散ROI評価そのものから作成。',
        '収束点でKを再組立し、K^T lambda_J=J_phi、K^T lambda_mu=mu_phiを解く。',
        '10角度の勾配は -lambda^T R_theta。磁石形状、Br回転、主磁石とヨーク切削を含む。',
        'ROI要素を固定して空気を調和変形し、固定物理ROIの直接形状項を0に保つ。',
        f"勾配構築区間: {adjoint_wall:.3f}s（状態微分の軽量検査を含む。検証用再求解は除外）。",
        f"ROI評価作用素の相対差: {adj['observation_relative_field_error']:.3e}。",
        f"10変数すべての残差形状微分 vs 中心差分: 最大相対差 {residual:.3e}（h=1e-5 rad）。"]
    for name,s in adj['adjoint_linear'].items():lines.append(f"  {name}随伴: {s['iterations']} CG反復、真の線形相対残差 {s['actual_relative_residual']:.3e}。")
    lines += ['非線形再求解は3方向×3幅=9回。すべて元の1e-12条件を満たしてから採用。',
        '内側1ペア、主磁石+ヨーク、10変数を含む混合方向で検証した。',
        '主角は下限7度なので可行な正方向を用いた。摂動幅は1e-4、5e-5、2.5e-5 rad。',
        'Taylor剰余の収束次数と片側差分のRichardson外挿誤差:']
    for c in taylor:lines.append(f"  {c['direction']} / {c['objective']}: 次数 {c['orders'][0]:.4f}, {c['orders'][1]:.4f}; 外挿相対誤差 {c['Richardson_relative_error']:.3e}")
    lines += [f"10個の個別形状変形で材料体積を検証: 最大相対誤差 {geometry:.3e}。",
        'gap>=0.5mm、ヨーク残厚>=3mm、主角範囲、固定外境界、奥行60mmを保持。',
        'Taylor検証中の平均磁場は52.6mT程度で、28mT以上の条件を満たす。','',
        '適用範囲と次の段階',
        '随伴は最終採用設計のp4・固定トポロジーで検証した。再メッシュ手続きの導関数ではない。',
        'SLSQPへの組込み、大きな設計変更のメッシュ品質管理、最適化軌道の検証はまだ実施していない。',
        'p5随伴、A100、複数GPU、混合精度は未検証。最適化全体の高速化倍率は主張しない。',
        '既存SLSQPへ接続する際はJ勾配に1/initial_J、mu勾配に1/0.028、変数スケール0.1radを適用。',
        '幾何制約の評価・微分は既存design3d/outer_geometryの定義を保持する。','',
        '再実行手順: ../README.txt',
        '詳細: ../validation/acceptance.json, CPU_GPU_comparison.json, geometry_motion.json',
        '固定接線: ../results/fixed_tangent_p4/result.json',
        '随伴: ../results/adjoint_p4_v1/result.json と gradients.json',
        '環境: ../validation/environment.json と ../requirements-gpu-linux.txt',
        '初回p4_cpu_t8は診断timerのNaNをJSON保存した際に停止。修正後のp4_cpu_t8_v2のみを採用。']
    (ROOT/'output/RESULTS.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(dict(complete=True,fixed_CG_medians=cg,adjoint_s=adjoint_wall,Taylor=taylor),indent=2))

if __name__=='__main__':main()
