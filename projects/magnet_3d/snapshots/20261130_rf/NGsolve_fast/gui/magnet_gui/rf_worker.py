"""Chapter-one RF preparation worker. It cannot invoke any FEM solver."""
from __future__ import annotations

import sys
from pathlib import Path
import threading
import time

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from magnet_gui.jobs import read, write
from magnet_gui.rf_jobs import process_identity
from magnet_gui.rf_results import capabilities, digest, read_record, utc
from magnet_gui.result_bundle import sha_file


def prepare_run(run):
    run = Path(run).resolve()
    started = time.monotonic()
    stop_beat = threading.Event()
    write(run/'rf_worker_identity.json', process_identity())

    def heartbeat():
        while not stop_beat.is_set():
            write(run/'heartbeat.json', dict(utc=utc(), kind='liveness_only', new_FEM_solves=0))
            stop_beat.wait(.5)

    beat = threading.Thread(target=heartbeat, daemon=True)
    beat.start()

    def check_stop():
        if (run/'STOP').exists():
            raise InterruptedError('RFジョブの準備を中止しました。')

    def stage(name, message):
        check_stop()
        write(run/'rf_status.json', dict(status='preparing', stage=name, message=message,
                                       updated_at=utc(), result_id=None, new_FEM_solves=0))

    try:
        stage('verify_snapshot', '保存した条件・実装のハッシュを確認しています。')
        manifest = read(run/'validation/rf_runtime_manifest.json', {})
        inputs = read(run/'validation/rf_input_manifest.json', {})
        if set(inputs) != {'rf_design.json', 'rf_project.json', 'config/rf_request.json'} or not manifest:
            raise ValueError('RF準備の入力・実装目録が不足しています。')
        for relative, expected in {**manifest, **inputs}.items():
            path = (run/relative).resolve()
            if not path.is_relative_to(run) or not path.is_file() or sha_file(path) != expected:
                raise ValueError('RF準備の実装スナップショットが変更されています。')
        request = read(run/'config/rf_request.json', {})
        if request.get('action') != 'prepare_only' or request.get('mode') not in ('rf_single', 'rf_sweep', 'rf_optimize'):
            raise ValueError('このworkerはRF条件の準備専用です。')
        record = read_record(run/'rf_design.json', request.get('source_dc'))
        job = read(run/'rf_job.json', {})
        if record['id'] != request.get('design_id') or digest(record['design']) != job.get('input_hash'):
            raise ValueError('RFジョブと固定した設計条件が一致しません。')
        project = read(run/'rf_project.json')
        stage('geometry', '配線・層構成・クリアランスを検査しています。')
        from magnet_gui.rf_evaluation import evaluate_rf_design
        evaluation = evaluate_rf_design(project, record['design'], mode=request['mode'])
        geometry = evaluation['geometry']
        if geometry.get('validation', {}).get('status') != 'passed':
            raise ValueError('RF形状が幾何条件を満たしていません。')
        write(run/'validation/rf_geometry.json', geometry.get('validation', {}))
        stage('store_preparation', '後続のRF求解へ渡す入力を保存しています。')
        write(run/'output/rf_geometry.json', geometry)
        write(run/'output/rf_evaluation.json', evaluation)
        report = dict(format='magnet-rf-preparation/1.0', status='prepared',
                      source_dc=request['source_dc'], design_id=record['id'], mode=request['mode'],
                      input_hash=digest(record['design']), geometry=geometry.get('summary', {}),
                      cache_keys=evaluation['cache_keys'], model_version=evaluation['model_version'],
                      implementation_digest=evaluation['implementation_digest'],
                      capabilities=capabilities(), new_FEM_solves=0,
                      stages=dict(mesh='not_run', dc_bias='not_run', rf_solve='not_run',
                                  circuit='not_run', nmr='not_run'),
                      numerical_verification='not_run', measurement_verification='not_verified',
                      results=dict(Qcoil=None, Qinternal=None, Qloaded=None, snr=None),
                      elapsed_s=time.monotonic()-started)
        check_stop()
        write(run/'output/rf_preparation.json', report)
        write(run/'rf_status.json', dict(status='prepared', stage='prepared',
            message='RF条件の準備が完了しました。RF求解・最適化・Q計算は未実施です。',
            updated_at=utc(), finished_at=utc(), result_id=None, preparation_available=True,
            new_FEM_solves=0, error=None))
        return 0
    except InterruptedError as exc:
        write(run/'rf_status.json', dict(status='cancelled', stage='cancelled', message=str(exc),
            updated_at=utc(), finished_at=utc(), result_id=None, new_FEM_solves=0, error=None))
        return 0
    except Exception as exc:
        write(run/'rf_status.json', dict(status='failed', stage='preparation_failed', message='RF条件の準備に失敗しました。',
            error=str(exc), updated_at=utc(), finished_at=utc(), result_id=None, new_FEM_solves=0))
        return 1
    finally:
        stop_beat.set()
        beat.join(timeout=2)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('usage: rf_worker.py <prepared-run>')
    raise SystemExit(prepare_run(sys.argv[1]))
