"""Isolated RF optimization worker with immutable inputs and portable best fields."""
from __future__ import annotations

import copy
import math
import os
from pathlib import Path
import shutil
import sys
import threading
import time
import traceback

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from magnet_gui.jobs import read, write
from magnet_gui.result_bundle import sha_file
from magnet_gui.rf_results import digest, make_record, utc, validate_record
from magnet_gui.rf_jobs import process_identity
from magnet_gui.rf_optimization import (OptimizationSession, CandidateEvaluationTimeout,
    accepted_metrics, validate_optimization, validate_resume)

CHECKPOINT = 'validation/rf_optimization_checkpoint.json'
SUMMARY = 'output/rf_optimization/result.json'


def _contained(directory, relative):
    path = directory/relative
    if (not isinstance(relative, str) or Path(relative).is_absolute() or '..' in Path(relative).parts
            or not path.resolve().is_relative_to(directory) or path.is_symlink()):
        raise ValueError('RF最適化の保存パスが不正です。')
    return path


def validate_resume_files(directory, checkpoint):
    """Recheck every accepted cached field, not just its JSON score."""
    from magnet_gui.rf_device_results import load
    directory = Path(directory).resolve()
    for key, item in checkpoint.get('cache', {}).items():
        if item.get('key') != key:
            raise ValueError('RF候補キャッシュのキーが一致しません。')
        if item.get('status') != 'accepted':
            continue
        relative = item.get('directory')
        if not isinstance(relative, str) or not relative.startswith('optimization_work/eval_'):
            raise ValueError('RF候補の保存先が不正です。')
        candidate = _contained(directory, relative)
        report = load(candidate)
        if report['id'] != item.get('report_id') or report['design'] != item.get('design'):
            raise ValueError('RF候補キャッシュと保存場が一致しません。')
        if accepted_metrics(report, item['design']) != item.get('metrics'):
            raise ValueError('RF候補キャッシュの評価値が保存場と一致しません。')
    return True


def _verify_manifests(run):
    manifests = [read(run/'validation'/name, {}) for name in ('rf_runtime_manifest.json', 'rf_input_manifest.json')]
    if not all(isinstance(m, dict) and m for m in manifests):
        raise ValueError('RFジョブの入力・実装目録がありません。')
    for manifest in manifests:
        for relative, expected in manifest.items():
            path = _contained(run, relative)
            if not path.is_file() or sha_file(path) != expected:
                raise ValueError('RFスナップショットが変更されています: '+relative)
    return manifests


def _copy_immutable_tree(source, target):
    """Owned read-only inputs may share disk blocks; no caller writes them."""
    source, target = Path(source).resolve(), Path(target)
    target.mkdir(parents=True, exist_ok=False)
    for path in sorted(source.rglob('*')):
        if path.is_symlink() or not path.resolve().is_relative_to(source):
            raise ValueError('RF入力にシンボリックリンクを含められません。')
        destination = target/path.relative_to(source)
        if path.is_dir():
            destination.mkdir(exist_ok=True)
        elif path.is_file():
            destination.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(path, destination)
            except OSError:
                shutil.copy2(path, destination)


def _copy_output(source, destination):
    destination.mkdir(parents=True, exist_ok=True)
    for path in sorted(source.rglob('*')):
        if path.is_symlink() or not path.resolve().is_relative_to(source.resolve()):
            raise ValueError('RF場の保存先が不正です。')
        if path.is_file():
            target = destination/path.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)


