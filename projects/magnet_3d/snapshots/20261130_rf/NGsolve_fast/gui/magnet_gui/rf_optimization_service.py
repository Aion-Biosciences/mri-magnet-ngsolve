"""Managed RF optimization, strict resumptions, and data-only progress views."""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path
import re
import subprocess

from .jobs import control_lock, read
from .result_bundle import read_record, sha_file
from .rf_device_service import start_snapshot
from .rf_results import digest, encoded, validate_record

SUMMARY_PATH = 'output/rf_optimization/result.json'
CHECKPOINT_PATH = 'validation/rf_optimization_checkpoint.json'
MAX_JSON_BYTES = 16*1024**2


def _file(run, relative):
    run = Path(run).resolve()
    if not isinstance(relative, str) or Path(relative).is_absolute() or '..' in Path(relative).parts:
        raise ValueError('RF最適化の保存パスが不正です。')
    path = run/relative
    if path.is_symlink() or not path.resolve().is_relative_to(run) or not path.is_file():
        raise ValueError('RF最適化の保存ファイルが不足または不正です: '+relative)
    return path


def _json(run, relative):
    path = _file(run, relative)
    if path.stat().st_size > MAX_JSON_BYTES:
        raise ValueError('RF最適化のJSONが容量上限を超えています。')
    result = json.loads(path.read_text(encoding='utf-8'),
        parse_constant=lambda value: (_ for _ in ()).throw(ValueError('Nonfinite JSON: '+value)))
    if not isinstance(result, dict):
        raise ValueError('RF最適化の保存形式が不正です。')
    return result


def start(service, result_id, design):
    from .rf_optimization import validate_optimization
    payload = service.preview(result_id, design)
    spec = validate_optimization(payload['project'], payload['design'])
    ready = payload['execution_readiness']
    if not ready['ready'] or payload['geometry']['validation']['status'] != 'passed':
        issues = ' / '.join(row['message'] for row in ready.get('issues', []))
        raise ValueError('RF最適化の初期条件・配置を確認してください: '+issues)
    saved = service.save(result_id, spec['design'])
    package = service.export(result_id, saved['design_id'])
    mounted = service.repository.bundles.mount(package['id'])
    base = read_record(service.repository.bundles.find(package['id']))
    return start_snapshot(service, saved, mounted, base, action='optimize_device', optimization_request=spec)


def _verify_snapshot(service, run):
    manifests = {}
    for name in ('rf_input_manifest.json', 'rf_runtime_manifest.json'):
        manifest = _json(run, 'validation/'+name)
        if not manifest:
            raise ValueError('RF最適化の入力・実装目録がありません。')
        for relative, expected in manifest.items():
            if not isinstance(expected, str) or not re.fullmatch('[0-9a-f]{64}', expected):
                raise ValueError('RF最適化の保存ハッシュが不正です。')
            if sha_file(_file(run, relative)) != expected:
                raise ValueError('RF最適化の固定入力が変更されています: '+relative)
        manifests[name] = manifest
    current = {'gui/magnet_gui/'+path.name:sha_file(path)
               for path in sorted((service.root/'gui/magnet_gui').glob('*.py'))}
    if current != manifests['rf_runtime_manifest.json']:
        raise ValueError('RF実装が保存時から変更されています。同じ計算としての再開はできません。新しい最適化として開始してください。')
    return manifests


