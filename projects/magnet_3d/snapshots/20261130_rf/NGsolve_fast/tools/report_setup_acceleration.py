"""Report completed setup-acceleration benchmarks, using host time exclusively.

Reads numerical evidence and host phase boundaries. Never starts a solver,
installs software, or alters reference/ or measurement files.
"""
import argparse
import hashlib
import json
import math
import re
import statistics as stats
from pathlib import Path

import manage

CASES = ('initial', 'difficult', 'final')
BACKENDS = ('stock', 'cached', 'cudss', 'gpu-assembly')
MODES = ('tangent', 'cold', 'adjoint')
CASE_LABELS = {'initial':'初期設計', 'difficult':'重い途中設計', 'final':'最終設計'}
MODE_LABELS = {'tangent':'4回の接線・BDDC準備（検証時間を除外）',
               'cold':'cold非線形求解', 'adjoint':'2右辺の随伴・形状勾配'}
TOTAL_NAMES = {'tangent':'tangent_sequence_including_validation',
               'cold':'cold_solve_total', 'adjoint':'adjoint_total'}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def distribution(values):
    values = list(values)
    if not values:
        return None
    assert all(math.isfinite(v) and v >= 0 for v in values)
    return dict(n=len(values), samples=values, mean=stats.mean(values),
                median=stats.median(values), minimum=min(values), maximum=max(values))


def union_ns(intervals):
    """Duration of a union, so nested validation intervals cannot double count."""
    total = 0
    end = None
    for left, right in sorted(intervals):
        assert right > left
        if end is None or left > end:
            total += right-left
        elif right > end:
            total += right-end
        end = max(end if end is not None else right, right)
    return total


def phase_rows(label, records):
    prefix = label+'/timing/'
    rows = []
    for key, data in records.items():
        if not key.startswith(prefix):
            continue
        suffix = key[len(prefix):]
        match = re.fullmatch(r'(\d+)_(.+)', suffix)
        if not match:
            continue
        begin, end = int(data['begin_ns']), int(data['end_ns'])
        seconds = (end-begin)*1e-9
        assert end > begin and abs(seconds-float(data['seconds'])) < 1e-7, key
        rows.append(dict(name=match[2], index=int(match[1]), key=key,
                         begin_ns=begin, end_ns=end, seconds=seconds))
    return sorted(rows, key=lambda r:r['index'])


def validate_numeric(data):
    mode = data['mode']
    result = dict(passed=True)
    assert data['complete'] and data['BLAS_threads'] == 1
    if mode == 'tangent':
        assert len(data['rows']) == 4
        assert [r['field_scale'] for r in data['rows']] == [0., .7, 1., 1.]
        maxima = {}
        for kind in ('device_errors', 'errors_vs_stock'):
            for operator, limit in (('matrix',1e-12), ('preconditioner',1e-10)):
                values = [r[kind][operator] for r in data['rows'] if operator in r[kind]]
                if data['setup_backend'] != 'stock' or kind == 'device_errors':
                    assert len(values) == 4, (kind, operator)
                assert all(math.isfinite(v) and v < limit for v in values)
                maxima[kind+'_'+operator] = max(values) if values else None
        result.update(maximum_relative_errors=maxima)
    elif mode == 'cold':
        field = data['result']
        assert field['complete'] and field['nonlinear_relative_residual'] < 1e-12
        linear = [r['linear'] for r in field['history']]
        for row in linear:
            assert row['actual_relative_residual'] <= max(1e-8,10*row['tolerance'])
        comp = data.get('comparison', {})
        if data['order'] == 4:
            assert comp['potential_relative_error'] < 1e-9
            assert comp['ROI_component_max_error_T'] < 1e-10
        result.update(nonlinear_relative_residual=field['nonlinear_relative_residual'],
                      CG_iterations=field['CG_iterations'], Newton_updates=field['Newton_updates'],
                      maximum_linear_relative_residual=max((r['actual_relative_residual'] for r in linear),default=0.),
                      comparison=comp, metrics=field['metrics'])
    elif mode == 'adjoint':
        adjoint = data['result']
        assert adjoint['complete'] and adjoint['base_nonlinear_residual'] < 1e-12
        linear = adjoint['linear']
        entries = list(linear.values()) if isinstance(linear,dict) else linear
        assert len(entries) == 2
        assert all(r['actual_relative_residual'] < 1e-9 for r in entries)
        comp = data.get('gradient_relative_errors', {})
        if data['setup_backend'] != 'stock':
            assert comp, 'Missing paired adjoint gradient comparison'
        assert all(math.isfinite(v) and v < 1e-8 for v in comp.values())
        result.update(base_nonlinear_residual=adjoint['base_nonlinear_residual'],
                      CG_iterations=sum(r['iterations'] for r in entries),
                      maximum_linear_relative_residual=max(r['actual_relative_residual'] for r in entries),
                      gradient_relative_errors=comp)
    return result