def promote_best(run, checkpoint, summary):
    """Preserve accepted best even on cancellation; completed != certified mesh."""
    from magnet_gui.rf_device_results import load, seal
    best = summary.get('selected_final') or summary.get('best')
    if not best:
        return None
    candidate = _contained(run, best['directory'])
    value = load(candidate)
    target = run/'output/rf_device'
    # This worker publishes once on exit. Existing portable data cannot silently
    # survive and become unregistered files during a replay.
    if target.exists() and any(target.iterdir()):
        raise ValueError('最良結果の昇格先が空ではありません。別の実行を用意してください。')
    _copy_output(candidate/'output/rf_device', target)
    archive = target/'optimization'; archive.mkdir(exist_ok=True)
    write(archive/'history.json', summary)
    write(archive/'initial_design.json', checkpoint['initial_design'])
    entries = {'baseline':checkpoint.get('baseline_key'), 'best':checkpoint.get('best_key'),
               'baseline_refined':checkpoint.get('refinement', {}).get('baseline_key'),
               'best_refined':checkpoint.get('refinement', {}).get('best_key')}
    stored = {}
    for label, key in entries.items():
        item = checkpoint['cache'].get(key)
        if item and item.get('status') == 'accepted':
            source = _contained(run, item['directory'])/'output/rf_device'
            _copy_output(source, archive/label)
            stored[label] = 'output/rf_device/optimization/'+label
    value['job_id'] = run.name
    value['created_at'] = utc()
    value['optimization'] = copy.deepcopy(summary)
    value['optimization_storage'] = stored
    value['evaluation_kind'] = 'rf_coil_snr_optimization'
    value['verification']['mesh'] = 'initial_and_best_independent_refinement_verified' if summary['validated_final'] else 'optimization_completed_numerical_accuracy_unverified' if summary['status']=='completed' else 'partial_optimization_not_certified'
    value['execution_provenance'] = read(run/'validation/rf_worker_runtime.json', {})
    value['runtime_manifest'] = read(run/'validation/rf_runtime_manifest.json', {})
    value['input_manifest'] = read(run/'validation/rf_input_manifest.json', {})
    value['elapsed_s'] = summary['elapsed_s']
    value['optimization_new_FEM_solves'] = sum(row.get('new_FEM_solves', 0) for row in summary['history'])
    value['files'] = {p.relative_to(run).as_posix():dict(bytes=p.stat().st_size, sha256=sha_file(p))
                     for p in sorted(target.rglob('*')) if p.is_file() and p != target/'result.json'}
    value = seal(value)
    write(target/'result.json', value)
    load(run)
    return value


