"""Read-only native postprocessing; never assemble, mesh, or solve a field.

Writes only the explicitly requested independent diagnostic JSON. It does not
publish an RF result or modify saved inputs, native fields, or worker outputs.
"""
import argparse
import copy
import json
import math
from pathlib import Path
import time

import numpy as np

from magnet_gui.jobs import read, write, utc
from magnet_gui.nmr_physics import _points, _roi, GAMMA_HZ_T
from magnet_gui.result_bundle import sha_file
from magnet_gui.rf_circuit import evaluate_circuit
from magnet_gui.rf_device_results import _accepted_em
from magnet_gui.rf_nmr import evaluate_rf_nmr, refer_winding_fields_and_losses
from magnet_gui.rf_results import validate_record


def accepted_reports(run):
    rows = []
    for path in (run/'validation/rf_frequencies').glob('f_*.json'):
        saved = read(path)
        report = saved['report']
        _accepted_em(report)
        rows.append((saved['accepted_frequency_count'], report, path))
    rows.sort(key=lambda row: row[0])
    return rows


def source_circuit(run, *, replay=False):
    rows = accepted_reports(run)
    design = validate_record(read(run/'rf_design.json'))['design']
    native = read(run/'output/rf_device/native/metadata.json')
    f0 = native['report']['frequency_hz']
    by_frequency = {report['frequency_hz']: report for _, report, _ in rows}
    # The managed design under review uses this explicit three-point default.
    initial = design['numerics']['frequencies_hz'] or [.75*f0, f0, 1.25*f0]
    initial = sorted(set(initial+design['storage']['full_field_frequencies_hz']+[f0]))
    calls = []

    def lookup(frequency):
        if frequency not in by_frequency:
            raise ValueError('Replay requested an unsaved frequency; no solve allowed: '+repr(frequency))
        return by_frequency[frequency]

    def impedance(frequency):
        calls.append(frequency)
        value = lookup(frequency)['impedance_ohm']
        return complex(value['real'], value['imag'])

    def capacitance(frequency):
        return lookup(frequency)['parasitic']['capacitance_F']

    em = lookup(f0)
    c = evaluate_circuit(initial, [complex(**lookup(f)['impedance_ohm']) for f in initial], design,
        target_frequency_hz=f0, capacitances_F=[capacitance(f) for f in initial],
        parasitic_capacitance_F=em['parasitic']['capacitance_F'],
        dielectric_loss_tangent=em['parasitic'].get('loss_tangent', 0.),
        dielectric_temperature_K=em['parasitic'].get('temperature_K', 298.15),
        evaluate_impedance=impedance if replay else None,
        evaluate_capacitance=capacitance if replay else None,
        max_refinement_evaluations=8)
    return design, em, c, rows, calls