def _verify_environment(service, run, design):
    """Compare metadata in the selected interpreter without importing a solver."""
    import os
    from .rf_resources import resource_settings, worker_environment, worker_python
    saved = _json(run, 'validation/rf_worker_runtime.json')
    limits = resource_settings(design)
    env = worker_environment(os.environ, service.root, limits, run=run)
    python = worker_python(service.root, 'optimize_device', env)
    script = ('import json,sys;sys.path.insert(0,sys.argv[1]);'
              'from magnet_gui.rf_runtime_worker import runtime_record;'
              'from magnet_gui.jobs import read;'
              'print(json.dumps(runtime_record(read(sys.argv[2])["design"]),allow_nan=False))')
    try:
        probe = subprocess.run([python,'-B','-c',script,str(service.root/'gui'),str(run/'rf_design.json')],
            env=env,capture_output=True,text=True,encoding='utf-8',timeout=55,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        current = json.loads(probe.stdout) if probe.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        raise ValueError('RF再開環境の確認に失敗しました: '+str(error)) from error
    keys = ('python_executable','python_version','packages','requested_backend',
            'requested_linear_backend','environment','resource_limits','requested_gpu_runtime')
    if not isinstance(current, dict) or any(current.get(key) != saved.get(key) for key in keys):
        raise ValueError('RFのPython・ライブラリ・実行条件が保存時と異なります。同じ計算としての再開はできません。')
    if design['numerics']['backend']=='gpu' or design['numerics']['linear_backend']=='cudss':
        if saved.get('requested_gpu_runtime',{}).get('available') is not True:
            raise ValueError('元のWSL/CUDA実行環境の同一性を確認できないため、GPU最適化は再開できません。新規計算として開始してください。')


def remaining_wall_seconds(run, design):
    """A restart consumes the original total budget; it never grants extra time."""
    maximum = float(design['optimization']['max_seconds'])
    request = _json(run, 'config/rf_optimization_request.json')
    elapsed = 0.
    if request.get('resume_directory'):
        if request['resume_directory'] != 'resume_source':
            raise ValueError('RF最適化の再開ディレクトリが不正です。')
        checkpoint = _json(run, 'resume_source/'+CHECKPOINT_PATH)
        budget = checkpoint.get('budget', {})
        elapsed = budget.get('elapsed_s')
        if (isinstance(elapsed,bool) or not isinstance(elapsed,(int,float)) or not math.isfinite(elapsed) or
                elapsed < 0 or budget.get('max_seconds') != maximum or
                budget.get('max_evaluations') != design['optimization']['max_evaluations']):
            raise ValueError('RF最適化の再開予算が固定条件と一致しません。')
        charged = request.get('resume_elapsed_s', elapsed)
        if (isinstance(charged,bool) or not isinstance(charged,(int,float)) or
                not math.isfinite(charged) or charged < elapsed):
            raise ValueError('RF最適化の実測消費時間が不正です。')
        elapsed = charged
    remaining = maximum-elapsed
    if not math.isfinite(remaining) or remaining <= 0:
        raise ValueError('RF最適化の総実行時間の予算を使い切っています。')
    return remaining


def consumed_wall_seconds(run, checkpoint):
    """Charge work killed inside a native call after the latest checkpoint.

    Worker checkpoints track cooperative boundaries. The independent host
    watchdog supplies monotonic elapsed time even if native code never returns.
    The prior resume charge is added exactly once per managed run.
    """
    total = checkpoint.get('budget', {}).get('elapsed_s', 0.)
    request = _json(run, 'config/rf_optimization_request.json')
    carry = request.get('resume_elapsed_s', 0.)
    if request.get('resume_directory') and 'resume_elapsed_s' not in request:
        carry = _json(run, 'resume_source/'+CHECKPOINT_PATH).get('budget',{}).get('elapsed_s',0.)
    host = read(Path(run)/'rf_host.json', {})
    telemetry = read(Path(run)/'rf_resources.json', {})
    elapsed = max(host.get('elapsed_wall_seconds') or 0., telemetry.get('elapsed_s') or 0.)
    for value in (total, carry, elapsed):
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value < 0:
            raise ValueError('RF最適化の実測消費時間が不正です。')
    return max(total, carry+elapsed)


def resume(service, job_id):
    from .rf_jobs import reconcile_lease
    from .rf_optimization import validate_optimization, validate_resume
    from .rf_optimization_worker import validate_resume_files
    old = service.jobs._run(job_id)
    job = service.jobs.get(job_id)
    if job.get('action') != 'optimize_device' or job.get('status') not in ('cancelled','failed','interrupted'):
        raise ValueError('停止したRF最適化のジョブを指定してください。完了済みの計算は再開しません。')
    with control_lock(service.root):
        if not reconcile_lease(service.root, job_id):
            raise ValueError('元のRF計算プロセスの停止をまだ確認できません。計算ロックを保持しています。')
    manifests = _verify_snapshot(service, old)
    record = validate_record(_json(old, 'rf_design.json'))
    project, design = _json(old, 'rf_project.json'), record['design']
    checkpoint = _json(old, CHECKPOINT_PATH)
    validate_resume(project, design, checkpoint, manifests['rf_runtime_manifest.json'])
    validate_resume_files(old, checkpoint)
    _verify_environment(service, old, design)
    spec = validate_optimization(project, design)
    budget = checkpoint['budget']
    consumed = consumed_wall_seconds(old, checkpoint)
    if consumed >= budget['max_seconds'] or budget['evaluations'] >= budget['max_evaluations']:
        raise ValueError('RF最適化の総計算予算を使い切っています。新しい予算での計算は新規最適化として開始してください。')
    spec.update(resume_directory='resume_source', parent_job_id=job_id, resume_elapsed_s=consumed)
    saved = dict(record=record,project=project,design=design,source_dc=record['source_dc'],design_id=record['id'])
    base = _json(old, 'source_dc/bundle_record.json')
    paths = ['rf_design.json','rf_project.json',CHECKPOINT_PATH,
             'validation/rf_input_manifest.json','validation/rf_runtime_manifest.json',
             'validation/rf_worker_runtime.json']
    paths += [path.relative_to(old).as_posix() for path in sorted((old/'optimization_work').rglob('*')) if path.is_file()]
    inputs = {'resume_source/'+name:dict(source=str(_file(old,name)),sha256=sha_file(_file(old,name))) for name in paths}
    return start_snapshot(service, saved, old/'source_dc', base, action='optimize_device',
                          optimization_request=spec,resume_inputs=inputs)


def report(service, identifier):
    if isinstance(identifier,str) and identifier.startswith('bundle_'):
        value = service.device_report(identifier)
        summary = value.get('optimization')
        if not isinstance(summary,dict):
            raise ValueError('この結果はRF最適化の計算結果ではありません。')
        return {**copy.deepcopy(summary), 'identifier':identifier, 'job_id':value.get('job_id'),
                'result_id':value['id'], 'resume_available':False, 'provisional':False}
    run = service.jobs._run(identifier)
    job = service.jobs.get(identifier)
    if job.get('action') != 'optimize_device':
        raise ValueError('RF最適化のジョブを指定してください。')
    if (run/SUMMARY_PATH).exists():
        summary = _json(run,SUMMARY_PATH)
        if (job['status'] != 'completed' or 'digest' in summary) and summary.get('digest') != digest({k:v for k,v in summary.items() if k!='digest'}):
            raise ValueError('RF最適化の進捗ハッシュが一致しません。')
    else:
        summary = dict(status=job['status'],baseline=None,best=None,history=[],validated_final=False,
                       elapsed_s=job['elapsed_s'],evaluations=0,resume_available=False,termination_reason=None)
    completed = job['status'] == 'completed'
    if completed:
        from .rf_device_results import load
        value = load(run)
        if value.get('optimization') != summary:
            raise ValueError('最適化の比較結果と保存RF場が一致しません。')
    result = {**copy.deepcopy(summary), 'identifier':identifier, 'job_id':identifier,
              'job_status':job['status'], 'result_id':job.get('result_id'), 'provisional':not completed,
              'resources':job.get('resources'), 'numerical_progress':job.get('numerical_progress'),
              'archive':job.get('archive'), 'archive_error':job.get('archive_error')}
    result['resume_available'] = (summary.get('resume_available') is True and
                                  job['status'] in ('cancelled','failed','interrupted') and
                                  (run/CHECKPOINT_PATH).is_file())
    if result['resume_available']:
        checkpoint = _json(run,CHECKPOINT_PATH)
        result['resume_available'] = consumed_wall_seconds(run,checkpoint) < checkpoint.get('budget',{}).get('max_seconds',0.)
    if not completed:
        result['validated_final'] = False
    return result
