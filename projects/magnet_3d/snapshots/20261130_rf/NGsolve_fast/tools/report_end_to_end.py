"""Report only completed full runs and their independent endpoint checks."""
import argparse,json,math,hashlib,time,datetime
from pathlib import Path
import manage

def gradient_wall_times(run):
    """Sequential gradient batches; concurrent FD workers are counted once."""
    rows=[json.loads(line) for line in (run/'progress.jsonl').read_text().splitlines() if line.strip()]
    started=None;durations=[]
    for row in rows:
        if row['stage'] in ('gradient_batch','adjoint_gradient'):
            assert started is None,'Overlapping gradient batches'
            started=datetime.datetime.fromisoformat(row['utc'])
        elif row['stage']=='gradient_complete':
            assert started is not None,'Missing gradient batch start'
            durations.append((datetime.datetime.fromisoformat(row['utc'])-started).total_seconds());started=None
    assert started is None,'Incomplete gradient batch'
    return dict(clock='UTC log boundaries, wall time (parallel FD counted once)',batches=len(durations),
                total_s=sum(durations),minimum_s=min(durations),maximum_s=max(durations),durations_s=durations)

def curve(run,result,host):
    initial=manage.read(run/'baseline/fit_result.json')
    baseline=host['baseline_seconds']
    points=[dict(seconds=baseline,J=initial['J'],RMS_ppm=initial['weighted_RMS_ppm'])]
    rows=[json.loads(line) for line in (run/'progress.jsonl').read_text().splitlines() if line.strip()]
    first=next(r for r in rows if r['stage']=='optimization_started')
    start=datetime.datetime.fromisoformat(first['utc'])
    for row in rows:
        if 'best_weighted_RMS_ppm' not in row:continue
        value=row['best_weighted_RMS_ppm'];J=(value*1e-6)**2
        seconds=baseline+(datetime.datetime.fromisoformat(row['utc'])-start).total_seconds()
        seconds=min(host['optimization_seconds'],seconds)
        if J<points[-1]['J']*(1-1e-12):points.append(dict(seconds=seconds,J=J,RMS_ppm=value))
    points.append(dict(seconds=host['optimization_seconds'],J=result['selected']['J'],RMS_ppm=result['selected']['weighted_RMS_ppm']))
    return points

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--gpu-run',required=True);parser.add_argument('--cpu-run',required=True)
    args=parser.parse_args();gpu=manage.checked_run(args.gpu_run);cpu=manage.checked_run(args.cpu_run)
    checks=manage.read(gpu/'independent_checks/results.json')
    initial_gpu=manage.read(gpu/'baseline/fit_result.json');initial_cpu=manage.read(cpu/'baseline/fit_result.json')
    initial_agreement={key:abs(initial_gpu[key]-initial_cpu[key]) for key in ('J','mean_mT','weighted_RMS_ppm')}
    assert initial_agreement['J']<1e-12 and initial_agreement['mean_mT']<1e-8
    initial_mesh_hashes={label:hashlib.sha256(path.read_bytes()).hexdigest() for label,path in [
        ('gpu_adjoint',gpu/'baseline/results/field/mesh.vol'),('cpu_fd',cpu/'baseline/runs/state/mesh.vol')]}
    assert len(set(initial_mesh_hashes.values()))==1,'Initial meshes differ'
    assert initial_gpu['DOF']==initial_cpu['DOF'] and initial_gpu['accuracy']==initial_cpu['accuracy']
    for attempt in range(15):
        try:host_clock=json.loads((gpu/'validation/host_clock.json').read_text(encoding='utf-8-sig'))
        except (FileNotFoundError,json.JSONDecodeError):host_clock={}
        if host_clock.get('complete'):break
        time.sleep(1)
    else:raise RuntimeError('Windows host timing is not complete; refuse drifting WSL wall-time comparison')
    data={};curves={}
    for label,run in [('gpu_adjoint',gpu),('cpu_fd',cpu)]:
        result=manage.read(run/'end_to_end.json');assert result['complete'] and checks[label]['complete']
        phases=[manage.read(run/path) for path in result['phase_results']]
        evaluations=[manage.read(path) for path in (run/'evaluations').glob('*/fit_result.json')]
        max_nonlinear_residual=max(r['nonlinear_residual'] for r in [manage.read(run/'baseline/fit_result.json'),*evaluations])
        assert max_nonlinear_residual<1e-12
        ref=manage.read(run/'validation/reference_before.json')
        now={p.relative_to(manage.ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (manage.ROOT/'reference').rglob('*') if p.is_file()}
        assert ref==now
        code_before=manage.read(run/'validation/code_manifest.json')
        code_after={name:hashlib.sha256((run/name).read_bytes()).hexdigest() for name in code_before}
        assert code_before==code_after,'Solver code changed during the measurement'
        endpoint=checks[label]['checks']['p5']
        verification={case:{key:row[key] for key in ('J','weighted_RMS_ppm','mean_mT','nonlinear_residual','minimum_gap_mm')}
            for case,row in checks[label]['checks'].items()}
        host=host_clock['methods'][label]
        duration=lambda end,begin:(datetime.datetime.fromisoformat(end)-datetime.datetime.fromisoformat(begin)).total_seconds()
        expected=duration(host['finish_utc'],host['start_utc'])+(host['baseline_seconds'] if label=='gpu_adjoint' else 0)
        assert abs(host['optimization_seconds']-expected)<1e-4,'Host timer disagrees with UTC boundaries'
        assert abs(host['validation_seconds']-duration(host['validation_finish_utc'],host['validation_start_utc']))<1e-4
        assert 0<host['baseline_seconds']<host['optimization_seconds']
        assert host['validation_seconds']>0
        assert abs(host['total_seconds']-host['optimization_seconds']-host['validation_seconds'])<1e-6
        data[label]=dict(optimization_wall_s=host['optimization_seconds'],validation_wall_s=host['validation_seconds'],
            total_wall_s=host['total_seconds'],WSL_monotonic_optimization_s=result['full_optimization_wall_s'],FEM_evaluations_including_baseline=1+len(evaluations),
            major_iterations=sum(r['iterations'] for r in phases),gradient_calls=sum(r['gradient_evaluations'] for r in phases),
            termination=result['termination'],raw_J=result['selected']['J'],p5_J=endpoint['J'],p5_RMS_ppm=endpoint['weighted_RMS_ppm'],
            p5_mean_mT=endpoint['mean_mT'],minimum_gap_mm=endpoint['minimum_gap_mm'],remaining_yoke_mm=endpoint['geometry_guard']['outer_remaining_thickness_mm'],
            settings=manage.read(run/'benchmark_settings.json'),independent_checks=verification,gradient_wall_times=gradient_wall_times(run),
            all_fields_converged=True,max_optimization_nonlinear_residual=max_nonlinear_residual,
            reference_unchanged=len(now),code_files_unchanged=len(code_after))
        if label=='gpu_adjoint':
            gradients=[manage.read(path) for path in [run/'baseline/gradient.json',*(run/'evaluations').glob('*/gradient.json')]]
            residual=max(s['actual_relative_residual'] for g in gradients for s in g['linear'].values())
            sampling=max(g['saved_sample_max_error_T'] for g in gradients)
            assert residual<1e-9 and sampling<1e-12
            data[label]['adjoint_checks']=dict(fields=len(gradients),max_true_linear_residual=residual,max_saved_sample_error_T=sampling)
        curves[label]=curve(run,result,host)
    speed=data['cpu_fd']['optimization_wall_s']/data['gpu_adjoint']['optimization_wall_s']
    total_speed=data['cpu_fd']['total_wall_s']/data['gpu_adjoint']['total_wall_s']
    quality=data['gpu_adjoint']['p5_J']/data['cpu_fd']['p5_J']
    initial=manage.read(gpu/'baseline/fit_result.json')['J'];targets=[]
    for fraction in (.1,.05,.02):
        target=initial*fraction;row=dict(target_J=target,initial_fraction=fraction)
        for label,points in curves.items():row[label]=next((p['seconds'] for p in points if p['J']<=target),None)
        if row['gpu_adjoint'] and row['cpu_fd']:row['speedup']=row['cpu_fd']/row['gpu_adjoint']
        targets.append(row)
    summary=dict(complete=True,methods=data,optimization_speedup=speed,including_independent_validation_speedup=total_speed,
        GPU_over_CPU_p5_J_ratio=quality,time_to_common_target=targets,curves=curves,initial_CPU_GPU_absolute_differences=initial_agreement,
        initial_mesh_SHA256=initial_mesh_hashes,initial_DOF=initial_gpu['DOF'],
        scope='Measured full optimization from the original initial design through the original stopping policy. Methods ran sequentially on the same local PC. Final checks use the same CPU backend.',
        host_clock=host_clock,curve_timing='Intermediate milestones use UTC log timestamps aligned to the host baseline; endpoint durations use Windows host NTFS timestamps. Subsecond-to-second boundary uncertainty.',
        caveat='Whole implementation comparison: GPU kernels, replacement of remeshed finite differences by two adjoints, and different checkpoint output policies. CPU retains original per-Newton checkpoints; GPU saves final fields and iteration history. Different optimizer paths are expected; speed must be assessed with endpoint quality. No global-optimum or KKT certification.')
    manage.write(gpu/'output/end_to_end_comparison.json',summary)
    lines=['最適化全体の実測比較','',
        '元の初期設計、同じ目的・物理制約、p4/mesh scale1.3/外境界480mm、同じNewton/CG精度。',
        'SLSQP最大25反復。上限到達時は最良可行点から最大10反復継続。ftol=1e-5。',
        '元の5ステップの実用停滞条件も保持。最終cold/p5/外境界960mmは共通CPU実装で独立検証。',
        'CPU FD: 2 workers x 8 NGSolve threads。GPU随伴: 1 worker x 8 CPU threads + RTX5090。',
        'BLAS1、Linux nice0。GPU/CPU方式は同時実行せず、GPU方式→CPU方式の順で計測。','',
        f"初期メッシュのSHA256は両方式で一致。初期自由度={initial_gpu['DOF']}。",
        '計時はWindowsホストの段階開始・終了ファイル時刻を採用。WSL monotonic時計のずれを確認したため、',
        'WSLの内部工程タイマーやend_to_end.jsonのmonotonic値とは区別する。境界誤差は秒程度以下。','',
        '方式          最適化[min]  最終検証込み[min]  FEM評価数  勾配呼出  SLSQP反復  p5 RMS[ppm]  p5平均[mT]']
    for label in ('cpu_fd','gpu_adjoint'):
        r=data[label]
        lines.append(f"{label:12s} {r['optimization_wall_s']/60:11.3f} {r['total_wall_s']/60:16.3f} {r['FEM_evaluations_including_baseline']:9d} {r['gradient_calls']:9d} {r['major_iterations']:9d} {r['p5_RMS_ppm']:12.3f} {r['p5_mean_mT']:11.6f}")
        lines.append('  終了理由: '+r['termination']['reason'])
        lines.append(f"  勾配バッチの合計壁時計時間: {r['gradient_wall_times']['total_s']/60:.3f} min (UTCログ境界、最適化時間に内包)")
        lines.append(f"  初期場を含む全候補の最大非線形残差: {r['max_optimization_nonlinear_residual']:.3e}")
    lines += ['',f'最適化の実測倍率: {speed:.3f} 倍',f'共通CPUの独立最終検証を含む倍率: {total_speed:.3f} 倍',
        f'最終p5目的JのGPU/CPU比: {quality:.6f}（小さい方が良い）。','']
    if quality>1.01:lines.append('GPU方式の最終目的はCPU方式より1%以上大きい。上記時間比を同品質までの高速化とは扱えない。')
    for row in targets:lines.append('共通目標 '+json.dumps(row,ensure_ascii=False))
    lines += ['', '独立CPU検証（cold=p4、p5=5次要素、outer=外境界960mm）:']
    for label in ('cpu_fd','gpu_adjoint'):
        for case,row in data[label]['independent_checks'].items():
            lines.append(f"  {label} {case}: RMS={row['weighted_RMS_ppm']:.3f} ppm, mean={row['mean_mT']:.6f} mT, nonlinear residual={row['nonlinear_residual']:.3e}")
    lines += ['', '初期場のcold求解、候補メッシュ生成、全線探索、収束済み場のROI評価、勾配計算、保存・プロセス起動を含む壁時計時間。',
        'FEM評価数は初期場と最適化中の評価。独立最終検証の3場/方式は別枠で最終検証込み時間に含む。',
        'CPUの並列ジョブ時間を足し合わせた値ではない。GPUの事前一致検査は除外し、初期場計算時間は加算。',
        'CPU原実装のNewton毎checkpoint保存も含む。GPU実装は最終場と反復履歴を保存するため、保存処理の差も時間比に含む。',
        'GPU随伴は現在の再メッシュ上で局所ALE形状微分を計算する。メッシュ生成アルゴリズムの微分ではない。',
        '全採用場が収束基準を満たし、最終3条件で平均>=28mT・gap>=0.5mm・ヨーク残厚>=3mmを確認。',
        f"reference全{data['cpu_fd']['reference_unchanged']}ファイルのSHA256は一致。大域最適や厳密KKTの認証ではない。",
        '詳細: end_to_end_comparison.json、../end_to_end.json、../independent_checks/results.json']
    (gpu/'output/END_TO_END_RESULTS.txt').write_text('\n'.join(lines)+'\n',encoding='utf8')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(9,5),layout='constrained')
    for label,title,color in [('cpu_fd','CPU + finite differences','#4477aa'),('gpu_adjoint','RTX 5090 + two adjoints','#cc6677')]:
        points=curves[label];ax.step([p['seconds']/60 for p in points],[p['RMS_ppm'] for p in points],where='post',label=title,color=color)
        ax.scatter([points[-1]['seconds']/60],[points[-1]['RMS_ppm']],color=color,s=22)
    ax.set(yscale='log',xlabel='Measured optimization wall time [min]',ylabel='Best feasible objective RMS [ppm]',title='Full D05 optimization: identical initial design and stopping policy')
    ax.grid(True,which='both',alpha=.25);ax.legend();fig.savefig(gpu/'output/optimization_progress.png',dpi=170);plt.close(fig)
    print(json.dumps({k:summary[k] for k in ('complete','optimization_speedup','including_independent_validation_speedup','GPU_over_CPU_p5_J_ratio')},indent=2))

if __name__=='__main__':main()
