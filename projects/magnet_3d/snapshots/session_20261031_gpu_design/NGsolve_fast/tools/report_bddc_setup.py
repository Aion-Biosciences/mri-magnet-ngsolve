"""Report saved-tangent setup profiling, with worker sums distinct from wall time.

This tool reads completed measurements only. It never assembles or solves a PDE.
"""
import argparse
import json
import math
import statistics as stats
from pathlib import Path

import manage


CASES = ('initial', 'difficult', 'final')
THREADS = (1, 8)
MODES = ('stock', 'clone_disabled', 'instrumented')
GROUPS = {
    'element_integration': '要素積分・材料則・接線評価',
    'bddc_constructor': 'BDDC接続・マスク・疎行列構造/確保/初期化',
    'bddc_partition_copy': 'BDDC自由度分類・局所行列コピー',
    'bddc_local_inverse_schur': 'BDDC局所逆行列・Schur計算',
    'bddc_sparse_scatter': 'BDDC疎行列への足し込み',
    'bddc_finalize_scaling': 'BDDC重み・スケーリング',
    'coarse_inverse': 'wirebasket大域逆演算子の構築',
    'infrastructure_remainder': 'その他基盤処理（大域接線行列への足し込み等を含む）',
}
COLORS = ('#4477aa', '#bbbbbb', '#66ccee', '#228833', '#ccbb44', '#aa3377', '#ee6677', '#999933')
COARSE_PARTS = {
    'ordering_and_elimination_graph_s':'順序付け・消去グラフ解析',
    'factor_structure_and_dependency_allocation_s':'因子構造・依存関係の確保',
    'matrix_fill_exclusive_s':'FactorNew内の数値分解以外（主に行列値設定）',
    'numeric_factorization_s':'数値分解',
    'remaining_graph_build_allocation_and_infrastructure_s':'残余（グラフ生成・確保・基盤処理等）',
}
HOST_PHASE_PARTS = {
    key: value for key,value in COARSE_PARTS.items()
    if key != 'remaining_graph_build_allocation_and_infrastructure_s'
}
HOST_PHASE_PARTS['full_setup_remainder_s'] = '残余（要素積分・BDDC局所処理・大域構築の残余等）'

# A documented external activity overlapped this one profiling repetition.
# Do not remove it from the evidence or numerical regression checks.
KNOWN_EXCLUSIONS = {
    'bddc_profile_20261030_v1': [{
        'key': 'difficult_t1/instrumented_1',
        'reason': 'Compilation of the separate coarse-factor interposer (about 0.75 s) overlapped this measurement near 07:36:22-24 UTC on 2026-10-30.',
        'scope': 'performance_and_component_attribution_only',
        'retained_for_numerical_validation': True,
        'record_host_begin_utc': '2026-10-30T07:35:53.422Z',
        'record_host_end_utc': '2026-10-30T07:36:25.781Z',
    }]
}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def distribution(values):
    values = list(values)
    assert values and all(math.isfinite(x) and x >= 0 for x in values)
    return dict(n=len(values), mean=stats.mean(values), median=stats.median(values),
                minimum=min(values), maximum=max(values), samples=values)


def host_seconds(host, key):
    records = host.get('records', host)
    if key not in records:
        raise RuntimeError(f'Missing Windows host timing: {key}')
    value = records[key]
    if isinstance(value, dict):
        for candidate in ('seconds', 'duration_s', 'host_seconds', 'host_seconds_s', 'duration_seconds'):
            if candidate in value:
                value = value[candidate]
                break
        else:
            raise RuntimeError(f'No duration in Windows host timing: {key}')
    value = float(value)
    assert math.isfinite(value) and value > 0
    return value