def summarize(path, run, host):
    data = read(path)
    label = path.parent.relative_to(run/'results').as_posix()
    rows = phase_rows(label, host['records'])
    groups = {}
    for row in rows:
        groups.setdefault(row['name'], []).append(row)
    totals = groups.get(TOTAL_NAMES[data['mode']], [])
    if len(totals) != 1:
        raise ValueError(f'{label}: expected one complete host total; refresh collect_acceleration_host_times.py')
    total = totals[0]
    validations = groups.get('validation_actions', []) if data['mode']=='tangent' else []
    assert all(total['begin_ns'] <= r['begin_ns'] < r['end_ns'] <= total['end_ns'] for r in validations)
    if data['mode'] == 'tangent':
        assert len(validations) == 4
    excluded = union_ns((r['begin_ns'],r['end_ns']) for r in validations)*1e-9
    numeric = validate_numeric(data)
    # Optional success records are also read; a finished boundary alone does not
    # establish numerical completion.
    phase_file = path.parent/'timing/phases.json'
    if phase_file.exists():
        assert all(r['success'] for r in read(phase_file)), label
    assembly = [r['seconds'] for r in groups.get('tangent_and_bddc', [])]
    transfer = [r['seconds'] for r in groups.get('device_update', [])]
    setup = data.get('setup', data.get('result', {}).get('setup', {}))
    result = dict(label=label,mode=data['mode'],case=data['case'],setup_backend=data['setup_backend'],
        linear_backend=data['linear_backend'],threads=data['threads'],order=data['order'],DOF=data['DOF'],
        total_host_seconds=total['seconds']-excluded,
        enclosing_total_host_seconds=total['seconds'],excluded_validation_host_seconds=excluded,
        host_begin_ns=total['begin_ns'],host_end_ns=total['end_ns'],
        host_phase_distributions={name:distribution(r['seconds'] for r in values) for name,values in groups.items()},
        assembly_first_host_seconds=assembly[0] if assembly else None,
        assembly_subsequent_host_seconds=distribution(assembly[1:]),
        device_update_first_host_seconds=transfer[0] if transfer else None,
        device_update_subsequent_host_seconds=distribution(transfer[1:]),
        numerical_validation=numeric,setup_info=setup,source_SHA256=data['source_SHA256'],
        driver_sha256=data.get('driver_sha256'),benchmark_file=str(path.relative_to(run)),
        benchmark_SHA256=hashlib.sha256(path.read_bytes()).hexdigest(),scope=data.get('scope'),
        phase_rows=rows)
    assert result['total_host_seconds'] > 0
    if data['setup_backend'] in ('cudss','gpu-assembly'):
        coarse = setup['gpu_coarse']
        assert coarse['precision']=='float64' and coarse['device_apply_calls']>0
        assert coarse['hybrid_execute'] is False and coarse['factor_downcast'] is False
        assert coarse.get('fp64_emulation',False) is False
    return result