def readback(run):
    from magnet_gui.rf_bias_reader import RfBiasReader
    from magnet_gui.rf_device_solver import load_device_state
    import ngsolve as ng
    ng.SetNumThreads(1)
    started = time.monotonic()
    run = Path(run).resolve()
    design, em, circuit, reports, _ = source_circuit(run)
    project = read(run/'rf_project.json')
    protected = [run/name for name in ('rf_design.json','rf_project.json','config/rf_request.json',
                 'validation/rf_input_manifest.json','validation/rf_runtime_manifest.json')]
    protected += list((run/'output/rf_device/native').glob('*'))
    before = {p.relative_to(run).as_posix(): sha_file(p) for p in protected if p.is_file()}
    state = load_device_state(run/'output/rf_device/native')
    reader = RfBiasReader(run/'source_dc')
    try:
        center, radii = _roi(project)
        bcenter = reader.evaluate_air(center[None,:])[0]
        f0 = float(GAMMA_HZ_T*np.linalg.norm(bcenter))
        if not math.isclose(f0, em['frequency_hz'], rel_tol=1e-12):
            raise ValueError('Saved DC center resonance and RF frequency differ')
        if state.report != em:
            raise ValueError('Accepted frequency report differs from saved native report')
        volume = float(4*math.pi/3*np.prod(radii)*1e-9)
        b0 = np.empty((0,3));b1 = np.empty((0,3),complex)
        levels=[];worker_equivalent=None;max_samples=None
        for power in (10,12,14,16):
            points = _points(project,power)
            fresh = points[len(b0):]
            b0 = np.concatenate((b0,reader.evaluate_air(fresh)))
            b1 = np.concatenate((b1,state.sample(fresh*.001)['B_T']))
            field,losses = refer_winding_fields_and_losses(b1,em['losses_per_A2'],circuit)
            nmr = evaluate_rf_nmr(b0,field,np.full(len(points),volume/len(points)),bcenter,design,losses,
                frequency_hz=f0,expected_resistance_ohm=circuit['target']['internal_resistance_ohm'])
            row=dict(points=len(points),roi_percent=nmr['excitation']['roi_percent'],
                     volume_mm3=nmr['excitation']['volume_mm3'],signal_rms_V=nmr['signal']['terminal_rms_V'],
                     snr=nmr['snr_terminal_ideal_t0'])
            if levels:
                row.update(volume_change_percentage_points=abs(row['roi_percent']-levels[-1]['roi_percent']),
                    signal_relative_change=abs(row['signal_rms_V']-levels[-1]['signal_rms_V'])/max(row['signal_rms_V'],1e-30))
            levels.append(row)
            meets=(len(levels)>1 and row['volume_change_percentage_points']<=.15
                   and row['signal_relative_change']<=.01)
            if meets and worker_equivalent is None:
                worker_equivalent=copy.deepcopy(nmr)
                worker_equivalent['worker_stop_points']=len(points)
            max_samples=nmr
            print(json.dumps(row),flush=True)
        if worker_equivalent is None:
            worker_equivalent=copy.deepcopy(max_samples)
            worker_equivalent['worker_stop_points']=len(points)
        after = {p.relative_to(run).as_posix():sha_file(p) for p in protected if p.is_file()}
        if before != after: raise ValueError('Protected source/native files changed during independent readback')
        diagnostic=dict(format='magnet-rf-independent-nmr-diagnostic/1.0',created_at=utc(),
            scope='provisional_independent_postprocess_only',completed_result=False,new_FEM_solves=0,
            purpose='ROI units, complex phase, noise and native-readback verification',
            frequency_interpolation_verified=False,initial_frequency_count=len(circuit['samples']['frequencies_hz']),
            accepted_frequency_reports_at_start=len(reports),center_frequency_hz=f0,
            units=dict(geometry='mm input; m RF sample positions',weights='m^3',B0='T',B1='T/A_rms'),
            circuit=circuit,levels=levels,worker_equivalent_nmr=worker_equivalent,
            maximum_samples_nmr=max_samples,roi_full_volume_mm3=volume*1e9,
            B0_magnitude_range_T=[float(np.linalg.norm(b0,axis=1).min()),float(np.linalg.norm(b0,axis=1).max())],
            B1_magnitude_range_T_per_A=[float(np.linalg.norm(b1,axis=1).min()),float(np.linalg.norm(b1,axis=1).max())],
            protected_file_sha256=before,protected_files_unchanged=True,
            implementation_sha256={p.name:sha_file(p) for p in [Path(__file__).resolve(),
                Path(__file__).resolve().parents[1]/'magnet_gui/rf_circuit.py',
                Path(__file__).resolve().parents[1]/'magnet_gui/rf_nmr.py']},
            elapsed_s=time.monotonic()-started)
        path=run/'validation/independent_nmr_readback.json'
        write(path,diagnostic)
        print(json.dumps(dict(diagnostic=str(path),snr=worker_equivalent['snr_terminal_ideal_t0'],
                             roi_percent=worker_equivalent['excitation']['roi_percent'],
                             worker_stop_points=worker_equivalent['worker_stop_points'],
                             elapsed_s=diagnostic['elapsed_s'])),flush=True)
        return diagnostic
    finally:
        reader.close()