def counters(row):
    bddc = row['bddc'];integrator = row['integrator']
    assert bddc['thread_counters_are_task_elapsed_sums']
    sections = {};calls = {};histogram = {}
    sizes = dict(element_calls=0, sum_inner_size=0, sum_wire_size=0,
                 max_inner_size=0, max_wire_size=0, coarse_free_dofs=0)
    for worker in bddc['threads']:
        assert worker['clock_regressions'] == 0, 'CLOCK_REALTIME regressed'
        for name, datum in worker['sections'].items():
            assert datum['seconds'] >= 0
            sections[name] = sections.get(name, 0.) + datum['seconds']
            calls[name] = calls.get(name, 0) + datum['calls']
        for name in ('element_calls', 'sum_inner_size', 'sum_wire_size'):
            sizes[name] += worker[name]
        for name in ('max_inner_size', 'max_wire_size', 'coarse_free_dofs'):
            sizes[name] = max(sizes[name], worker[name])
        for size, count in worker['inner_size_histogram'].items():
            histogram[size] = histogram.get(size, 0) + count
    integration = 0.;by_integrator = {}
    for datum in integrator['integrators']:
        value = datum['linearized_seconds_sum'] + datum['matrix_seconds_sum']
        assert value >= 0
        integration += value
        by_integrator[str(datum['integrator'])] = value
    # Constructor, Finalize and coarse calls must be single invocations, not sums
    # of independently invoked solves hidden under a label ending in "wall".
    for name in ('constructor_wall', 'finalize_wall', 'coarse_build_wall'):
        assert calls.get(name, 0) == 1, (name, calls.get(name, 0))
    assert calls.get('coarse_inverse_wall', 0) + calls.get('coarse_preconditioner_finalize_wall', 0) == 1
    return dict(sections=sections, calls=calls, integration_task_seconds=integration,
                integration_by_integrator_task_seconds=by_integrator, local_matrix_sizes=sizes,
                inner_size_histogram=histogram)


def exclusive_single_thread(row):
    c = counters(row);s = c['sections']
    groups = dict(
        element_integration=c['integration_task_seconds'],
        bddc_constructor=s['constructor_wall'],
        bddc_partition_copy=s['element_compress_sum'] + s['element_partition_copy_sum'],
        bddc_local_inverse_schur=s['local_inverse_sum'] + s['local_schur_weights_sum'],
        bddc_sparse_scatter=s['sparse_scatter_sum'],
        bddc_finalize_scaling=s['finalize_scale_wall'],
        coarse_inverse=s['coarse_inverse_wall'] + s['coarse_preconditioner_finalize_wall'],
    )
    remainder = row['linux_realtime_s'] - sum(groups.values())
    assert remainder >= -0.005, 'Exclusive scopes exceed the one-thread CLOCK_REALTIME duration'
    groups['infrastructure_remainder'] = remainder
    return groups