def source_audit(selected, run, verify_files):
    by_case = {};inputs = {}
    for row in selected:
        key = (row['case'],row['order'])
        current = row['source_SHA256']
        assert by_case.setdefault(key,current) == current, f'Source mismatch: {key}'
        for name, sha in current.items():
            assert inputs.setdefault(name,sha) == sha
    result = dict(paired_input_hashes_identical=True,input_files_recorded=len(inputs),
                  current_input_hashes_verified=False,reference_current_hashes_verified=False)
    if verify_files:
        project = run.parent.parent
        changed = [p for p,s in inputs.items() if hashlib.sha256((project/p).read_bytes()).hexdigest()!=s]
        assert not changed, changed
        result['current_input_hashes_verified'] = True
        refs = read(run/'validation/reference_before.json')
        changed = [r['path'] for r in refs if hashlib.sha256((project/r['path']).read_bytes()).hexdigest()!=r['sha256']]
        assert not changed, changed
        result.update(reference_current_hashes_verified=True,reference_files_checked=len(refs))
    audit = run/'validation/integrity.json'
    if audit.exists():result['separate_integrity_audit'] = read(audit)
    return result


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--name',default='setup_accel_20261030_v1')
    ap.add_argument('--require-full',action='store_true')
    ap.add_argument('--require-backends',default='stock,cudss,gpu-assembly')
    ap.add_argument('--require-modes',default='tangent,cold,adjoint')
    ap.add_argument('--threads',type=int,default=8)
    ap.add_argument('--order',type=int,default=4)
    ap.add_argument('--linear-backend',default='gpu',choices=('gpu','cpu'))
    ap.add_argument('--no-plots',action='store_true',help='Generate text/JSON only')
    ap.add_argument('--verify-files',action='store_true',help='Also hash current inputs and frozen reference files')
    args=ap.parse_args();run=manage.checked_run(args.name)
    required_backends=args.require_backends.split(',');required_modes=args.require_modes.split(',')
    assert set(required_backends)<=set(BACKENDS) and set(required_modes)<=set(MODES)
    host_path=run/'validation/host_times.json';host=read(host_path)
    assert 'Windows' in host.get('clock',''), 'Only Windows host clock is accepted'
    candidates={};ignored=[];failed=[]
    for path in sorted((run/'results').rglob('benchmark.json')):
        data=read(path)
        if not data.get('complete'):
            ignored.append(str(path.relative_to(run)));continue
        if data.get('mode') not in MODES or data.get('case') not in CASES:
            ignored.append(str(path.relative_to(run)));continue
        if (data['threads'],data['order'],data['linear_backend'])!=(args.threads,args.order,args.linear_backend):
            ignored.append(str(path.relative_to(run)));continue
        row=summarize(path,run,host)
        key=(row['mode'],row['case'],row['setup_backend'])
        candidates.setdefault(key,[]).append(row)
    for path in sorted((run/'results').rglob('failure.json')):
        failed.append(str(path.relative_to(run)))
    selected={};superseded=[]
    for key,rows in candidates.items():
        rows.sort(key=lambda r:(r['host_end_ns'],r['label']))
        selected[key]=rows[-1]
        superseded += [dict(label=r['label'],selected_label=rows[-1]['label'],reason='Earlier completed measurement of the same comparison cell') for r in rows[:-1]]
    missing=[dict(mode=m,case=c,backend=b) for m in required_modes for c in CASES for b in required_backends if (m,c,b) not in selected]
    if args.require_full and missing:
        raise RuntimeError('Required comparisons are incomplete: '+json.dumps(missing))
    for (mode,case,backend),row in selected.items():
        baseline=selected.get((mode,case,'stock'))
        row['speedup_vs_stock']=baseline['total_host_seconds']/row['total_host_seconds'] if baseline else None
        row['reduction_vs_stock_percent']=100*(1-row['total_host_seconds']/baseline['total_host_seconds']) if baseline else None
    paired_sums=[]
    for case in CASES:
        baseline=[selected.get((m,case,'stock')) for m in ('cold','adjoint')]
        stock_sum=sum(r['total_host_seconds'] for r in baseline) if all(baseline) else None
        for backend in BACKENDS:
            rows=[selected.get((m,case,backend)) for m in ('cold','adjoint')]
            if all(rows):
                seconds=sum(r['total_host_seconds'] for r in rows)
                paired_sums.append(dict(case=case,setup_backend=backend,cold_plus_adjoint_host_seconds=seconds,
                    speedup_vs_stock=stock_sum/seconds if stock_sum else None,
                    scope='Sum of separately measured cold field and saved-state adjoint; excludes meshing/optimizer/process startup; not total optimization time'))
    provenance=source_audit(list(selected.values()),run,args.verify_files)
    notes=[
        'All performance values and speedups use Windows NTFS timestamps. Guest timers and CUDA-event timing remain diagnostics.',
        'Tangent total includes mesh-specific setup, CUDA initialization, four assemblies, device conversion and cleanup. The four nested validation_actions intervals alone are subtracted as a union.',
        'Tangent sequence field scales are 0,0.7,1,1. Subsequent assembly means describe changing/repeated tangents, not independent identical-state repetitions.',
        'No nested phase times are added to their enclosing totals. Per-phase distributions are diagnostics, not an additive breakdown.',
        'The v1 initial stock/cached driver initialized CUDA immediately before device_update but inside tangent_sequence. Whole sequence totals are comparable; initial per-phase startup costs are not. validation/benchmark_driver_v1.py preserves that driver.',
        'Cold solve total includes preprocessing, original nonlinear residuals/line search, CG/transfers/true residual checks, ROI and saving. Independent post-solve comparisons are outside that total.',
        'Adjoint total includes two right-hand sides and original observation/shape derivatives. Meshing, optimizer logic and Python process startup are outside these fixed-input totals.',
        'Latest completed result per comparison cell is selected by host total end time; older completed labels and failed attempts remain explicitly listed.',
        'cuDSS numerical factorization/solves use native FP64 on GPU; reordering remains on CPU and is reused while the graph stays unchanged.',
    ]
    report=dict(complete=not missing,run=args.name,generated_utc=manage.now(),clock=host['clock'],
                host_times_SHA256=hashlib.sha256(host_path.read_bytes()).hexdigest(),
                selection=dict(order=args.order,threads=args.threads,linear_backend=args.linear_backend,
                               required_modes=required_modes,required_backends=required_backends),
                missing_required_comparisons=missing,measurements=list(selected.values()),
                cold_plus_adjoint=paired_sums,provenance=provenance,notes=notes,
                superseded_measurements=superseded,ignored_measurement_files=ignored,failed_attempts=failed)
    output=run/'output';output.mkdir(exist_ok=True)
    manage.write(output/'setup_acceleration_results.json',report)
    write_text(report,output)
    if not args.no_plots:plot(report,output)
    print(json.dumps(dict(complete=report['complete'],selected=len(selected),missing=len(missing),
                         report=str(output/'SETUP_ACCELERATION_RESULTS.txt')),ensure_ascii=False))


