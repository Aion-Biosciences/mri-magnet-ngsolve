"""Read serial fixed-mesh reuse benchmarks using Windows NTFS phase times.

This reporting-only tool never executes numerical modules. Nested validation
is removed exactly once; state cleanup stays in the measured total.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path

import manage

CASES = ('initial', 'difficult', 'final')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for part in iter(lambda: stream.read(1024*1024), b''):
            h.update(part)
    return h.hexdigest()


def union_ns(intervals):
    total = 0; end = None
    for left, right in sorted(intervals):
        assert right > left
        total += right-left if end is None or left > end else max(0, right-end)
        end = max(right, end if end is not None else right)
    return total


def phases(folder):
    rows = []
    for data in read(folder/'timing/phases.json'):
        assert data['success'], data
        prefix = folder/'timing'/data['label']
        begin = prefix.with_suffix('.begin').stat().st_mtime_ns
        end = prefix.with_suffix('.end').stat().st_mtime_ns
        assert end > begin, data
        rows.append(dict(label=data['label'], name=data['name'], begin_ns=begin,
            end_ns=end, seconds=(end-begin)*1e-9))
    return rows


def summarize(path, run, verify):
    data = read(path); assert data['complete'] and data['mode'] == 'field_and_adjoint'
    groups = {}
    rows = phases(path.parent)
    for row in rows:
        groups.setdefault(row['name'], []).append(row)
    totals = groups['field_and_adjoint_including_validation']; assert len(totals) == 1
    total = totals[0]
    excluded = groups['validation_actions']; assert len(excluded) == 1
    for row in excluded:
        assert total['begin_ns'] <= row['begin_ns'] < row['end_ns'] <= total['end_ns']
    excluded_s = union_ns([(r['begin_ns'], r['end_ns']) for r in excluded])*1e-9
    net = total['seconds']-excluded_s; assert net > 0
    assert len(groups['state_cleanup']) == 1
    field, adjoint = data['field'], data['adjoint']
    assert field['complete'] and adjoint['complete'] and data['BLAS_threads'] == 1
    assert field['nonlinear_relative_residual'] < 1e-12
    assert adjoint['base_nonlinear_residual'] < 1e-12
    assert adjoint['saved_sample_max_error_T'] < 1e-12
    assert set(adjoint['linear']) == {'J', 'mean_T'}
    assert all(v['actual_relative_residual'] < 1e-9 for v in adjoint['linear'].values())
    for step in field['history']:
        row = step['linear']
        assert row['actual_relative_residual'] <= max(1e-8, 10*row['tolerance'])
    validation = data['validation']
    for key in ('field_vs_frozen_saved', 'field_vs_prior'):
        if key not in validation:
            continue
        assert validation[key]['potential_relative_error'] < 1e-9
        assert validation[key]['ROI_component_max_error_T'] < 1e-10
    assert validation['native_CPU']['native_CPU_nonlinear_relative_residual'] < 1e-12
    if data['policy']['shared_context']:
        assert validation['native_CPU']['tangent_action_checked']
        assert all(x < 1e-12 for x in validation['native_CPU']['GPU_vs_native_CPU_action_errors'])
        delta = data['adjoint_gpu_coarse_delta']
        assert delta['analysis_calls'] == delta['constructors'] == 0
        assert delta['factor_calls'] == delta['refactor_calls'] <= 1
    for name in ('field', 'adjoint'):
        coarse = data[name]['setup']['gpu_coarse']
        assert coarse['device_apply_calls'] > 0 and coarse['host_apply_calls'] == 0
        assert coarse['precision'] == 'float64' and not coarse['hybrid_execute']
    for row in validation.get('gradients_vs_prior', {}).get('rows', {}).values():
        assert row['relative_gradient_error'] < 1e-8
        assert row['direction_error_scaled_by_reference_gradient_norm'] < 1e-8
    integrity = dict(verified_current_files=verify)
    if verify:
        for relative, expected in data['source_SHA256'].items():
            assert sha(manage.ROOT/relative) == expected, relative
        implementation = manage.ROOT/'runs'/data['implementation_run']
        for relative, expected in data['code_SHA256'].items():
            assert sha(implementation/'code'/relative) == expected, relative
        assert sha(run/'code/benchmark_reuse.py') == data['driver_SHA256']
    return dict(label=path.parent.relative_to(run/'results').as_posix(), case=data['case'],
        comparison_label=data.get('comparison_label'), comparison_benchmark_SHA256=data.get('comparison_benchmark_SHA256'),
        implementation=data['implementation'], implementation_run=data['implementation_run'],
        policy=data['policy'], threads=data['threads'], order=data['order'], DOF=data['DOF'],
        source_SHA256=data['source_SHA256'], benchmark_SHA256=sha(path),
        host_total_seconds=net, outer_seconds=total['seconds'], excluded_validation_seconds=excluded_s,
        end_ns=total['end_ns'],
        host_phases={name:dict(count=len(items), seconds=sum(row['seconds'] for row in items)) for name, items in groups.items()},
        host_phase_records=rows,
        field_counts=dict(Newton_updates=field['Newton_updates'], CG_iterations=field['CG_iterations'],
                          BDDC_refreshes=sum(bool(h['BDDC_refreshed']) for h in field['history'])),
        adjoint_CG_iterations=sum(v['iterations'] for v in adjoint['linear'].values()),
        metrics=field['metrics'], validation=validation, numerical_checks=dict(
            nonlinear_relative_residual=field['nonlinear_relative_residual'],
            adjoint_true_residual_max=max(v['actual_relative_residual'] for v in adjoint['linear'].values())),
        field_setup=field['setup'], adjoint_setup=adjoint['setup'],
        adjoint_gpu_coarse_delta=data['adjoint_gpu_coarse_delta'], integrity=integrity)


def write_text(report, output):
    lines = ['同一メッシュでの順解析＋2右辺随伴：共有・残差再利用・GPU行列再利用の実測比較', '',
        'Windows NTFSの外側区間から検証区間だけを除外。終了時の解放処理を含む。',
        '各行の内訳は入れ子になっているため、総時間に加算しない。', '',
        'case       prior[s]    reuse[s]    speedup  Newton prior/reuse  CG(field) prior/reuse']
    for case, pair in report['pairs'].items():
        old, new = pair['prior'], pair['reuse']
        lines.append(f"{case:10s} {old['host_total_seconds']:10.3f} {new['host_total_seconds']:10.3f} {pair['measured_speedup']:9.3f}x  "
            f"{old['field_counts']['Newton_updates']}/{new['field_counts']['Newton_updates']}  {old['field_counts']['CG_iterations']}/{new['field_counts']['CG_iterations']}")
        for label, row in [('prior', old), ('reuse', new)]:
            p = row['host_phases']; d = row['adjoint_gpu_coarse_delta']
            lines.append(f"  {label}: field={p['cold_solve_total']['seconds']:.3f}s, adjoint={p['adjoint_total']['seconds']:.3f}s, cleanup={p['state_cleanup']['seconds']:.3f}s; "
                f"adjoint追加analysis={d['analysis_calls']}, factor={d['factor_calls']}, refactor={d['refactor_calls']}。")
    if report['missing_cases']:
        lines += ['', '未完了の比較: '+', '.join(report['missing_cases'])]
    if report['ablations']:
        lines += ['', '初期設計の機能別比較（指定フラグを無効化、総時間に対する差）:']
        for row in report['ablations']:
            lines.append(f"  {row['disabled_feature']}: {row['host_total_seconds']:.3f}s、全部有効との差 {row['difference_vs_all_enabled_seconds']:+.3f}s。")
        lines.append('  shared_context無効時は、随伴も共有gpu-assemblyから独立cudss（以前の最速構成）に変わる。この差は共有方式と随伴準備方式を合わせた比較であり、キャッシュ共有だけの効果ではない。')
        lines.append('  residual_reuseとresident_csrは、それぞれ該当フラグだけを変更した比較。')
        lines.append('  各差には機能間の相互作用があるため、3つの差を合計して全体短縮量とは解釈しない。')
    lines += ['', '範囲と検証:',
        '  prior=以前のgpu-assembly順解析＋独立cudss随伴、reuse=共有コンテキスト・残差再利用を有効化した新実装。',
        '  保存済みinitial/difficult/finalの同一メッシュをcoldから計算し、順解析の場と2随伴勾配を比較。',
        '  非線形残差<1e-12、相対ポテンシャル差<1e-9、ROI成分差<1e-10T、相対勾配差<1e-8を確認。',
        '  新共有実装の最終接線は、同じphiで独立にCPU組み立てした作用と相対1e-12未満で比較。',
        '  これは固定入力の処理時間。メッシュ生成、worker起動、最適化経路を含む全体速度比は別の完走比較で測る。',
        '  cuDSS解析はCPU順序付けを含み、CG内部の粗問題・局所前処理・SpMVは個別計時していない。',
        '  共有コンテキストのsetupカウンタは累積値。随伴追加分は順解析時点との差を使う。',
        '  CPU有限差分の推定時間は使用しない。', '', '詳細: reuse_acceleration_comparison.json']
    (output/'REUSE_ACCELERATION_RESULTS.txt').write_text('\n'.join(lines)+'\n', encoding='utf-8')


def plot(report, output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    cases = list(report['pairs'])
    if not cases:
        return
    fig, ax = plt.subplots(figsize=(8, 4.8), layout='constrained')
    for k, title, shift, color in [('prior', 'Previous setup acceleration', -.18, '#4477aa'),
                                  ('reuse', 'Shared context + residual/CSR reuse', .18, '#228833')]:
        vals = [report['pairs'][c][k]['host_total_seconds'] for c in cases]
        bars = ax.bar([i+shift for i in range(len(cases))], vals, width=.36, label=title, color=color)
        ax.bar_label(bars, fmt='%.2fs', fontsize=9)
    ax.set(xticks=range(len(cases)), xticklabels=cases, ylabel='Windows host seconds',
        title='Same-mesh cold field + two-RHS adjoint, validation excluded')
    ax.set_ylim(0,1.28*max(report['pairs'][c][k]['host_total_seconds'] for c in cases for k in ('prior','reuse')))
    ax.legend(); ax.grid(axis='y', alpha=.2)
    fig.savefig(output/'reuse_acceleration_comparison.png', dpi=170); plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', default='reuse_accel_20261030_v1')
    parser.add_argument('--require-full', action='store_true')
    parser.add_argument('--verify-files', action='store_true')
    parser.add_argument('--no-plots', action='store_true')
    args = parser.parse_args()
    assert os.name == 'nt', 'Windows Python is required for authoritative NTFS timestamps'
    run = manage.checked_run(args.run)
    rows = [summarize(p, run, args.verify_files) for p in sorted((run/'results').glob('*/benchmark.json'))
            if read(p).get('mode') == 'field_and_adjoint']
    selected = {}
    for row in rows:
        policy = row['policy']
        full = row['implementation'] == 'prior' or (policy['shared_context'] and policy['residual_reuse'] and policy['resident_csr'])
        if not full:
            continue
        key = (row['case'], row['implementation'])
        if key not in selected or row['end_ns'] > selected[key]['end_ns']:
            selected[key] = row
    pairs = {}; missing = []
    for case in CASES:
        if any((case, key) not in selected for key in ('prior', 'reuse')):
            missing.append(case); continue
        new = selected[(case, 'reuse')]
        matches = [row for row in rows if row['label'] == new['comparison_label']]
        assert len(matches) == 1, ('Missing exact prior benchmark used for numerical comparison', new['label'])
        old = matches[0]
        assert old['implementation'] == 'prior' and old['case'] == case
        assert old['benchmark_SHA256'] == new['comparison_benchmark_SHA256']
        assert old['source_SHA256'] == new['source_SHA256']
        assert (old['order'], old['DOF'], old['threads']) == (new['order'], new['DOF'], new['threads'])
        assert new['validation'].get('field_vs_prior') and new['validation'].get('gradients_vs_prior')
        pairs[case] = dict(prior=old, reuse=new,
            measured_speedup=old['host_total_seconds']/new['host_total_seconds'],
            measured_time_reduction_percent=100*(1-new['host_total_seconds']/old['host_total_seconds']))
    if args.require_full:
        assert not missing, missing
    ablations=[]
    if 'initial' in pairs:
        latest={}
        for row in rows:
            if row['case']!='initial' or row['implementation']!='reuse':continue
            disabled=[key for key in ('shared_context','residual_reuse','resident_csr')if not row['policy'][key]]
            if len(disabled)!=1:continue
            key=disabled[0]
            if key not in latest or row['end_ns']>latest[key]['end_ns']:latest[key]=row
        baseline=pairs['initial']['reuse']['host_total_seconds']
        for key,row in sorted(latest.items()):
            ablations.append(dict(disabled_feature=key,label=row['label'],host_total_seconds=row['host_total_seconds'],
                difference_vs_all_enabled_seconds=row['host_total_seconds']-baseline,
                time_ratio_vs_all_enabled=row['host_total_seconds']/baseline,
                policy=row['policy'],
                isolates_one_mechanism=key!='shared_context',
                interpretation=('Disabling shared_context also changes the adjoint setup from shared gpu-assembly to standalone cudss, the prior measured fastest standalone choice. This measures the combined context-sharing and adjoint-setup policy change, not cache-sharing alone.'
                    if key=='shared_context' else 'Only the indicated flag changes relative to the all-enabled implementation.')))
    report = dict(complete=not missing, generated_utc=manage.now(), run=run.name,
        comparison='Serial same-mesh full field + two-RHS adjoint pipeline; no CPU extrapolation',
        clock='Windows NTFS', pairs=pairs, ablations=ablations, missing_cases=missing, all_completed_measurements=rows,
        limitations=[
            'The no-shared-context ablation uses standalone adjoint=cudss, whereas the full implementation uses shared adjoint=gpu-assembly. Its difference includes both context sharing and the adjoint setup backend; it does not isolate cache sharing alone.',
            'The residual-reuse and resident-CSR ablations each change only the indicated flag. Their timing differences can interact and must not be added to infer total acceleration.',
            'Fixed-mesh pipeline timings exclude mesh loading and validation, include final state cleanup, and do not measure the complete optimization workflow.',
        ],
        scope='Outer field_and_adjoint_including_validation minus validation union; includes state_cleanup. No sum of nested component totals.')
    output = run/'output'; output.mkdir(exist_ok=True)
    manage.write(output/'reuse_acceleration_comparison.json', report)
    write_text(report, output)
    if not args.no_plots:
        plot(report, output)
    print(json.dumps(dict(complete=report['complete'], cases=list(pairs), missing=missing,
        report=str(output/'REUSE_ACCELERATION_RESULTS.txt'))))


if __name__ == '__main__':
    main()