def summarize_measurement(data, host, key, warnings, exclusions):
    assert data['complete'] and data['BLAS_threads'] == 1
    assert data['base_nonlinear_residual'] < 1e-12
    records = []
    for source in data['records']:
        row = dict(source)
        row['host_wall_s'] = host_seconds(host, key + '/' + row['label'])
        row['excluded_from_performance'] = key + '/' + row['label'] in exclusions
        if row['excluded_from_performance']:
            row['performance_exclusion_reason'] = exclusions[key + '/' + row['label']]['reason']
        err = row['relative_errors_vs_stock']
        assert err['matrix'] < 1e-12 and err['preconditioner'] < 1e-10
        clock_difference = abs(row['host_wall_s'] - row['linux_realtime_s'])
        if clock_difference > max(.05, .01*row['host_wall_s']):
            warnings.append(f'{key}/{row["label"]}: Windows and Linux realtime durations differ by {clock_difference:.3f} s')
        records.append(row)
    modes = {}
    for mode in MODES:
        selected = [r for r in records if r['mode'] == mode and not r['excluded_from_performance']]
        cold = [r for r in selected if r['first_assembly']]
        warm = [r for r in selected if not r['first_assembly']]
        assert len(cold) == 1 and len(warm) >= 1
        if len(warm) < 2:
            warnings.append(f'{key}/{mode}: only {len(warm)} warm repetition remains after documented exclusions; no repeat-variability estimate is available for this mode')
        modes[mode] = dict(first_assembly_host_s=cold[0]['host_wall_s'],
                           warm_host_seconds=distribution(r['host_wall_s'] for r in warm))
    stock = modes['stock']['warm_host_seconds']['median']
    clone = modes['clone_disabled']['warm_host_seconds']['median']
    instrumented = modes['instrumented']['warm_host_seconds']['median']
    overhead = dict(clone_vs_stock_percent=(clone/stock-1)*100,
                    counters_vs_disabled_clone_percent=(instrumented/clone-1)*100,
                    instrumented_vs_stock_percent=(instrumented/stock-1)*100)
    if abs(overhead['instrumented_vs_stock_percent']) > 10:
        warnings.append(f'{key}: instrumented/stock time difference is {overhead["instrumented_vs_stock_percent"]:+.1f}%; detailed shares describe the instrumented path, not an exact stock decomposition')
    if overhead['counters_vs_disabled_clone_percent'] > 10:
        warnings.append(f'{key}: timing counters add {overhead["counters_vs_disabled_clone_percent"]:.1f}% versus the disabled clone')
    warm_instrumented = [r for r in records if r['mode'] == 'instrumented' and not r['first_assembly'] and not r['excluded_from_performance']]
    parsed = [counters(r) for r in warm_instrumented]
    first_sizes = parsed[0]['local_matrix_sizes']
    assert all(c['local_matrix_sizes'] == first_sizes for c in parsed)
    coarse = [c['sections']['coarse_inverse_wall'] + c['sections']['coarse_preconditioner_finalize_wall'] for c in parsed]
    out = dict(DOF=data['DOF'], elements=data['elements'], threads=data['threads'],
        base_nonlinear_residual=data['base_nonlinear_residual'], modes=modes, overhead=overhead,
        max_matrix_relative_error=max(r['relative_errors_vs_stock']['matrix'] for r in records),
        max_preconditioner_relative_error=max(r['relative_errors_vs_stock']['preconditioner'] for r in records),
        clock_sleep_host_s=host_seconds(host, key + '/clock_sleep'),
        coarse_inverse_wall_seconds=distribution(coarse),
        coarse_inverse_share_of_instrumented_realtime_percent=100*stats.mean(coarse)/stats.mean(r['linux_realtime_s'] for r in warm_instrumented),
        instrumented_warm_realtime_seconds=distribution(r['linux_realtime_s'] for r in warm_instrumented),
        max_host_vs_realtime_absolute_difference_s=max(abs(r['host_wall_s']-r['linux_realtime_s']) for r in records),
        max_host_vs_realtime_relative_difference_percent=max(100*abs(r['host_wall_s']-r['linux_realtime_s'])/r['host_wall_s'] for r in records),
        local_matrix_sizes=first_sizes, inner_size_histogram=parsed[0]['inner_size_histogram'],
        source_SHA256=data['source_SHA256'], records=records,
        worker_task_seconds_mean={name:stats.mean(c['sections'][name] for c in parsed)
                                 for name in parsed[0]['sections'] if name.endswith('_sum')},
        integrator_task_seconds_mean=stats.mean(c['integration_task_seconds'] for c in parsed),
        integrator_by_id_task_seconds_mean={name:stats.mean(c['integration_by_integrator_task_seconds'][name] for c in parsed)
                                            for name in parsed[0]['integration_by_integrator_task_seconds']})
    if data['threads'] == 1:
        parts = [exclusive_single_thread(r) for r in warm_instrumented]
        means = {name:stats.mean(p[name] for p in parts) for name in GROUPS}
        wall_mean = stats.mean(r['linux_realtime_s'] for r in warm_instrumented)
        assert abs(sum(means.values())-wall_mean) < 1e-6
        out['exclusive_single_thread_warm_mean_s'] = means
        out['exclusive_single_thread_warm_mean_percent'] = {name:100*value/wall_mean for name,value in means.items()}
    return out