def write_text(report,output):
    lookup={(r['mode'],r['case'],r['setup_backend']):r for r in report['measurements']}
    lines=['準備処理の段階的高速化：同一入力による実測比較','',
        '全時間はWindowsホスト時計。CPU/GPUの内部タイマーを速度比には使用しない。',
        f"条件: p{report['selection']['order']} / {report['selection']['threads']} NGSolve threads / BLAS1 / CG backend={report['selection']['linear_backend']}",
        'stock=従来のCPU準備＋GPU CG、cached=構造再利用、cudss=再利用＋GPU大域数値分解、gpu-assembly=さらにGPU要素積分・組立。',
        '各区間は固定した入力の部分計測。最適化全体の速度比ではない。']
    for mode in MODES:
        lines+=['',MODE_LABELS[mode]+'（秒、括弧内はstockに対する倍率）:',
                'ケース               stock           cached           cudss       gpu-assembly']
        for case in CASES:
            cells=[]
            for backend in BACKENDS:
                row=lookup.get((mode,case,backend))
                if row is None:cells.append('未測定');continue
                speed=row['speedup_vs_stock']
                cells.append(f"{row['total_host_seconds']:.3f} ({speed:.3f}x)" if speed else f"{row['total_host_seconds']:.3f}")
            lines.append(f"{CASE_LABELS[case]:<10}"+'  '.join(f'{v:>17}'for v in cells))
    lines+=['','接線準備の初回／2回目以降（後続3回の平均、接線値は0.7/1/1倍）:']
    for row in report['measurements']:
        if row['mode']!='tangent':continue
        after=row['assembly_subsequent_host_seconds'];transfer=row['device_update_subsequent_host_seconds']
        lines.append(f"  {row['case']} / {row['setup_backend']}: 組立初回={row['assembly_first_host_seconds']:.3f}、後続平均={after['mean']:.3f}、device更新初回={row['device_update_first_host_seconds']:.3f}、後続平均={transfer['mean']:.3f}秒")
    if report['cold_plus_adjoint']:
        lines+=['','cold求解＋随伴の別実行時間の合計（メッシュ・optimizer・プロセス起動を含まない）:']
        for row in report['cold_plus_adjoint']:
            ratio=row['speedup_vs_stock']
            lines.append(f"  {row['case']} / {row['setup_backend']}: {row['cold_plus_adjoint_host_seconds']:.3f}秒"+(f"、stock比 {ratio:.3f}倍"if ratio else''))
    lines+=['','数値検証:']
    for row in report['measurements']:
        n=row['numerical_validation'];label=f"  {row['mode']} / {row['case']} / {row['setup_backend']}"
        if row['mode']=='tangent':
            errors=n['maximum_relative_errors'];values=[v for v in errors.values() if v is not None]
            lines.append(label+f": 行列/前処理作用の相対差最大={max(values):.3e}")
        elif row['mode']=='cold':
            comp=n['comparison'];lines.append(label+f": Newton={n['Newton_updates']}, CG={n['CG_iterations']}, 非線形残差={n['nonlinear_relative_residual']:.3e}, phi相対差={comp.get('potential_relative_error',float('nan')):.3e}, ROI成分最大差={comp.get('ROI_component_max_error_T',float('nan')):.3e} T")
        else:
            errors=n['gradient_relative_errors'];lines.append(label+f": CG={n['CG_iterations']}, 線形残差最大={n['maximum_linear_relative_residual']:.3e}, 勾配相対差最大="+(f'{max(errors.values()):.3e}'if errors else'基準'))
    lines+=['','保全・比較条件:',
            '  同じ設計・次数の比較は入力SHA256が一致。',
            f"  現入力を再ハッシュ済み: {report['provenance']['current_input_hashes_verified']}。reference再ハッシュ済み: {report['provenance']['reference_current_hashes_verified']}。",
            '  すべての採用測定はcomplete=true、元の精度検査に合格。',
            '', '計時と解釈の注意:',
            '  接線準備の全体時間はCUDA初期化・準備・4回の組立・転送・後処理を含み、明示した検証区間のみ差し引いた。',
            '  v1初期stock/cachedはCUDA初期化がdevice_update直前にある。全体時間には含まれるが、初回の工程別時間だけの直接比較は避ける。',
            '  入れ子の工程時間は全体へ重複加算しない。cold後の独立比較はcold計時外。',
            '  最適化全体への改善率には、再メッシュ・制約・探索制御などを含む別の実測が必要。',
            '  cuDSSの並べ替えはCPU。数値分解・求解はGPUで、同一構造内ではanalysisを再利用。']
    if report['missing_required_comparisons']:
        lines+=['','未完了の予定比較:']+['  '+str(row)for row in report['missing_required_comparisons']]
    if report['superseded_measurements']:
        lines+=['','保存済みの以前の完了測定（集計には最新を採用）:']+['  '+r['label']+' -> '+r['selected_label']for r in report['superseded_measurements']]
    if report['failed_attempts']:
        lines+=['','失敗記録（成功結果として集計しない）:']+['  '+p for p in report['failed_attempts']]
    lines+=['','採用した生データ:']+['  '+r['benchmark_file']for r in report['measurements']]
    (output/'SETUP_ACCELERATION_RESULTS.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')


