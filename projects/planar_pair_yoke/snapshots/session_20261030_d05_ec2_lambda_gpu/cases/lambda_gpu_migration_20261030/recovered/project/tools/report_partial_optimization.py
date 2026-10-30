"""User-requested estimate after stopping the CPU comparison; no FEM solves."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import manage
from report_end_to_end import curve


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def seconds(end, start):
    return (dt.datetime.fromisoformat(end)-dt.datetime.fromisoformat(start)).total_seconds()


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--gpu-run',required=True)
    ap.add_argument('--cpu-run',required=True)
    args=ap.parse_args()
    gpu=manage.checked_run(args.gpu_run);cpu=manage.checked_run(args.cpu_run)
    stopped=read(cpu/'user_stop.json');assert stopped['stopped_at_user_request']
    host=read(gpu/'validation/host_clock.partial_stop.json')
    full=read(gpu/'end_to_end.json');assert full['complete']
    phases=[read(gpu/p) for p in full['phase_results']]
    gpu_n=sum(p['iterations'] for p in phases)
    gpu_s=host['methods']['gpu_adjoint']['optimization_seconds']
    rows=[json.loads(line) for line in (cpu/'progress.jsonl').read_text().splitlines() if line.strip()]
    last=next(r for r in reversed(rows) if r['stage'] in ('optimizer_iteration','rejected_infeasible_geometry_iterate'))
    cpu_n=last['iteration'];assert cpu_n>0
    cpu_s=seconds(stopped['stop_requested_utc'],host['methods']['cpu_fd']['start_utc'])
    completed_s=seconds(last['utc'],host['methods']['cpu_fd']['start_utc'])
    projected=cpu_s/cpu_n*gpu_n
    completed_projected=completed_s/cpu_n*gpu_n
    cpu_best=read(cpu/'results/best_feasible.json')
    cpu_host=dict(host['methods']['cpu_fd'],optimization_seconds=cpu_s)
    curves={'cpu_fd':curve(cpu,dict(selected=cpu_best),cpu_host),
            'gpu_adjoint':curve(gpu,full,host['methods']['gpu_adjoint'])}
    initial=read(gpu/'baseline/fit_result.json')
    targets=[]
    for fraction in (.1,.05,.02):
        target=initial['J']*fraction
        row=dict(initial_J_fraction=fraction,target_J=target,target_RMS_ppm=target**.5*1e6)
        for label,points in curves.items():
            row[label+'_seconds']=next((p['seconds'] for p in points if p['J']<=target),None)
        if row['cpu_fd_seconds'] is not None and row['gpu_adjoint_seconds'] is not None:
            row['measured_time_to_target_speedup']=row['cpu_fd_seconds']/row['gpu_adjoint_seconds']
        targets.append(row)
    audits={}
    for label,run in [('gpu_adjoint',gpu),('cpu_fd',cpu)]:
        fit_files=[run/'baseline/fit_result.json',*(run/'evaluations').glob('*/fit_result.json')]
        fits=[read(p) for p in fit_files]
        max_res=max(r['nonlinear_residual'] for r in fits)
        assert max_res<1e-12
        reference=read(run/'validation/reference_before.json')
        now={p.relative_to(manage.ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
             for p in (manage.ROOT/'reference').rglob('*') if p.is_file()}
        assert reference==now
        manifest=read(run/'validation/code_manifest.json')
        assert all(hashlib.sha256((run/name).read_bytes()).hexdigest()==value for name,value in manifest.items())
        audits[label]=dict(converged_FEM_fields_including_baseline=len(fits),max_nonlinear_residual=max_res,
                           reference_files_unchanged=len(now),solver_code_files_unchanged=len(manifest))
    meshes=[gpu/'baseline/results/field/mesh.vol',cpu/'baseline/runs/state/mesh.vol']
    mesh_hashes=[hashlib.sha256(p.read_bytes()).hexdigest() for p in meshes]
    assert len(set(mesh_hashes))==1
    gradients=[read(p) for p in [gpu/'baseline/gradient.json',*(gpu/'evaluations').glob('*/gradient.json')]]
    max_adjoint=max(s['actual_relative_residual'] for g in gradients for s in g['linear'].values())
    max_sample=max(g['saved_sample_max_error_T'] for g in gradients)
    assert max_adjoint<1e-9 and max_sample<1e-12
    data=dict(report_complete=True,full_two_method_comparison_complete=False,CPU_stopped_by_user=True,
        GPU=dict(completed=True,iterations=gpu_n,gradient_calls=sum(p['gradient_evaluations'] for p in phases),
                 optimization_seconds=gpu_s,seconds_per_iteration=gpu_s/gpu_n,selected=full['selected']),
        CPU=dict(completed=False,iterations=cpu_n,completed_gradient_calls=rows[-1]['gradient_evaluations'],
                 elapsed_to_stop_seconds=cpu_s,completed_iteration_boundary_seconds=completed_s,
                 seconds_per_iteration=cpu_s/cpu_n,best_so_far=cpu_best,stop=stopped),
        projection=dict(assumption='Linear scaling of elapsed time with SLSQP major iteration count; not a completed CPU benchmark',
                        CPU_seconds_for_GPU_iteration_count=projected,speedup=projected/gpu_s,
                        time_reduction_percent=(1-gpu_s/projected)*100,
                        completed_iteration_boundary_CPU_projection_seconds=completed_projected,
                        completed_iteration_boundary_speedup=completed_projected/gpu_s),
        measured_common_quality_targets=targets,curves=curves,audits=audits,
        initial_mesh_SHA256=mesh_hashes[0],GPU_max_adjoint_true_residual=max_adjoint,GPU_max_sample_error_T=max_sample,
        limitations=['CPU stopped during the next gradient batch; unfinished fields are excluded from numerical results.',
                    'All completed baseline/candidate fields passed nonlinear tolerance, but final cold/p5/outer checks were not run.',
                    'SLSQP iteration costs vary and include rejected geometry proposals; linear extrapolation is not a forecast with a confidence interval.',
                    'Measured common targets use best feasible p4 objective and UTC log boundaries, aligned to host timing.',
                    'Comparison combines GPU CG/BDDC application, finite differences replaced by two adjoints, and checkpoint output differences.',
                    'CPU used 2 workers x 8 threads; GPU used 1 worker x 8 CPU threads + RTX 5090; both BLAS1, nice0.'])
    output=gpu/'output';output.mkdir(exist_ok=True)
    manage.write(output/'partial_optimization_comparison.json',data)
    lines=['最適化高速化の途中実測・反復数換算（CPUはユーザー依頼で停止）','',
        f'CPU: SLSQP {cpu_n}反復、停止まで {cpu_s/60:.3f}分、1反復あたり {cpu_s/cpu_n/60:.3f}分。',
        f'GPU+2随伴: SLSQP {gpu_n}反復で完走、{gpu_s/60:.3f}分、1反復あたり {gpu_s/gpu_n/60:.3f}分。',
        f'単純換算: CPU {projected/60:.3f}分（{projected/3600:.3f}時間）/ GPU {gpu_s/60:.3f}分 = {projected/gpu_s:.3f}倍。',
        f'推定時間短縮率: {(1-gpu_s/projected)*100:.2f}%。',
        f'停止までには次の勾配計算の途中時間を含む。完了した第{cpu_n}反復の境界で切るとCPU {completed_s/60:.3f}分、換算倍率 {completed_projected/gpu_s:.3f}倍。','',
        '同じ改善目標までの実測（p4の最良可行目的J。秒単位程度の境界誤差）:']
    for r in targets:
        if 'measured_time_to_target_speedup' in r:
            lines.append(f"  J <= 初期の{100*r['initial_J_fraction']:.0f}% (RMS <= {r['target_RMS_ppm']:.1f}ppm): CPU {r['cpu_fd_seconds']/60:.3f}分、GPU {r['gpu_adjoint_seconds']/60:.3f}分、{r['measured_time_to_target_speedup']:.3f}倍。")
        else:lines.append(f"  J <= 初期の{100*r['initial_J_fraction']:.0f}%: CPU未到達。倍率は算出しない。")
    lines += ['',f"停止時CPU最良RMS={cpu_best['weighted_RMS_ppm']:.3f}ppm、GPU最終RMS={full['selected']['weighted_RMS_ppm']:.3f}ppm。",
        '約14倍という値は反復数による推定であり、同品質の完走比較ではない。',
        '14反復には元のSLSQPの幾何棄却callbackも含む。同じ定義でGPUの30反復と比較する。',
        'CPUの重い非線形求解の多い区間を含み、反復単価は一定ではない。将来のCPU総時間は未測定。',
        '最終のcold/p5/外境界拡大検証は未実施。CPU未収束の中断2候補は結果として採用しない。',
        f"初期メッシュSHA256一致、reference全{audits['cpu_fd']['reference_files_unchanged']}ファイル一致、実行中ソルバーソース変更なし。",
        'GPU CG/BDDC適用 + 2随伴 + checkpoint保存方針の違いを含む実装全体の比較。',
        'CPU: 2 workers x 8 NGSolve threads。GPU: 1 worker x 8 CPU threads + RTX5090。BLAS1、nice0。',
        '再生成: tools/report_partial_optimization.py --gpu-run '+args.gpu_run+' --cpu-run '+args.cpu_run]
    (output/'PARTIAL_OPTIMIZATION_COMPARISON.txt').write_text('\n'.join(lines)+'\n',encoding='utf8')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(9,5),layout='constrained')
    for label,title,color in [('cpu_fd','CPU + finite differences (stopped)','#4477aa'),('gpu_adjoint','RTX 5090 + two adjoints (completed)','#cc6677')]:
        points=curves[label]
        ax.step([p['seconds']/60 for p in points],[p['RMS_ppm'] for p in points],where='post',label=title,color=color)
        ax.scatter([points[-1]['seconds']/60],[points[-1]['RMS_ppm']],color=color,s=30)
    ax.set(yscale='log',xlabel='Measured wall time [min]',ylabel='Best feasible objective RMS [ppm]',
           title='Measured progress: GPU completed; CPU stopped by request')
    ax.grid(True,which='both',alpha=.25);ax.legend()
    fig.savefig(output/'partial_optimization_progress.png',dpi=170);plt.close(fig)
    print('\n'.join(lines[:16]))


if __name__=='__main__':main()