def summarize_coarse(data, host, key, main, warnings):
    assert data['complete'] and data['threads']==8 and data['BLAS_threads']==1
    assert data['base_nonlinear_residual']<1e-12
    assert data['source_SHA256']==main['source_SHA256']
    rows=[]
    for source in data['records']:
        row=dict(source);row['host_wall_s']=host_seconds(host,key+'/'+row['label'])
        errors=row['relative_errors_vs_hook_disabled']
        assert errors['matrix']<1e-12 and errors['preconditioner']<1e-10
        assert all(t['clock_regressions']==0 for t in row['bddc']['threads'])
        if row['hook_enabled']:
            parts=row['coarse_phases']
            assert all(parts[k]>=-1e-6 for k in COARSE_PARTS)
            assert abs(sum(parts[k] for k in COARSE_PARTS)-parts['coarse_inverse_wall_s'])<1e-6
            assert parts['factor_spd1_nested_check_s']<=parts['numeric_factorization_s']+1e-6
            row['host_phases'] = host_coarse_phases(row,host,key)
        difference=abs(row['host_wall_s']-row['linux_realtime_s'])
        if difference>max(.05,.01*row['host_wall_s']):
            warnings.append(f'{key}/{row["label"]}: Windows and Linux realtime durations differ by {difference:.3f} s')
        rows.append(row)
    warm=[r for r in rows if r['hook_enabled'] and not r['first_assembly']]
    cold=[r for r in rows if r['first_assembly'] and not r['hook_enabled']]
    assert len(warm)>=2 and len(cold)==1
    means={k:stats.mean(r['coarse_phases'][k] for r in warm) for k in COARSE_PARTS}
    coarse_mean=stats.mean(r['coarse_phases']['coarse_inverse_wall_s'] for r in warm)
    total_mean=stats.mean(r['linux_realtime_s'] for r in warm)
    host_means={k:stats.mean(r['host_phases']['exclusive_parts'][k] for r in warm) for k in HOST_PHASE_PARTS}
    host_total_mean=stats.mean(r['host_wall_s'] for r in warm)
    assert total_mean>coarse_mean and abs(sum(means.values())-coarse_mean)<1e-6
    assert abs(sum(host_means.values())-host_total_mean)<1e-6
    return dict(threads=8,DOF=data['DOF'],source_SHA256=data['source_SHA256'],records=rows,
        hook_disabled_first_assembly_host_s=cold[0]['host_wall_s'],
        hook_enabled_warm_host_seconds=distribution(r['host_wall_s'] for r in warm),
        hook_enabled_warm_realtime_seconds=distribution(r['linux_realtime_s'] for r in warm),
        coarse_inverse_warm_realtime_seconds=distribution(r['coarse_phases']['coarse_inverse_wall_s'] for r in warm),
        exclusive_coarse_phase_warm_mean_s=means,
        exclusive_coarse_phase_share_of_coarse_percent={k:100*v/coarse_mean for k,v in means.items()},
        exclusive_coarse_phase_share_of_full_setup_percent={k:100*v/total_mean for k,v in means.items()},
        ideal_zero_numeric_factorization_setup_speedup=total_mean/(total_mean-means['numeric_factorization_s']),
        exclusive_host_phase_warm_mean_s=host_means,
        exclusive_host_phase_share_of_full_setup_percent={k:100*v/host_total_mean for k,v in host_means.items()},
        ideal_zero_numeric_factorization_host_setup_speedup=host_total_mean/(host_total_mean-host_means['numeric_factorization_s']),
        host_phase_clock_note='Windows NTFS phase markers and total setup markers use the same host clock. The remainder spans the whole tangent setup, not only the coarse inverse; no host-timed outer coarse scope was recorded. Marker I/O is included at scope boundaries and in enclosing nested methods. Nested phase sums are removed before reporting fill.',
        numeric_outer_minus_nested_host_mean_s=stats.mean(r['host_phases']['event_wall_s']['factor_spd_inclusive']-r['host_phases']['event_wall_s']['factor_spd1_inclusive'] for r in warm),
        event_host_minus_realtime_warm_mean_s={k:stats.mean(r['host_phases']['event_host_minus_realtime_s'][k] for r in warm) for k in warm[0]['host_phases']['event_wall_s']},
        ideal_speedup_note='Hypothetical removal of numeric factorization cost only, with every other cost unchanged, for this fixed tangent setup. Not a measured GPU speedup or a full-optimization prediction.',
        max_matrix_relative_error=max(r['relative_errors_vs_hook_disabled']['matrix'] for r in rows),
        max_preconditioner_relative_error=max(r['relative_errors_vs_hook_disabled']['preconditioner'] for r in rows),
        all_actions_bitwise_equal=all(all(r['bitwise_equal_vs_hook_disabled'].values()) for r in rows),
        max_host_vs_realtime_absolute_difference_s=max(abs(r['host_wall_s']-r['linux_realtime_s']) for r in rows),
        max_host_vs_realtime_relative_difference_percent=max(100*abs(r['host_wall_s']-r['linux_realtime_s'])/r['host_wall_s'] for r in rows),
        hook_overhead_note='No warm disabled-hook control was measured in this addon; do not interpret cold-vs-warm difference as timing overhead. Main clone controls are reported separately.',
        scopes_note='Whole-method wall scopes include internal parallel work. FactorSPD1 is a nested check and is excluded from the disjoint phase sum.')


