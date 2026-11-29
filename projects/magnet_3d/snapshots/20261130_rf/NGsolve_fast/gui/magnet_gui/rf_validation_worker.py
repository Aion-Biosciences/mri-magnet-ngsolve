"""Snapshot-only CPU reference benchmarks, distinct from user-coil RF jobs."""
from __future__ import annotations

import sys
from pathlib import Path
import threading
import time

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from magnet_gui.jobs import read, write
from magnet_gui.rf_jobs import process_identity
from magnet_gui.rf_results import utc
from magnet_gui.result_bundle import sha_file
from magnet_gui.rf_validation import FORMAT, SUITES


def run_validation_job(run):
    run = Path(run).resolve()
    started = time.monotonic()
    stopped = threading.Event()
    write(run/'rf_worker_identity.json', process_identity())

    def beat():
        while not stopped.is_set():
            write(run/'heartbeat.json', dict(utc=utc(), kind='liveness_only'))
            stopped.wait(1.)

    thread = threading.Thread(target=beat, daemon=True)
    thread.start()

    def cancel():
        if (run/'STOP').exists():
            raise InterruptedError('RF検証を処理境界で中止しました。')
        if time.monotonic()-started > 1800:
            raise TimeoutError('RF検証の時間上限30分に達しました。')

    def progress(value):
        cancel()
        if not isinstance(value, dict):
            raise ValueError('RF検証の進捗はデータ形式で通知してください。')
        write(run/'rf_status.json', dict(status='running', stage=value.get('stage', 'validation'),
            message=value.get('message', 'CPU基準モデルを検証しています。'), updated_at=utc(),
            numerical_progress={k:value.get(k) for k in
                ('case_id', 'linear_residual', 'power_balance', 'completed_cases', 'total_cases', 'new_FEM_solves')},
            result_id=None, report_available=False))

    try:
        cancel()
        runtime = read(run/'validation/rf_runtime_manifest.json', {})
        inputs = read(run/'validation/rf_input_manifest.json', {})
        if set(inputs) != {'config/rf_validation_request.json'} or not runtime:
            raise ValueError('RF検証の入力・実装目録が不足しています。')
        for relative, expected in {**runtime, **inputs}.items():
            path = (run/relative).resolve()
            if not path.is_relative_to(run) or not path.is_file() or path.is_symlink() or sha_file(path) != expected:
                raise ValueError('RF検証スナップショットが変更されています: '+relative)
        request = read(run/'config/rf_validation_request.json', {})
        if request.get('suite') not in SUITES or request.get('action') != 'validate_reference':
            raise ValueError('RF基準検証の要求が不正です。')
        progress(dict(stage='validation', message='CPU複素RFの小規模基準検証を開始します。'))
        from magnet_gui.rf_benchmarks import run_validation
        report = run_validation(run/'output/benchmarks', suite=request['suite'], progress=progress, cancel=cancel)
        cancel()
        if report.get('format') != FORMAT or report.get('status') not in ('passed', 'failed', 'incomplete'):
            raise ValueError('RF基準検証の戻り値が不正です。')
        report.update(job_id=run.name, elapsed_s=time.monotonic()-started,
                      scope='reference_models_only', user_coil_result=False,
                      input_sha256=inputs['config/rf_validation_request.json'],
                      runtime_manifest=runtime)
        path = run/'output/rf_validation.json'
        write(path, report)
        passed = report['status'] == 'passed'
        write(run/'rf_status.json', dict(status='completed' if passed else 'failed', stage='validation_finished',
            message='CPU基準検証が完了しました。' if passed else 'CPU基準検証に未達・未完了の項目があります。',
            updated_at=utc(), finished_at=utc(), result_id=None, report_available=True,
            report_sha256=sha_file(path), numerical_progress=report.get('summary', {}),
            error=None if passed else 'レポートの検証項目を確認してください。'))
        return 0 if passed else 1
    except InterruptedError as exc:
        write(run/'rf_status.json', dict(status='cancelled', stage='cancelled', message=str(exc),
            updated_at=utc(), finished_at=utc(), report_available=False, result_id=None))
        return 0
    except Exception as exc:
        write(run/'rf_status.json', dict(status='failed', stage='validation_failed', message='RF基準検証を完了できませんでした。',
            error=str(exc), updated_at=utc(), finished_at=utc(), report_available=False, result_id=None))
        return 1
    finally:
        stopped.set()
        thread.join(timeout=2)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('usage: rf_validation_worker.py <prepared-run>')
    raise SystemExit(run_validation_job(sys.argv[1]))