def plot(report,output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    fig,axes=plt.subplots(1,3,figsize=(15,5.4),layout='constrained')
    titles={'tangent':'Four tangent + BDDC refreshes\nvalidation excluded; initialization included',
            'cold':'Cold nonlinear field solve','adjoint':'Two-RHS adjoint + shape gradient'}
    lookup={(r['mode'],r['case'],r['setup_backend']):r for r in report['measurements']}
    colors=('#4477aa','#999999','#aa3377','#228833');x=np.arange(3);width=.19
    for ax,mode in zip(axes,MODES):
        for j,(backend,color)in enumerate(zip(BACKENDS,colors)):
            values=[lookup.get((mode,case,backend),{}).get('total_host_seconds',float('nan'))for case in CASES]
            ax.bar(x+(j-1.5)*width,values,width,label=backend,color=color)
        ax.set(xticks=x,xticklabels=['Initial','Difficult','Final'],title=titles[mode],ylabel='Windows host duration [s]')
        ax.grid(axis='y',alpha=.2);ax.set_ylim(bottom=0)
    axes[0].legend(fontsize=8)
    fig.suptitle('D05 setup acceleration: same meshes, material law and accuracy',fontsize=13)
    fig.savefig(output/'setup_acceleration_comparison.png',dpi=170);plt.close(fig)


if __name__=='__main__':
    main()