def host_coarse_phases(row,host,key):
    hook=row['cholesky'];files=row['phase_marker_files'];events=hook['events']
    assert hook['marker_errors']==0
    assert hook['marker_files_written']==2*sum(len(calls) for calls in files.values())
    host_events={}
    for event,calls in files.items():
        assert len(calls)==events[event]['calls']
        values=[]
        for item in calls:
            begin=Path(item['begin']).name;end=Path(item['end']).name
            assert begin.endswith('.begin') and end.endswith('.end')
            assert begin[:-6]==end[:-4]
            values.append(host_seconds(host,key+'/'+begin[:-6]))
        host_events[event]=sum(values)
    # These methods are called once for this direct solver. Never add the
    # FactorSPD1 nested check to its enclosing FactorSPD method.
    for event in ('ordering','symbolic_allocate','factor_new_inclusive','factor_spd_inclusive','factor_spd1_inclusive'):
        assert events[event]['calls']==1
    numeric=host_events.get('factor_spd_inclusive',0.)+host_events.get('factor_legacy_inclusive',0.)
    parts=dict(
        ordering_and_elimination_graph_s=host_events['ordering'],
        factor_structure_and_dependency_allocation_s=host_events['symbolic_allocate'],
        matrix_fill_exclusive_s=host_events['factor_new_inclusive']-numeric,
        numeric_factorization_s=numeric,
    )
    assert host_events['factor_spd1_inclusive']<=numeric+1e-6
    parts['full_setup_remainder_s']=row['host_wall_s']-sum(parts.values())
    assert all(value>=0 for value in parts.values()),parts
    return dict(exclusive_parts=parts,event_wall_s=host_events,
                event_host_minus_realtime_s={k:value-events[k]['seconds'] for k,value in host_events.items()})


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--name', default='bddc_profile_20261030_v1')
    ap.add_argument('--require-coarse', action='store_true', help='Require all three coarse-factor interposer measurements')
    args = ap.parse_args();run = manage.checked_run(args.name)
    host_path = run/'validation/host_times.json'
    host = read(host_path);warnings = [];results = {}
    excluded_records = KNOWN_EXCLUSIONS.get(args.name, [])
    exclusions = {row['key']:row for row in excluded_records}
    for case in CASES:
        results[case] = {}
        for threads in THREADS:
            key = f'{case}_t{threads}'
            data = read(run/'results'/key/'result.json')
            assert data['case'] == case and data['threads'] == threads
            results[case][str(threads)] = summarize_measurement(data, host, key, warnings, exclusions)
        assert results[case]['1']['source_SHA256'] == results[case]['8']['source_SHA256']
    coarse_paths={case:run/'results'/f'{case}_coarse_t8'/'result.json' for case in CASES}
    coarse_results={}
    if args.require_coarse or any(p.exists() for p in coarse_paths.values()):
        for case,path in coarse_paths.items():
            if not path.exists():raise RuntimeError(f'Coarse addon is incomplete: {path}')
            coarse_results[case]=summarize_coarse(read(path),host,f'{case}_coarse_t8',results[case]['8'],warnings)
    integrity_path = run/'validation/integrity.json'
    integrity = read(integrity_path) if integrity_path.exists() else None
    if integrity is None:
        warnings.append('Final reference/code/source integrity audit was not present at report generation; numeric source hashes are recorded in each measurement')
    notes = [
        'Three saved converged p4 tangents, identical physical/material/quadrature settings. No remeshing, nonlinear solve or optimization.',
        'Stock and disabled/enabled profiling clones are checked on one deterministic random free-DOF vector. This is a targeted regression check, not proof for every vector.',
        'First assembly is shown separately. Repeated assemblies recreate BDDC through the original InitLevel path. Warm timings use repeat >= 1 records excluding explicitly documented external-activity overlaps; excluded records remain in numerical validation.',
        'Modes were measured sequentially stock -> clone_disabled -> instrumented; cache and run-order effects may contribute to timing differences.',
        'Windows NTFS begin/end duration is the end-to-end setup time. Instrumented scopes use CLOCK_REALTIME; Linux monotonic is retained only as a diagnostic.',
        'One-thread exclusive groups add to the instrumented Linux CLOCK_REALTIME duration. All component percentages use that same clock; they are not precise shares of the Windows duration. Eight-thread task elapsed sums overlap and must not be added to parallel wall time.',
        'BFI integration covers original element-matrix/linearization calls, including basis evaluation and material work. It is not isolated quadrature arithmetic.',
        'BDDC constructor covers connectivity and masks, four sparse graphs and their storage/zeroing, plus weights. It is not isolated allocation.',
        'Sparse scatter scope isolates BDDC matrices only. Global tangent matrix assembly is part of the infrastructure remainder and cannot be claimed separately.',
        'Coarse inverse scope includes the sparse direct solver construction: graph/ordering, symbolic work, allocation and numeric factorization. It is not isolated numerical Cholesky.',
        'These are converged-state setup measurements, not the full Newton trajectory. Prior slow field evaluations can include large CG counts not explained by final-tangent setup.',
        'GPU speedup of these CPU setup components has not been measured. GPU suitability conclusions are engineering hypotheses, not measured CUDA gains.',
        'The additional Cholesky hook records NTFS host phase markers for ordering, factor structure, fill and numeric factorization. Its exclusive remainder covers all setup outside those phases, including FE and local BDDC work. Host phases are preferred for practical time fractions; marker I/O remains included.',
    ]
    data = dict(complete=True,run=args.name,measurements=results,warnings=warnings,notes=notes,
                integrity=integrity,host_times_file=str(host_path),source_precision='float64',excluded_records=excluded_records,
                coarse_internals=coarse_results,
                no_new_physical_solves=True)
    output = run/'output';output.mkdir(exist_ok=True)
    manage.write(output/'setup_profile_results.json', data)
    labels = {'initial':'初期設計', 'difficult':'重い途中設計', 'final':'最終設計'}
    lines = ['接線行列組立・BDDC構築の内訳測定', '',
        '保存済み収束場の接線を使用。p4・物理条件・材料則・積分則は保持。非線形再求解・最適化・再メッシュなし。',
        '8 threads / BLAS1 を実用計測、1 thread / BLAS1 を排他的な内訳計測に使用。',
        '全体時間: Windows NTFS時刻。基本内訳: CLOCK_REALTIME。追加の大域分解はWindows位相マーカーでも照合。warmは初回組立を除く。', '',
        '8スレッドの実用時間（warm中央値、秒）:',
        'ケース             stock    clone無計時   計時付き    計時付き/stock差   大域逆演算子構築[内部秒/内部%]']
    for case in CASES:
        r = results[case]['8'];m = r['modes']
        lines.append(f"{labels[case]:8s} {m['stock']['warm_host_seconds']['median']:9.3f} {m['clone_disabled']['warm_host_seconds']['median']:11.3f} {m['instrumented']['warm_host_seconds']['median']:10.3f} {r['overhead']['instrumented_vs_stock_percent']:+12.2f}% {r['coarse_inverse_wall_seconds']['mean']:10.3f} / {r['coarse_inverse_share_of_instrumented_realtime_percent']:.1f}%")
    lines += ['', '1スレッドの排他的内訳（計時付きwarm平均。Linux CLOCK_REALTIME秒 / 同じ時計による割合）:']
    for case in CASES:
        r = results[case]['1'];parts = r['exclusive_single_thread_warm_mean_s'];shares = r['exclusive_single_thread_warm_mean_percent']
        lines.append(f"  {labels[case]} DOF={r['DOF']:,}, 要素数={r['elements']:,}, 合計={sum(parts.values()):.3f}秒")
        for name,title in GROUPS.items():
            lines.append(f'    {title}: {parts[name]:.3f}秒 / {shares[name]:.2f}%')
        sizes = r['local_matrix_sizes']
        lines.append(f"    局所行列最大サイズ={sizes['max_inner_size']}、wirebasket自由度={sizes['coarse_free_dofs']}、局所サイズ分布={r['inner_size_histogram']}")
    lines += ['', '初回とwarm、計時挿入の影響:']
    for case in CASES:
        for threads in THREADS:
            r = results[case][str(threads)];m = r['modes'];o = r['overhead']
            lines.append(f"  {case} t{threads}: stock初回={m['stock']['first_assembly_host_s']:.3f}秒、warm={m['stock']['warm_host_seconds']['median']:.3f}秒 [min={m['stock']['warm_host_seconds']['minimum']:.3f}, max={m['stock']['warm_host_seconds']['maximum']:.3f}, n={m['stock']['warm_host_seconds']['n']}]、clone差={o['clone_vs_stock_percent']:+.2f}%、計時カウンタ追加差={o['counters_vs_disabled_clone_percent']:+.2f}%")
    max_a = max(r['max_matrix_relative_error'] for c in results.values() for r in c.values())
    max_p = max(r['max_preconditioner_relative_error'] for c in results.values() for r in c.values())
    lines += ['', f'同じ固定ランダムベクトルによるstock比較: 行列作用の最大相対誤差={max_a:.3e}、BDDC作用={max_p:.3e}。',
        '1スレッドの残余は大域接線行列への足し込み・制御・メモリ処理等を含み、その単独時間を測ったものではない。',
        '要素積分は元の要素接線呼出し全体（積分・材料則・接線評価等）。BDDC構築は接続/マスク/4種の疎行列構造・確保・ゼロ初期化/重みを含む。',
        '大域逆演算子構築は順序付け・記号処理・確保・数値分解を含む。数値Choleskyだけの時間ではない。',
        '8スレッドの要素積分や局所処理の累積時間は並行したworker-timeであり、壁時計時間に加算しない。',
        '内訳割合の分母はLinux CLOCK_REALTIMEの合計で統一。Windows時間とは時計差があるため、厳密なWindows時間割合として扱わない。',
        'CPU内訳の測定であり、GPU移植後の速度は未測定。最終接線の結果を全Newton反復へそのまま外挿しない。']
    if coarse_results:
        lines += ['', '8スレッドの大域直接解法の位相時間（warm平均、Windows NTFS。実時間の割合にはこちらを使用）:']
        for case in CASES:
            r=coarse_results[case]
            lines.append(f"  {labels[case]}: 全接線+BDDC={r['hook_enabled_warm_host_seconds']['mean']:.3f}秒、中央値={r['hook_enabled_warm_host_seconds']['median']:.3f}秒")
            for key,title in HOST_PHASE_PARTS.items():
                lines.append(f"    {title}: {r['exclusive_host_phase_warm_mean_s'][key]:.3f}秒 / 全接線+BDDCの{r['exclusive_host_phase_share_of_full_setup_percent'][key]:.2f}%")
            lines.append(f"    数値分解時間だけを仮にゼロにした場合の、この固定接線setupの理想上限={r['ideal_zero_numeric_factorization_host_setup_speedup']:.3f}倍（GPU実測・最適化全体の予測ではない）。")
            lines.append(f"    数値分解の外側FactorSPDと内側FactorSPD1の差={r['numeric_outer_minus_nested_host_mean_s']:.4f}秒（境界処理・入れ子マーカーI/O等を含む）。")
        lines += ['  Windows位相計測の残余は全接線setupからの差分。要素積分・局所BDDC処理等を含み、大域構築だけの残余ではない。',
                  '  位相マーカーのファイルI/Oを含む。入れ子のマーカーI/Oは親位相にも含まれるため、極短い位相は境界コストの影響を受ける。',
                  '', '8スレッドの大域逆演算子構築の追加分解（warm平均、Linux CLOCK_REALTIME。時計差に注意）:']
        for case in CASES:
            r=coarse_results[case]
            lines.append(f"  {labels[case]}: 全接線+BDDC={r['hook_enabled_warm_realtime_seconds']['mean']:.3f}内部秒、大域逆演算子構築={r['coarse_inverse_warm_realtime_seconds']['mean']:.3f}内部秒、Windows全体中央値={r['hook_enabled_warm_host_seconds']['median']:.3f}秒")
            for key,title in COARSE_PARTS.items():
                lines.append(f"    {title}: {r['exclusive_coarse_phase_warm_mean_s'][key]:.3f}秒 / 大域構築の{r['exclusive_coarse_phase_share_of_coarse_percent'][key]:.2f}% / 全接線+BDDCの{r['exclusive_coarse_phase_share_of_full_setup_percent'][key]:.2f}%")
        lines += ['  追加hookの無効warm対照は未測定。初回無効/後続有効の差をhook overheadとは解釈しない。',
                  '  FactorSPD1はFactorSPDの内側の確認用計時。重複加算せず、数値分解にはFactorSPD/legacyの外側時間を使用。',
                  '  追加測定の残余もグラフ生成・確保等の混在時間であり、グラフ生成だけを分離計時した値ではない。']
    lines += ['', '時計差の最大値（全mode・初回含む）:']
    for case in CASES:
        for threads in THREADS:
            r=results[case][str(threads)]
            lines.append(f"  {case} t{threads}: |Windows - Linux realtime| <= {r['max_host_vs_realtime_absolute_difference_s']:.3f}秒 / {r['max_host_vs_realtime_relative_difference_percent']:.2f}%")
    if excluded_records:
        lines += ['', '性能・内訳の集計から除外した記録（数値一致の検証には保持）:']
        for row in excluded_records:
            lines.append('  '+row['key']+': '+row['reason'])
        lines.append('  difficult_t1のinstrumentedは残りwarm 1回で集計。測定ファイルは削除・変更していない。')
    if warnings:
        lines += ['', '測定上の注意:'] + ['  '+x for x in warnings]
    if integrity is not None:
        lines += ['', '保全監査: validation/integrity.json（詳細はJSON）']
    (output/'SETUP_PROFILE_RESULTS.txt').write_text('\n'.join(lines)+'\n',encoding='utf8')
    plot(results, output)
    if coarse_results:
        plot_coarse(coarse_results,output)
        plot_host_phases(coarse_results,output)
    print('\n'.join(lines[:12]))
    print(json.dumps(dict(complete=True, warnings=warnings, max_matrix_error=max_a,max_preconditioner_error=max_p),ensure_ascii=False))


