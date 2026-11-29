"""Re-evaluate circuit/NMR from accepted RF fields into a NEW portable result.

No mesh generation or FEM solve. The original result and its native fields are
immutable inputs. Missing frequency samples are an error, never a hidden solve.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import shutil
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'gui'))
for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[key] = '1'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job')
    args = parser.parse_args()
    import numpy as np
    import ngsolve as ng
    ng.SetNumThreads(1)
    from magnet_gui.jobs import read, write, control_lock
    from magnet_gui.repository import Repository
    from magnet_gui.rf_service import RfService
    from magnet_gui.rf_device_results import load, seal, RESULT_PATH
    from magnet_gui.rf_device_service import publish_result
    from magnet_gui.rf_device_solver import load_device_state
    from magnet_gui.rf_bias_reader import RfBiasReader
    from magnet_gui.rf_circuit import evaluate_circuit
    from magnet_gui.rf_nmr import evaluate_rf_roi_quadrature
    from magnet_gui.rf_results import utc
    from magnet_gui.result_bundle import sha_file
    source = (ROOT/'runs'/args.job).resolve()
    if source.parent != (ROOT/'runs').resolve():
        raise ValueError('Expected a local completed RF run ID')
    if read(source/'rf_status.json', {}).get('status') != 'completed':
        raise ValueError('Only a completed accepted RF result can be reprocessed')
    original = load(source)
    original_hash = sha_file(source/RESULT_PATH)
    record = read(source/'rf_design.json')
    project = read(source/'rf_project.json')
    service = RfService(ROOT, Repository(ROOT))
    name = 'rf_'+datetime.now(timezone(timedelta(hours=9))).strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8]
    payload = dict(record=record, project=project, source_dc=original['source_dc'],
                   design_id=original['design_id'], design=original['design'])
    manager = service.jobs
    run = None
    reader = None
    started = time.monotonic()
    with manager.lock, control_lock(ROOT):
        manager._acquire(name)
        try:
            run = manager._prepare(name, payload, 'rf_single')
        except BaseException:
            lease = ROOT/'gui/solver.active'
            if lease.is_file() and lease.read_text(encoding='utf-8').strip() == name:
                lease.unlink()
            raise
    try:
        job = read(run/'rf_job.json')
        job.update(action='solve_device', evaluation_kind='postprocess_saved_fields',
                   backend='cpu', user_coil_result=True, new_FEM_solves=0,
                   message='保存RF場から回路・ROI積分を再評価しています。FEM求解は行いません。')
        write(run/'rf_job.json', job)
        shutil.copy2(Path(__file__), run/'validation/reprocess_driver.py')
        runtime = read(run/'validation/rf_runtime_manifest.json')
        runtime['validation/reprocess_driver.py'] = sha_file(run/'validation/reprocess_driver.py')
        write(run/'validation/rf_runtime_manifest.json', runtime)
        write(run/'config/rf_request.json', dict(action='postprocess_saved_fields', source_job=args.job,
              source_report_sha256=original_hash, new_FEM_solves=0, threads=1, BLAS_threads=1))
        shutil.copytree(source/'source_dc', run/'source_dc')
        directory = run/'output/rf_device'
        shutil.copytree(source/'output/rf_device', directory)
        # The new result is written only after all re-evaluation checks pass.
        (run/RESULT_PATH).unlink()
        origin = dict(job_id=args.job, result_id=original['id'], report_sha256=original_hash,
                      field_runtime_manifest=original['runtime_manifest'],
                      native_files={k:v for k,v in original['files'].items() if '/native/' in k},
                      frequencies_hz=[r['frequency_hz'] for r in original['frequency_reports']],
                      reused_FEM_solves=original.get('field_origin', {}).get('reused_FEM_solves', original['new_FEM_solves']),
                      new_FEM_solves=0)
        write(directory/'field_origin.json', origin)
        inputs = {p.relative_to(run).as_posix():sha_file(p) for p in (run/'source_dc').rglob('*') if p.is_file()}
        inputs.update({p.relative_to(run).as_posix():sha_file(p) for p in (directory/'native').rglob('*') if p.is_file()})
        for relative in ('rf_design.json', 'rf_project.json', 'config/rf_request.json', 'output/rf_device/field_origin.json'):
            inputs[relative] = sha_file(run/relative)
        write(run/'validation/rf_input_manifest.json', inputs)

        def progress(stage):
            if (run/'STOP').exists():
                raise InterruptedError('RF後処理を中止しました。')
            write(run/'heartbeat.json', dict(utc=utc(), kind='liveness_only'))
            write(run/'rf_status.json', dict(status='running', stage=stage, updated_at=utc(),
                  message='保存RF場から回路・ROI積分を再評価しています。新しいFEM求解は0回です。',
                  new_FEM_solves=0, report_available=False, result_id=None))

        progress('circuit')
        em = original['em']
        f0 = em['frequency_hz']
        design = original['design']
        reports = {r['frequency_hz']:r for r in original['frequency_reports']}

        def accepted(f):
            if float(f) not in reports:
                raise ValueError(f'Reprocessing requires an unsaved frequency {f:g} Hz; no FEM was launched')
            return reports[float(f)]

        def impedance(f):
            value = accepted(f)['impedance_ohm']
            return complex(value['real'], value['imag']) if isinstance(value, dict) else complex(*value)

        def capacitance(f):
            return accepted(f)['parasitic']['capacitance_F']

        initial = design['numerics']['frequencies_hz'] or [f0*.75, f0, f0*1.25]
        initial = sorted(set(initial+design['storage']['full_field_frequencies_hz']+[f0]))
        circuit = evaluate_circuit(initial, [impedance(f) for f in initial], design,
                    target_frequency_hz=f0, parasitic_capacitance_F=capacitance(f0),
                    capacitances_F=[capacitance(f) for f in initial], evaluate_capacitance=capacitance,
                    dielectric_loss_tangent=em['parasitic'].get('loss_tangent', 0.),
                    dielectric_temperature_K=em['parasitic'].get('temperature_K', 298.15),
                    evaluate_impedance=impedance, max_refinement_evaluations=8)
        if set(circuit['samples']['frequencies_hz']) != set(reports):
            raise ValueError('Circuit replay did not use exactly the saved frequency set')
        progress('nmr')
        reader = RfBiasReader(run/'source_dc')
        state = load_device_state(directory/'native')
        center_B = reader.evaluate_air(np.asarray(project['roi']['center_mm'])[None, :])[0]
        values = evaluate_rf_roi_quadrature(project, design, reader.evaluate_air,
                    lambda points:state.sample(points)['B_T'], center_B, circuit,
                    em['losses_per_A2'], frequency_hz=f0, cancel=lambda:progress('nmr'))
        np.savez_compressed(directory/'roi_samples.npz', **{k:v for k,v in values.items() if k != 'nmr'})
        result = copy.deepcopy(original)
        result.update(job_id=name, created_at=utc(), circuit=circuit, nmr=values['nmr'],
                      evaluation_kind='postprocess_saved_fields', field_origin=origin,
                      postprocessing_runtime_manifest=read(run/'validation/rf_runtime_manifest.json'),
                      input_manifest=inputs, new_FEM_solves=0, elapsed_s=time.monotonic()-started)
        result['files'] = {p.relative_to(run).as_posix():dict(bytes=p.stat().st_size, sha256=sha_file(p))
                           for p in sorted(directory.rglob('*')) if p.is_file()}
        result = seal(result)
        write(run/RESULT_PATH, result)
        if sha_file(source/RESULT_PATH) != original_hash or load(source) != original:
            raise AssertionError('Original RF result changed')
        archive = publish_result(service, run)
        write(run/'rf_status.json', dict(status='completed', stage='rf_solved', updated_at=utc(), finished_at=utc(),
              message='保存RF場の回路・ROI積分を再評価し、別の結果一式として保存しました。FEM求解0回。',
              result_id=result['id'], report_available=True, archive=archive, new_FEM_solves=0,
              numerical_progress=dict(linear_residual=em['true_relative_residual'], power_balance=em['power_balance_relative'],
                                      frequency_hz=f0, accepted_frequency_count=len(reports), new_FEM_solves=0)))
        evidence = dict(job=name, original_job=args.job, archive=archive, original_unchanged=True,
                        new_FEM_solves=0, nmr=result['nmr'], circuit=result['circuit'],
                        elapsed_seconds=time.monotonic()-started)
        write(run/'validation/reprocessing.json', evidence)
        print(__import__('json').dumps(dict(job=name, original_job=args.job, archive=archive,
              original_unchanged=True, new_FEM_solves=0, Qinternal=circuit['Qinternal'],
              snr=result['nmr']['snr_terminal_ideal_t0'], roi_percent=result['nmr']['excitation']['roi_percent'],
              quadrature=result['nmr']['excitation']['quadrature_convergence'],
              elapsed_seconds=evidence['elapsed_seconds']), ensure_ascii=False), flush=True)
    except BaseException as error:
        if run is not None:
            write(run/'rf_status.json', dict(status='cancelled' if isinstance(error, InterruptedError) else 'failed',
                  stage='postprocessing_failed', error=str(error), updated_at=utc(), finished_at=utc(),
                  result_id=None, report_available=False, new_FEM_solves=0))
        raise
    finally:
        if reader is not None:
            reader.close()
        manager._release(name)


if __name__ == '__main__':
    main()
