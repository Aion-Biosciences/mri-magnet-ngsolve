"""Compare two completed GPU/adjoint optimizations using Windows timestamps.

This tool only reads evidence and writes reports. It never solves a PDE,
starts an optimizer, changes reference files, or extrapolates a CPU run.
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path

import manage


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for part in iter(lambda:stream.read(1024*1024),b''):
            h.update(part)
    return h.hexdigest()


def utc(ns):
    return dt.datetime.fromtimestamp(ns/1e9,dt.timezone.utc).isoformat()


def utc_ns(value):
    return round(dt.datetime.fromisoformat(value.replace('Z','+00:00')).timestamp()*1e9)


def old_clock(run):
    path=run/'validation/host_clock.json';data=read(path)
    # The outer complete flag includes a CPU run that was stopped by request.
    # Only the completed GPU method's authoritative host interval is used here.
    host=data['methods']['gpu_adjoint']
    seconds=float(host['optimization_seconds']);baseline=float(host['baseline_seconds'])
    start,end=utc_ns(host['start_utc']),utc_ns(host['finish_utc'])
    assert seconds>baseline>0 and abs(seconds-((end-start)*1e-9+baseline))<1e-4
    return dict(kind='old_gpu_host_record',optimization_seconds=seconds,baseline_seconds=baseline,
        optimization_start_ns=start,optimization_end_ns=end,optimization_start_utc=host['start_utc'],
        optimization_end_utc=host['finish_utc'],source=str(path),source_SHA256=sha(path),
        definition='Recorded baseline interval plus optimizer interval; preflight gap excluded',
        milestone_definition='baseline_seconds + (candidate fit_result NTFS time - optimizer start); baseline point at recorded baseline_seconds')


def new_clock(run,full):
    assert not full.get('baseline_reused_for_preflight',False), 'New run must include a fresh uninterrupted baseline'
    status_path=run/'benchmark_status.json';status=read(status_path)
    assert status['stage']=='complete','A heartbeat or incomplete optimization is not a completion boundary'
    start_path=run/'baseline/request.json';start=start_path.stat().st_mtime_ns
    end=status_path.stat().st_mtime_ns
    baseline_end=(run/'baseline/fit_result.json').stat().st_mtime_ns
    assert start<baseline_end<end
    return dict(kind='new_continuous_host_interval',optimization_seconds=(end-start)*1e-9,
        baseline_seconds=(baseline_end-start)*1e-9,optimization_start_ns=start,optimization_end_ns=end,
        optimization_start_utc=utc(start),optimization_end_utc=utc(end),
        start_source=str(start_path),end_source=str(status_path),end_source_SHA256=sha(status_path),
        definition='Windows NTFS baseline/request.json to benchmark_status.json with stage=complete',
        milestone_definition='fit_result NTFS time - baseline/request NTFS time',
        completion_status=status)


def feasible(fit):
    floor=fit.get('mean_floor_T',.028)*1000
    return (fit['mean_mT']>=floor-1e-9 and fit['minimum_gap_mm']>=.5-1e-8 and
            fit['geometry_guard']['outer_remaining_thickness_mm']>=3.-1e-8)


def constraint_summary(fit):
    floor=fit.get('mean_floor_T',.028)*1000
    thickness=fit['geometry_guard']['outer_remaining_thickness_mm']
    return dict(feasible=feasible(fit),mean_mT=fit['mean_mT'],mean_floor_mT=floor,
        mean_margin_mT=fit['mean_mT']-floor,minimum_gap_mm=fit['minimum_gap_mm'],minimum_required_gap_mm=.5,
        gap_margin_mm=fit['minimum_gap_mm']-.5,remaining_yoke_mm=thickness,minimum_required_yoke_mm=3.,
        yoke_margin_mm=thickness-3.,
        tolerance_note='Same mean (1e-9 mT) and gap (1e-8 mm) numerical slack as Search.feasible; 1e-8 mm geometric comparison slack for recorded yoke thickness')


def progress_curve(run,full,clock,fit_paths):
    rows=[];total=clock['optimization_seconds']
    for path in fit_paths:
        fit=read(path)
        if not feasible(fit):
            continue
        stamp=path.stat().st_mtime_ns
        if path.parent==run/'baseline':
            seconds=clock['baseline_seconds']
        elif clock['kind']=='old_gpu_host_record':
            seconds=clock['baseline_seconds']+(stamp-clock['optimization_start_ns'])*1e-9
        else:
            seconds=(stamp-clock['optimization_start_ns'])*1e-9
        assert 0<=seconds<=total+1e-5,(path,seconds,total)
        rows.append(dict(seconds=seconds,J=fit['J'],RMS_ppm=fit['weighted_RMS_ppm'],
                         fit_result=path.relative_to(run).as_posix(),fit_result_mtime_ns=stamp))
    rows.sort(key=lambda row:(row['seconds'],row['fit_result']))
    assert rows and rows[0]['fit_result']=='baseline/fit_result.json'
    points=[];best=float('inf')
    for row in rows:
        if row['J']<best*(1-1e-12):
            points.append(row);best=row['J']
    selected=full['selected']
    assert feasible(selected)
    assert abs(selected['J']-best)<=max(1e-14,abs(best)*1e-9),(selected['J'],best)
    points.append(dict(seconds=total,J=selected['J'],RMS_ppm=selected['weighted_RMS_ppm'],
                       fit_result='end_to_end.json:selected',completion_boundary=True))
    return points


def audit(run,verify_files):
    report=dict(reference_current_hashes_verified=False,code_current_hashes_verified=False)
    ref_path=run/'validation/reference_before.json'
    if ref_path.exists():
        source=read(ref_path)
        before={r['path']:r['sha256']for r in source}if isinstance(source,list)else source
        report['recorded_reference_files']=len(before)
        if verify_files:
            changed=[p for p,s in before.items()if sha(manage.ROOT/p)!=s]
            assert not changed,changed
            report.update(reference_current_hashes_verified=True,reference_files_unchanged=len(before))
    code_path=run/'validation/code_manifest.json'
    if code_path.exists():
        source=read(code_path);before=source.get('files',source)
        report['recorded_code_files']=len(before)
        if verify_files:
            changed=[p for p,s in before.items()if sha(run/p)!=s]
            assert not changed,changed
            report.update(code_current_hashes_verified=True,code_files_unchanged=len(before))
    return report


def summarize(run,which,verify_files):
    full=read(run/'end_to_end.json')
    assert full['complete'] and full['method']=='gpu-adjoint'
    assert not full.get('preflight_only',False)
    clock=old_clock(run)if which=='old'else new_clock(run,full)
    phases=[read(run/p)for p in full['phase_results']]
    fit_paths=[run/'baseline/fit_result.json',*sorted((run/'evaluations').glob('*/fit_result.json'))]
    fits=[read(p)for p in fit_paths]
    assert all(math.isfinite(f['nonlinear_residual'])and f['nonlinear_residual']<1e-12 for f in fits)
    assert all(math.isfinite(f['J'])and f['J']>=0 for f in fits)
    gradients_paths=[p for p in [run/'baseline/gradient.json',*sorted((run/'evaluations').glob('*/gradient.json'))]if p.exists()]
    gradients=[read(p)for p in gradients_paths]
    assert gradients and all(g['complete']for g in gradients)
    linear=[s for g in gradients for s in g['linear'].values()]
    assert all(s['actual_relative_residual']<1e-9 for s in linear)
    assert all(g['saved_sample_max_error_T']<1e-12 for g in gradients)
    settings_path=run/'benchmark_settings.json'
    settings=read(settings_path)if settings_path.exists()else {}
    spec=read(run/'config/experiment.json')
    field_backend=settings.get('setup_backend',spec.get('setup_backend','stock'))
    adjoint_backend=settings.get('adjoint_setup_backend',spec.get('adjoint_setup_backend',field_backend))
    assert spec.get('setup_backend',field_backend)==field_backend
    assert spec.get('adjoint_setup_backend',adjoint_backend)==adjoint_backend
    field_results=[read(p.parent/'results/field/result.json')for p in fit_paths]
    actual_field={r.get('setup',{}).get('backend','stock')for r in field_results}
    actual_adjoint={r.get('setup',{}).get('backend','stock')for r in gradients}
    assert actual_field=={field_backend},(field_backend,actual_field)
    assert actual_adjoint=={adjoint_backend},(adjoint_backend,actual_adjoint)
    for rows,backend in ((field_results,field_backend),(gradients,adjoint_backend)):
        if backend in ('cudss','gpu-assembly'):
            for row in rows:
                coarse=row['setup']['gpu_coarse']
                assert coarse['device_apply_calls']>0 and coarse['host_apply_calls']==0
                assert coarse['precision']=='float64' and not coarse['hybrid_execute']
    selected=full['selected'];constraints=constraint_summary(selected)
    assert constraints['feasible']
    counts=dict(FEM_fields_including_baseline=len(fits),candidate_FEM_fields=len(fits)-1,
        Newton_updates=sum(f['Newton_updates']for f in fits),field_CG_iterations=sum(f['CG_iterations']for f in fits),
        BDDC_refreshes=sum(f.get('BDDC_refreshes',0)for f in fits),
        SLSQP_major_iterations=sum(p['iterations']for p in phases),
        gradient_calls=sum(p['gradient_evaluations']for p in phases),
        saved_unique_gradient_states=len(gradients),saved_adjoint_rhs_solves=len(linear),
        saved_adjoint_CG_iterations=sum(s['iterations']for s in linear),
        count_note='Field/gradient files count unique stored states. Optimizer gradient calls may reuse a saved gradient, especially across the continuation boundary. SLSQP callbacks include rejected geometry iterates using the original definition.')
    result=dict(run=run.name,execution_complete=bool(full['complete']),
        optimizer_success=full['termination'].get('optimizer_success'),
        all_fields_converged=True,
        completion_semantics='Execution completion, the SLSQP success flag, and FEM convergence are distinct. FEM convergence here means all stored fields passed the original nonlinear residual tolerance.',
        optimization_wall_seconds=clock['optimization_seconds'],host_clock=clock,
        setup_policy=dict(field=field_backend,adjoint=adjoint_backend,
            actual_field_backends=sorted(actual_field),actual_adjoint_backends=sorted(actual_adjoint),
            evidence_note='Resolved benchmark_settings/config selections verified against every stored field result and gradient. Missing historical setup keys mean stock.'),
        counts=counts,final=dict(J=selected['J'],weighted_RMS_ppm=selected['weighted_RMS_ppm'],
              mean_mT=selected['mean_mT'],angles10_rad=selected['angles10_rad'],accuracy=selected['accuracy'],
              nonlinear_residual=selected['nonlinear_residual'],constraints=constraints),
        termination=full['termination'],initial=fits[0],
        numerical_checks=dict(all_stored_fields_converged=True,max_nonlinear_residual=max(f['nonlinear_residual']for f in fits),
            max_adjoint_true_residual=max(s['actual_relative_residual']for s in linear),
            max_saved_ROI_sample_error_T=max(g['saved_sample_max_error_T']for g in gradients)),
        settings=settings,
        integrity=audit(run,verify_files),curve=progress_curve(run,full,clock,fit_paths),
        completion_file_SHA256=sha(run/'end_to_end.json'),
        stored_field_evidence=[dict(path=p.relative_to(run).as_posix(),SHA256=sha(p),mtime_ns=p.stat().st_mtime_ns)for p in fit_paths])
    return result


def endpoint_evidence(run,path):
    if path is None:
        status_path=run/'validation/endpoint_status.json'
        if status_path.exists():
            status=read(status_path)
            if status.get('result_path'):
                path=run/status['result_path']
        if path is None:
            path=run/'independent_checks/results.json'
        if not path.exists():return None
    payload=read(path)
    result=dict(source=str(path),source_SHA256=sha(path),results=payload,
                included_in_optimization_time=False,host_wall_seconds=None)
    # Explicit recorded host durations may be carried by a separate validator.
    for key in ('host_wall_seconds','host_wall_s','host_seconds','validation_wall_seconds'):
        if key in payload:
            value=float(payload[key]);assert math.isfinite(value)and value>=0
            result['host_wall_seconds']=value;result['host_duration_field']=key;break
    if result['host_wall_seconds'] is None and 'host_begin_ns'in payload and 'host_end_ns'in payload:
        duration=(int(payload['host_end_ns'])-int(payload['host_begin_ns']))*1e-9
        assert duration>=0;result['host_wall_seconds']=duration
    begin=path.parent/'validation.begin';end=path.parent/'validation.end'
    if begin.exists() and end.exists():
        t0,t1=begin.stat().st_mtime_ns,end.stat().st_mtime_ns
        assert t1>t0
        result.update(host_wall_seconds=(t1-t0)*1e-9,host_begin_ns=t0,host_end_ns=t1,
                      host_time_source='Adjacent validation.begin/end Windows NTFS timestamps')
    result['time_note']='Independent endpoint validation is reported separately; never added to the measured optimization speedup.'
    return result


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--new-run',required=True)
    ap.add_argument('--old-run',default='opt_e2e_gpu_v2_20261029T1900Z')
    ap.add_argument('--endpoint-results',type=Path)
    ap.add_argument('--require-endpoint',action='store_true')
    ap.add_argument('--verify-files',action='store_true')
    ap.add_argument('--no-plots',action='store_true')
    args=ap.parse_args()
    assert os.name=='nt','Run using Windows Python so NTFS timestamps come from the host'
    newer=manage.checked_run(args.new_run);older=manage.checked_run(args.old_run)
    assert newer!=older
    old=summarize(older,'old',args.verify_files);new=summarize(newer,'new',args.verify_files)
    agreement={key:abs(old['initial'][key]-new['initial'][key])for key in ('J','mean_mT','weighted_RMS_ppm')}
    assert agreement['J']<1e-12 and agreement['mean_mT']<1e-8
    assert old['initial']['DOF']==new['initial']['DOF']
    assert old['initial']['accuracy']==new['initial']['accuracy']
    assert max(abs(a-b)for a,b in zip(old['initial']['angles10_rad'],new['initial']['angles10_rad']))<1e-12
    hashes={key:sha(run/'baseline/results/field/mesh.vol')for key,run in [('old',older),('new',newer)]}
    assert len(set(hashes.values()))==1,'Initial meshes are not identical'
    specs={key:read(run/'config/experiment.json')for key,run in [('old',older),('new',newer)]}
    physical_keys=('mean_floor_T','slope_weight','ROI_center_z_mm','depth_mm','order','scale','extent',
                   'worker_threads','maximum_concurrent_workers','BLAS_threads','practical_stagnation','angle_scale_rad')
    for key in physical_keys:assert specs['old'][key]==specs['new'][key],key
    ratios=dict(measured_optimization_speedup=old['optimization_wall_seconds']/new['optimization_wall_seconds'],
        measured_time_reduction_percent=100*(1-new['optimization_wall_seconds']/old['optimization_wall_seconds']),
        new_over_old_final_J=new['final']['J']/old['final']['J'],
        new_over_old_final_RMS=new['final']['weighted_RMS_ppm']/old['final']['weighted_RMS_ppm'])
    targets=[]
    for fraction in (.1,.05):
        target=old['initial']['J']*fraction
        row=dict(initial_J_fraction=fraction,target_J=target,target_RMS_ppm=math.sqrt(target)*1e6)
        for key,data in [('old',old),('new',new)]:
            row[key+'_seconds']=next((p['seconds']for p in data['curve']if p['J']<=target),None)
        row['measured_speedup']=row['old_seconds']/row['new_seconds']if row['old_seconds']is not None and row['new_seconds']is not None else None
        targets.append(row)
    endpoint=endpoint_evidence(newer,args.endpoint_results)
    if args.require_endpoint:
        assert endpoint and endpoint['results'].get('complete') and endpoint['results'].get('accepted'), 'Independent endpoint validation has not passed'
    report=dict(complete=True,report_complete=True,
        both_executions_complete=old['execution_complete'] and new['execution_complete'],
        both_optimizers_reported_success=old['optimizer_success'] is True and new['optimizer_success'] is True,
        all_stored_fields_converged=old['all_fields_converged'] and new['all_fields_converged'],
        generated_utc=manage.now(),comparison='Two completed GPU + two-RHS adjoint optimization executions; no CPU extrapolation',
        old=old,new=new,ratios=ratios,time_to_common_objective=targets,
        initial_agreement=agreement,initial_mesh_SHA256=hashes,common_specifications={k:specs['old'][k]for k in physical_keys},
        independent_endpoint_validation=endpoint,
        limitations=[
            'Execution completion means the workflow reached its terminal stage. optimizer_success is the separate SLSQP success flag; all_fields_converged refers only to the FEM nonlinear residual checks. These flags do not certify a global optimum or strict KKT conditions.',
            'The old authoritative host time sums baseline/preflight and optimizer intervals; the new run uses one continuous baseline/request-to-complete interval. Small handoff/boundary costs therefore differ.',
            'Both complete the original stopping policy, but numerical roundoff can change the SLSQP path and final local objective. Compare final quality and common objective targets as well as total wall time.',
            'Time-to-target uses only the first completed feasible saved fit_result whose objective reaches the target, measured by Windows file timestamps. No interpolation and no guest-clock progress logs.',
            'Field/gradient counts are unique stored states; optimizer gradient-call counts can include cached reuse.',
            'Independent p5/cold/outer checks, if supplied, are outside optimization time. A missing check is not a passed check.',
            'No CPU finite-difference elapsed-time projection is used, multiplied into this speedup, or presented as a completed CPU measurement.',
            'The optimization is local; no global-optimum or strict-KKT certification is implied.',
        ])
    output=newer/'output';output.mkdir(exist_ok=True)
    manage.write(output/'single_setup_optimization_comparison.json',report)
    write_text(report,output)
    if not args.no_plots:plot(report,output)
    print(json.dumps(dict(complete=True,**ratios,report=str(output/'SINGLE_SETUP_OPTIMIZATION_RESULTS.txt')),ensure_ascii=False))


def write_text(report,output):
    old,new=report['old'],report['new'];ratio=report['ratios']
    lines=['準備処理高速化後の最適化全体：元の終了条件まで実行したGPU方式同士の実測比較','',
        f"旧run: {old['run']}",f"新run: {new['run']}",
        f"旧方式の準備実装: 順解析={old['setup_policy']['field']}、随伴={old['setup_policy']['adjoint']}。",
        f"新方式の準備実装: 順解析={new['setup_policy']['field']}、随伴={new['setup_policy']['adjoint']}（全保存結果の実装メタデータとも一致）。",
        '元の初期設計・目的関数・物理制約・メッシュ条件・Newton/CG精度を保持したGPU＋2随伴法。',
        '速度比はWindowsホストの実時間。CPU有限差分の途中結果による推定は使用していない。','',
        '方式      完走時間[min]  SLSQP反復  FEM場数  Newton更新  勾配呼出  保存勾配数  最終RMS[ppm]  平均[mT]']
    for title,row in [('旧方式',old),('新方式',new)]:
        c=row['counts'];f=row['final']
        lines.append(f"{title:5s} {row['optimization_wall_seconds']/60:12.3f} {c['SLSQP_major_iterations']:10d} {c['FEM_fields_including_baseline']:8d} {c['Newton_updates']:11d} {c['gradient_calls']:9d} {c['saved_unique_gradient_states']:11d} {f['weighted_RMS_ppm']:14.3f} {f['mean_mT']:11.6f}")
        lines.append(f"  実行完了={row['execution_complete']}、SLSQP成功={row['optimizer_success']}、全保存FEM場収束={row['all_fields_converged']}。")
        lines.append('  終了理由: '+row['termination']['reason'])
    lines+=['',f"元の終了条件までの実測時間比: {ratio['measured_optimization_speedup']:.3f}倍、時間短縮率 {ratio['measured_time_reduction_percent']:.2f}%。",
        f"終了時の目的Jの新/旧比: {ratio['new_over_old_final_J']:.6f}。",'',
        '同じ目的値までの実測（保存した可行fit_resultのWindows更新時刻）:']
    for row in report['time_to_common_objective']:
        times=[]
        for key,title in [('old','旧'),('new','新')]:
            value=row[key+'_seconds'];times.append(title+' '+(f'{value/60:.3f}分'if value is not None else'未到達'))
        speed=row['measured_speedup']
        lines.append(f"  J <= 初期の{row['initial_J_fraction']*100:.0f}% (RMS <= {row['target_RMS_ppm']:.1f}ppm): "+'、'.join(times)+(f"、{speed:.3f}倍。"if speed is not None else'。倍率は算出しない。'))
    lines+=['','最終の物理制約と収束:']
    for title,row in [('旧',old),('新',new)]:
        c=row['final']['constraints'];n=row['numerical_checks']
        lines.append(f"  {title}: 平均={c['mean_mT']:.6f} mT (下限{c['mean_floor_mT']:.1f})、gap={c['minimum_gap_mm']:.9f} mm (下限0.5)、ヨーク残厚={c['remaining_yoke_mm']:.9f} mm (下限3.0)、可行={c['feasible']}。")
        lines.append(f"  {title}: 全保存場の最大非線形残差={n['max_nonlinear_residual']:.3e}、随伴真の残差最大={n['max_adjoint_true_residual']:.3e}、ROI再読込成分差最大={n['max_saved_ROI_sample_error_T']:.3e} T。")
    lines+=['','計時範囲と比較の限界:',
        '  旧方式は記録済みの初期場区間＋最適化区間、新方式はbaseline/requestからcompleteまでの連続区間。境界・引き継ぎの小さな差を含む。',
        '  候補の再メッシュ、cold求解、線探索、随伴、制約、保存、worker起動を含む。独立最終検証は含まない。',
        '  FEM場数は初期場を含む保存済みの一意な場。勾配呼出数には保存勾配の再利用があるため、保存勾配数とは一致しない場合がある。',
        '  実行完了、SLSQPの成功判定、FEM場の収束は別の判定。実行完了だけから最適化の収束成功を推定しない。',
        '  最適化の経路・終了品質が異なる場合、完走時間比だけを同品質への加速率とは解釈しない。共通目標の時間も参照する。',
        '  初期メッシュSHA256と物理・精度・実行資源の設定は一致。大域最適・厳密KKTは認証していない。']
    endpoint=report['independent_endpoint_validation']
    if endpoint:
        payload=endpoint['results']
        lines+=['','独立最終検証（上の最適化速度比とは別枠）:', '  結果ファイル: '+endpoint['source'],
                f"  complete={payload.get('complete','未記録')}, accepted={payload.get('accepted','未記録')}。"]
        for case,row in payload.get('checks',{}).items():
            if isinstance(row,dict) and all(k in row for k in ('weighted_RMS_ppm','mean_mT','nonlinear_residual')):
                lines.append(f"  {case}: RMS={row['weighted_RMS_ppm']:.3f}ppm、平均={row['mean_mT']:.6f}mT、残差={row['nonlinear_residual']:.3e}。")
        if endpoint['host_wall_seconds']is not None:lines.append(f"  検証実時間: {endpoint['host_wall_seconds']/60:.3f}分。")
        else:lines.append('  検証のホスト時間は未提供。内部時計値からは推定しない。')
    else:lines+=['','独立最終検証: 結果ファイル未提供。未実施の検証を合格扱いしない。']
    lines+=['','詳細: single_setup_optimization_comparison.json']
    (output/'SINGLE_SETUP_OPTIMIZATION_RESULTS.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')


def plot(report,output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,2,figsize=(12,5.4),layout='constrained',gridspec_kw={'width_ratios':[.7,1.3]})
    colors=('#4477aa','#228833')
    labels=tuple(f"{title}\nfield={report[key]['setup_policy']['field']}, adjoint={report[key]['setup_policy']['adjoint']}"
                 for key,title in (('old','Previous GPU + adjoint'),('new','Accelerated GPU + adjoint')))
    for key,label,color in zip(('old','new'),labels,colors):
        row=report[key];minutes=row['optimization_wall_seconds']/60
        axes[0].bar(label,minutes,color=color);axes[0].text(label,minutes,f'{minutes:.2f} min',ha='center',va='bottom')
        points=row['curve'];axes[1].step([p['seconds']/60 for p in points],[p['RMS_ppm']for p in points],where='post',label=label,color=color)
        axes[1].scatter(points[-1]['seconds']/60,points[-1]['RMS_ppm'],color=color,s=28)
    axes[0].set(ylabel='Windows host time [min]',title='Completed optimization wall time')
    axes[0].tick_params(axis='x',labelsize=8);axes[0].grid(axis='y',alpha=.2)
    axes[1].set(yscale='log',xlabel='Windows host optimization time [min]',ylabel='Best feasible objective RMS [ppm]',title='Measured progress at completed field outputs')
    axes[1].grid(True,which='both',alpha=.2);axes[1].legend(fontsize=8)
    fig.suptitle('D05: completed GPU/adjoint runs, identical initial design and stopping policy',fontsize=12)
    fig.savefig(output/'single_setup_optimization_comparison.png',dpi=170);plt.close(fig)


if __name__=='__main__':
    main()
