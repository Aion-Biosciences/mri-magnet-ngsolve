"""Collect measured RF timings and same-mesh accuracy without running FEM."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def collect():
    rows = []
    for path in sorted((ROOT/'runs').glob('rf4_*/validation/benchmark_result.json')):
        value = read(path)
        host = read(path.with_name('host.json'))
        recovered = (host.get('accepted_pipeline_complete') is True
                     and host.get('numerical_source_snapshot_unchanged') is True)
        if not recovered and (host.get('returncode') != 0 or not host.get('source_rf_unchanged')):
            continue
        if recovered:
            import sys
            sys.path.insert(0,str(ROOT/'gui'))
            from magnet_gui.rf_device_results import load
            load(path.parents[1])  # Recheck every sealed field hash after recovery.
        em = value['em']
        source = read(ROOT/'runs'/value['source_rf']/'output/rf_device/result.json')
        row = dict(run=path.parents[1].name, mode=value['mode'],
            kind=em['kind'], source_rf=value['source_rf'],
            backend=value['backend'], threads=value['threads'],
            elapsed_s=value['elapsed_s'], host_elapsed_s=host['elapsed_s'],
            mesh_sha256=value['mesh_sha256'], complex_dofs=em['complex_dofs'],
            true_relative_residual=em['true_relative_residual'],
            power_balance_relative=em['power_balance_relative'],
            comparison_to_chapter3=value['comparison_to_chapter3'],
            winding_basis_snr=value['nmr_winding_basis']['snr_terminal_ideal_t0'],
            full_pipeline_snr=value['full_pipeline_snr'], Qinternal=value['Qinternal'],
            phases_s=em['phase_seconds'], source_rf_unchanged=host.get('source_rf_unchanged'),
            numerical_source_snapshot_unchanged=host.get('numerical_source_snapshot_unchanged',True),
            monitor_recovery=host.get('monitor_recovery'),
            host_memory=host.get('peak_accounted_bytes', host.get('peak_parent_children_rss_bytes')),
            host_memory_definition='RSS/private/external' if 'peak_accounted_bytes' in host else 'local RSS',
            execution_provenance=value['packages'])
        if value['mode'] == 'pipeline':
            result = read(path.parents[1]/'output/rf_device/result.json')
            row.update(frequency_solutions=result['frequency_solutions'],
                linear_rhs_solves=result['new_FEM_solves'],
                NMR_samples=result['nmr']['excitation']['total_samples'],
                Qinternal_relative_to_chapter3=abs(value['Qinternal']/source['circuit']['Qinternal']-1),
                SNR_relative_to_chapter3=abs(value['full_pipeline_snr']/source['nmr']['snr_terminal_ideal_t0']-1),
                sum_frequency_seconds=sum(r['total_seconds'] for r in result['frequency_reports'])
                if all('total_seconds' in r for r in result['frequency_reports']) else None)
        rows.append(row)
    for row in rows:
        baseline = next((b for b in rows if b['backend']=='umfpack' and b['threads']==1
            and b['source_rf']==row['source_rf'] and b['mode']==row['mode']
            and b['mesh_sha256']==row['mesh_sha256']), None)
        row['speedup_vs_same_mesh_umfpack1'] = baseline['elapsed_s']/row['elapsed_s'] if baseline else None
        row['baseline_run'] = baseline['run'] if baseline else None
    return dict(format='rf-stage4-performance/1.0',
        scope='Measured same saved mesh; load of that mesh precedes timed region; pipeline includes RF sweep, circuit, NMR, native/result save. Fresh CAD/mesh generation is excluded equally.',
        source_models='Chapter-three compact synthetic DC fixtures, not a physical coil technology ranking',
        arithmetic='double precision, complex128, unchanged residual/power/integration tolerances',
        rows=rows)


if __name__ == '__main__':
    report = collect()
    destination = ROOT/'gui/validation/RF_STAGE4_ACCELERATION_20261129.json'
    destination.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps([dict(run=r['run'],seconds=round(r['elapsed_s'],3),
        speedup=r['speedup_vs_same_mesh_umfpack1'],Z_relative=r['comparison_to_chapter3']['impedance_relative'],
        SNR_relative=r.get('SNR_relative_to_chapter3')) for r in report['rows']],indent=2))