def run_optimization_job(run):
    from magnet_gui.rf_device_worker import evaluate_pipeline
    from magnet_gui.rf_geometry import build_geometry
    run = Path(run).resolve()
    started = time.monotonic(); stopped = threading.Event()
    write(run/'rf_worker_identity.json', process_identity())
    def beat():
        while not stopped.is_set():
            write(run/'heartbeat.json', dict(utc=utc(), kind='liveness_only'))
            stopped.wait(1.)
    thread = threading.Thread(target=beat, daemon=True); thread.start()
    session = None; result = None
    try:
        runtime, inputs = _verify_manifests(run)
        request = read(run/'config/rf_request.json', {})
        if request.get('action') != 'optimize_device' or request.get('source_directory') != 'source_dc':
            raise ValueError('RF最適化の実行要求が不正です。')
        project = read(run/'rf_project.json', {})
        design = validate_record(read(run/'rf_design.json', {}))['design']
        spec = validate_optimization(project, design)
        requested_spec = read(run/'config/rf_optimization_request.json', {})
        if {k:v for k,v in requested_spec.items() if k not in ('resume_directory', 'parent_job_id', 'resume_elapsed_s')} != spec:
            raise ValueError('RF最適化の検証済み要求と条件が一致しません。')
        checkpoint = None
        if requested_spec.get('resume_directory'):
            if requested_spec['resume_directory'] != 'resume_source':
                raise ValueError('RF再開スナップショットの保存先が不正です。')
            source = run/'resume_source'
            checkpoint = validate_resume(project, design, read(source/CHECKPOINT, {}), runtime)
            validate_resume_files(source, checkpoint)
            carry = requested_spec.get('resume_elapsed_s', checkpoint['budget']['elapsed_s'])
            if (isinstance(carry, bool) or not isinstance(carry, (int,float)) or not math.isfinite(carry)
                    or carry < checkpoint['budget']['elapsed_s']):
                raise ValueError('RF最適化の再開時の消費時間は有限で、保存値以上である必要があります。')
            checkpoint['budget']['elapsed_s'] = carry
            checkpoint['digest'] = digest({k:v for k,v in checkpoint.items() if k != 'digest'})
            if (source/'optimization_work').is_dir():
                shutil.copytree(source/'optimization_work', run/'optimization_work')
            else:
                # Cancellation before the first candidate is a valid resume.
                # Accepted cached fields were already required by load above.
                (run/'optimization_work').mkdir()
        (run/'output/rf_optimization').mkdir(parents=True, exist_ok=True)
        def cancel():
            if (run/'STOP').exists():
                raise InterruptedError('RF最適化を中止しました。受理済みの最良結果は保持します。')
            if session is not None and session._time() >= spec['max_seconds']:
                raise TimeoutError('RF最適化の合計時間上限に達しました。')
        def persist(state, summary):
            write(run/CHECKPOINT, state)
            write(run/SUMMARY, summary)
        def evaluate(candidate_design, phase, index):
            candidate = run/'optimization_work'/f'eval_{index:05d}'
            candidate.mkdir(parents=True, exist_ok=False)
            (candidate/'validation').mkdir()
            geometry = build_geometry(project, candidate_design)
            write(candidate/'rf_design.json', make_record(candidate_design, geometry))
            shutil.copy2(run/'rf_project.json', candidate/'rf_project.json')
            _copy_immutable_tree(run/'source_dc', candidate/'source_dc')
            for name in ('rf_worker_runtime.json', 'rf_runtime_manifest.json'):
                source = run/'validation'/name
                if source.is_file(): shutil.copy2(source, candidate/'validation'/name)
            input_files = {'rf_design.json':sha_file(candidate/'rf_design.json'),
                           'rf_project.json':sha_file(candidate/'rf_project.json')}
            input_files.update({p.relative_to(candidate).as_posix():sha_file(p) for p in (candidate/'source_dc').rglob('*') if p.is_file()})
            write(candidate/'validation/rf_input_manifest.json', input_files)
            evaluation_started = time.monotonic()
            def check():
                cancel()
                if time.monotonic()-evaluation_started > candidate_design['numerics']['max_wall_seconds']:
                    raise CandidateEvaluationTimeout('RF候補単発評価の時間上限に達しました。全体予算とは別の候補上限です。')
            def progress(value):
                check()
                write(run/'rf_status.json', dict(status='running',stage='rf_optimization_'+phase,
                    message=f'RF候補 {index}/{spec["max_evaluations"]}: '+value.get('message','解析中'),
                    updated_at=utc(), result_id=None, report_available=False,
                    optimization=dict(phase=phase,evaluation=index,max_evaluations=spec['max_evaluations']),
                    numerical_progress={k:value.get(k) for k in ('linear_residual','power_balance','new_FEM_solves','frequency_hz','accepted_frequency_count')}))
            # No prepared_mesh argument: every changed geometry and each final
            # refinement is independently meshed. Frequency reuse stays inside
            # evaluate_pipeline and retains its original acceptance gates.
            report = evaluate_pipeline(candidate, progress, check)
            report['_candidate_directory'] = candidate.relative_to(run).as_posix()
            return report
        session = OptimizationSession(project, design, runtime, evaluate, checkpoint=checkpoint,
                                      persist=persist, cancel=cancel)
        summary = session.run()
        state = read(run/CHECKPOINT, {})
        result = promote_best(run, state, summary)
        status = summary['status']
        message = (('RF最適化を完了しました。' if summary['validated_final'] else 'RF最適化計算は終了しました。数値精度は未認定です。')
                   if status=='completed' else 'RF最適化を中止しました。受理済みの最良結果を保持しました。'
                   if status=='cancelled' else 'RF最適化の初期評価を完了できませんでした。')
        write(run/'rf_status.json',dict(status=status,stage='rf_optimized' if status=='completed' else 'rf_stopped',
            message=message,updated_at=utc(),finished_at=utc(),result_id=result['id'] if result else None,
            report_available=result is not None,report_sha256=sha_file(run/'output/rf_device/result.json') if result else None,
            new_FEM_solves=result.get('optimization_new_FEM_solves') if result else None,
            optimization_summary=summary, numerical_progress=None,error=summary.get('error')))
        return 1 if status=='failed' else 0
    except Exception as exc:
        traceback.print_exc()
        if session is not None:
            state = read(run/CHECKPOINT, {})
            summary = session.summary('failed',str(exc))
            try:
                write(run/SUMMARY,summary)
                result = promote_best(run,state,summary)
            except Exception:
                traceback.print_exc()
        write(run/'rf_status.json',dict(status='failed',stage='rf_stopped',message='RF最適化を完了できませんでした。',
            error=str(exc),updated_at=utc(),finished_at=utc(),report_available=result is not None,
            result_id=result['id'] if result else None))
        return 1
    finally:
        stopped.set(); thread.join(timeout=2.)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('usage: rf_optimization_worker.py <prepared-run>')
    raise SystemExit(run_optimization_job(sys.argv[1]))