def plot(results, output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    names = ['Initial', 'Difficult', 'Final']
    fig,axes = plt.subplots(1,2,figsize=(13,6),layout='constrained',gridspec_kw={'width_ratios':[1.25,1]})
    left = np.zeros(len(CASES))
    english = ('Element integration', 'BDDC structure/allocation', 'BDDC partition/copy',
               'Local inverse + Schur', 'BDDC sparse scatter', 'BDDC scaling',
               'Coarse inverse construction', 'Infrastructure remainder')
    for (group,_),title,color in zip(GROUPS.items(),english,COLORS):
        values = np.array([results[c]['1']['exclusive_single_thread_warm_mean_s'][group] for c in CASES])
        axes[0].barh(names,values,left=left,label=title,color=color)
        left += values
    axes[0].set(title='1 thread: exclusive instrumented setup',xlabel='Warm mean CLOCK_REALTIME duration [s]')
    axes[0].invert_yaxis();axes[0].legend(fontsize=8,loc='upper center',bbox_to_anchor=(.5,-.18),ncol=2)
    x = np.arange(len(CASES));width=.24
    for offset,mode,title,color in [(-1,'stock','Stock','#4477aa'),(0,'clone_disabled','Clone, counters off','#66ccee'),(1,'instrumented','Instrumented','#ee6677')]:
        med = np.array([results[c]['8']['modes'][mode]['warm_host_seconds']['median'] for c in CASES])
        low = np.array([results[c]['8']['modes'][mode]['warm_host_seconds']['minimum'] for c in CASES])
        high = np.array([results[c]['8']['modes'][mode]['warm_host_seconds']['maximum'] for c in CASES])
        axes[1].bar(x+offset*width,med,width,color=color,label=title,yerr=np.vstack([med-low,high-med]),capsize=3)
    axes[1].set(xticks=x,xticklabels=names,title='8 threads: actual setup wall time',ylabel='Warm median Windows time [s]')
    axes[1].legend(fontsize=8);axes[1].grid(axis='y',alpha=.2);axes[0].grid(axis='x',alpha=.2)
    fig.suptitle('D05 tangent + BDDC setup: saved converged states, FP64',fontsize=13)
    fig.savefig(output/'setup_profile.png',dpi=170);plt.close(fig)


def plot_coarse(results,output):
    import matplotlib.pyplot as plt
    import numpy as np
    fig,ax=plt.subplots(figsize=(10,5),layout='constrained')
    names=['Initial','Difficult','Final'];left=np.zeros(3)
    english=['Ordering + elimination graph','Factor structure/dependencies',
             'Matrix-value fill','Numeric factorization','Graph build/allocation/infrastructure remainder']
    for key,title,color in zip(COARSE_PARTS,english,('#4477aa','#66ccee','#ccbb44','#ee6677','#999999')):
        values=np.array([results[c]['exclusive_coarse_phase_warm_mean_s'][key] for c in CASES])
        ax.barh(names,values,left=left,label=title,color=color);left+=values
    ax.invert_yaxis();ax.set(xlabel='Warm mean CLOCK_REALTIME wall duration [s]',
        title='8-thread coarse inverse construction: disjoint method scopes')
    ax.grid(axis='x',alpha=.2);ax.legend(fontsize=8,loc='upper center',bbox_to_anchor=(.5,-.18),ncol=2)
    fig.savefig(output/'coarse_setup_profile.png',dpi=170);plt.close(fig)


def plot_host_phases(results, output):
    import matplotlib.pyplot as plt
    import numpy as np
    fig, ax = plt.subplots(figsize=(10, 5), layout='constrained')
    names = ['Initial', 'Difficult', 'Final']; left = np.zeros(3)
    titles = ['Ordering + elimination graph', 'Factor structure/dependencies',
              'FactorNew work outside factorization', 'Numeric factorization',
              'Remaining full setup (FE + BDDC + infrastructure)']
    for key, title, color in zip(HOST_PHASE_PARTS, titles,
                                 ('#4477aa', '#66ccee', '#ccbb44', '#ee6677', '#aaaaaa')):
        values = np.array([results[c]['exclusive_host_phase_warm_mean_s'][key] for c in CASES])
        ax.barh(names, values, left=left, label=title, color=color)
        if key == 'numeric_factorization_s':
            for y, value, start in zip(names, values, left):
                ax.text(start+value/2, y, f'{value:.2f} s', ha='center', va='center')
        left += values
    for y, total in zip(names, left):
        ax.text(total+.08, y, f'{total:.2f} s', va='center', fontsize=9)
    ax.set_xlim(0, max(left)*1.13)
    ax.invert_yaxis()
    ax.set(xlabel='Warm mean Windows host duration [s] (3 repetitions)',
           title='8-thread tangent + BDDC setup: independently timed host phases')
    ax.grid(axis='x', alpha=.2)
    ax.legend(fontsize=8, loc='upper center', bbox_to_anchor=(.5, -.18), ncol=2)
    fig.savefig(output/'host_setup_phases.png', dpi=170)
    plt.close(fig)


if __name__=='__main__':
    main()