def replay_finished(run):
    """Audit the completed worker with saved reports only, without FEM imports."""
    from magnet_gui.rf_device_results import load
    run=Path(run).resolve()
    if read(run/'rf_status.json',{}).get('status')!='completed':
        raise ValueError('Wait for the managed worker to complete before final replay')
    actual=load(run)
    design,em,replayed,reports,calls=source_circuit(run,replay=True)
    path=run/'validation/independent_nmr_readback.json'
    diagnostic=read(path)
    def difference(left,right):
        if left is None or right is None:
            return None if left is right else {'mismatch':[left,right]}
        return dict(absolute=float(abs(left-right)),relative=float(abs(left-right)/max(abs(right),1e-30)))
    q={key:difference(replayed.get(key),actual['circuit'].get(key)) for key in ('Qcoil','Qinternal','Qloaded')}
    expected=diagnostic['worker_equivalent_nmr'];nmr=actual['nmr']
    nmr_differences=dict(snr=difference(expected['snr_terminal_ideal_t0'],nmr['snr_terminal_ideal_t0']),
        roi_percent=difference(expected['excitation']['roi_percent'],nmr['excitation']['roi_percent']),
        volume_mm3=difference(expected['excitation']['volume_mm3'],nmr['excitation']['volume_mm3']),
        signal_rms_V=difference(expected['signal']['terminal_rms_V'],nmr['signal']['terminal_rms_V']),
        noise_rms_V=difference(expected['noise']['terminal_rms_V'],nmr['noise']['terminal_rms_V']))
    audit=dict(created_at=utc(),new_FEM_solves=0,scope='saved_frequency_callback_only',
        result_id=actual['id'],result_sha256=sha_file(run/'output/rf_device/result.json'),
        available_saved_frequencies=[row[1]['frequency_hz'] for row in reports],callback_frequencies=calls,
        replayed_circuit=replayed,Q_differences=q,nmr_differences=nmr_differences,
        interpolation_verified_before=actual['circuit']['interpolation']['verified'],
        interpolation_verified_after=replayed['interpolation']['verified'],
        exact_f0_target_unchanged=(replayed['target']==diagnostic['circuit']['target']),
        accepted_sweep_sample_sets_match=(set(replayed['samples']['frequencies_hz'])==
                                           set(actual['circuit']['samples']['frequencies_hz'])),
        note='Worker record is immutable. Independent higher-sample quadrature can expose an early-stop limitation even when worker-reproduction differences are zero.')
    diagnostic['completed_worker_replay']=audit
    write(path,diagnostic)
    print(json.dumps({k:audit[k] for k in ('result_id','Q_differences','nmr_differences',
        'interpolation_verified_before','interpolation_verified_after','exact_f0_target_unchanged',
        'accepted_sweep_sample_sets_match')},ensure_ascii=False),flush=True)
    return audit


def refined_readback(run):
    from magnet_gui.rf_bias_reader import RfBiasReader
    from magnet_gui.rf_device_solver import load_device_state
    from magnet_gui.rf_nmr import evaluate_rf_roi_quadrature
    import ngsolve as ng
    ng.SetNumThreads(1)
    run=Path(run).resolve();started=time.monotonic()
    design,em,circuit,_,_=source_circuit(run)
    project=read(run/'rf_project.json')
    reader=RfBiasReader(run/'source_dc')
    try:
        state=load_device_state(run/'output/rf_device/native')
        center,_=_roi(project);bcenter=reader.evaluate_air(center[None,:])[0]
        evaluated=evaluate_rf_roi_quadrature(project,design,reader.evaluate_air,
            lambda points_m:state.sample(points_m)['B_T'],bcenter,circuit,em['losses_per_A2'],
            frequency_hz=em['frequency_hz'])
        path=run/'validation/independent_nmr_readback.json';diagnostic=read(path)
        after={name:sha_file(run/name) for name in diagnostic['protected_file_sha256']}
        if after!=diagnostic['protected_file_sha256']:
            raise ValueError('Protected original native/input files have changed')
        diagnostic['refined_roi_readback']=dict(created_at=utc(),new_FEM_solves=0,
            frequency_interpolation_verified=False,nmr=evaluated['nmr'],elapsed_s=time.monotonic()-started,
            implementation_sha256=sha_file(Path(__file__).resolve().parents[1]/'magnet_gui/rf_nmr.py'),
            protected_files_unchanged=True)
        write(path,diagnostic)
        n=evaluated['nmr']
        print(json.dumps(dict(policy=n['excitation']['quadrature_convergence'],
            roi_percent=n['excitation']['roi_percent'],volume_mm3=n['excitation']['volume_mm3'],
            snr=n['snr_terminal_ideal_t0'],signal_rms_V=n['signal']['terminal_rms_V'],
            elapsed_s=diagnostic['refined_roi_readback']['elapsed_s']),ensure_ascii=False),flush=True)
    finally:reader.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('run')
    parser.add_argument('--replay-finished',action='store_true')
    parser.add_argument('--refine-roi',action='store_true')
    args=parser.parse_args()
    (replay_finished if args.replay_finished else refined_readback if args.refine_roi else readback)(args.run)
