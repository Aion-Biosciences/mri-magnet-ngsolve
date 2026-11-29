"""Persistent RF preparation and bounded CPU reference-validation jobs."""
from __future__ import annotations

import datetime as dt
import importlib.util
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid

from .jobs import control_lock, read, write
from .job_recovery import probe_process_identity, LIVE, DEAD
from .result_bundle import sha_file
from .rf_results import capabilities, digest, utc
from .rf_resources import ProcessTreeMemory, external_memory, resource_settings, worker_environment, worker_python

JOB_ID = re.compile(r'rf_[0-9]{8}_[0-9]{6}_[a-f0-9]{8}')
MODES = ('rf_single', 'rf_sweep', 'rf_optimize')
TERMINAL = {'prepared', 'completed', 'failed', 'cancelled', 'interrupted'}
DEVICE_ACTIONS = ('solve_device', 'optimize_device')
NUMERICAL_ACTIONS = ('validate_reference', *DEVICE_ACTIONS)


def process_identity():
    import psutil
    return dict(pid=os.getpid(), created_time=psutil.Process().create_time())


def process_alive(pid, created_time):
    """Convenience only. Recovery must use the tri-state probe directly."""
    return probe_process_identity(pid, created_time) == LIVE


def proven_abandoned(run, job, state, host):
    if host.get('cleanup_pending'):
        # A failed process-tree cleanup may leave an unobserved descendant.
        return False
    if probe_process_identity(job.get('owner_pid'), job.get('owner_created_time')) != DEAD:
        return False
    child_fields = ('child_pid' in host, 'child_created_time' in host)
    if any(child_fields):
        if not all(child_fields) or probe_process_identity(host.get('child_pid'), host.get('child_created_time')) != DEAD:
            return False
    elif host.get('launch_intent') or state.get('status', job.get('status')) != 'queued':
        return False
    child = read(run/'rf_worker_identity.json', None)
    if (run/'rf_worker_identity.json').exists():
        if not isinstance(child, dict) or probe_process_identity(child.get('pid'), child.get('created_time')) != DEAD:
            return False
    for item in read(run/'rf_resources.json', {}).get('local', {}).get('processes', []):
        if probe_process_identity(item.get('pid'), item.get('created_time')) != DEAD:
            return False
    if (run/'rf_gpu').exists() and not host.get('external_cleanup_confirmed'):
        # Only after proving the old manager and its local workers dead may a
        # new manager stop/reap their nonce-verified Linux bridge. Windows PID
        # death alone never proves that a native CUDA call has stopped.
        try:
            from .rf_gpu_backend import terminate_gpu_bridges
            if terminate_gpu_bridges(run, timeout_s=5.) is not True:
                return False
        except (OSError, ValueError, RuntimeError, ImportError, subprocess.SubprocessError):
            return False
        write(run/'rf_host.json', {**host, 'external_cleanup_confirmed':True,
                                   'owned_processes_stopped':True, 'recovered_external_exit_at':utc()})
    return True


def reconcile_lease(root, job_id):
    """Called while holding the shared control lock; never acquire it recursively."""
    root = Path(root).resolve()
    if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id):
        return False
    run = (root/'runs'/job_id).resolve()
    if run.parent != (root/'runs').resolve() or not (run/'rf_job.json').is_file():
        return False
    state = read(run/'rf_status.json', {})
    host = read(run/'rf_host.json', {})
    if host.get('cleanup_pending'):
        return False
    if state.get('status') in TERMINAL:
        if (run/'rf_gpu').exists() and not host.get('external_cleanup_confirmed'):
            return proven_abandoned(run, read(run/'rf_job.json', {}), state, host)
        if host.get('launch_intent') and not host.get('owned_processes_stopped'):
            if probe_process_identity(host.get('child_pid'), host.get('child_created_time')) != DEAD:
                return False
            for item in read(run/'rf_resources.json', {}).get('local', {}).get('processes', []):
                if probe_process_identity(item.get('pid'), item.get('created_time')) != DEAD:
                    return False
        return True
    job = read(run/'rf_job.json', {})
    if not proven_abandoned(run, job, state, host):
        return False
    write(run/'rf_status.json', dict(status='cancelled' if (run/'STOP').exists() else 'interrupted',
        stage='interrupted', message='以前のRFプロセスは終了しています。',
        finished_at=utc(), updated_at=utc(), result_id=None,
        new_FEM_solves=None if job.get('action') in NUMERICAL_ACTIONS else 0))
    return True


class RfJobManager:
    def __init__(self, root, service):
        self.root = Path(root).resolve()
        self.service = service
        self.lock = threading.RLock()
        self.processes = {}
        self.resource_monitors = {}

    def _run(self, job_id):
        if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id):
            raise ValueError('RFジョブIDが不正です。')
        run = (self.root/'runs'/job_id).resolve()
        if run.parent != (self.root/'runs').resolve() or not (run/'rf_job.json').is_file():
            raise FileNotFoundError('RFジョブが見つかりません。')
        return run

    def _release(self, job_id):
        with control_lock(self.root):
            lease = self.root/'gui/solver.active'
            if lease.is_file() and lease.read_text(encoding='utf-8').strip() == job_id:
                lease.unlink()

    def get(self, job_id):
        run = self._run(job_id)
        job = read(run/'rf_job.json', {})
        state = read(run/'rf_status.json', {})
        status = state.get('status', job.get('status'))
        host = read(run/'rf_host.json', {})
        if status not in TERMINAL:
            if proven_abandoned(run, job, state, host):
                state = dict(status='cancelled' if (run/'STOP').exists() else 'interrupted',
                             stage='interrupted', message='準備プロセスが終了しました。条件は保存されています。',
                             error=None, updated_at=utc(), finished_at=utc(), result_id=None,
                             new_FEM_solves=None if job.get('action') in NUMERICAL_ACTIONS else 0)
                write(run/'rf_status.json', state)
                self._release(job_id)
        result = {**job, **state}
        beat = read(run/'heartbeat.json', {})
        result['heartbeat_at'] = beat.get('utc')
        if job.get('action') not in NUMERICAL_ACTIONS:
            result['numerical_progress'] = dict(linear_residual=None, power_balance=None,
                                                 optimizer_iteration=None, status='not_run')
        else:
            result['numerical_progress'] = state.get('numerical_progress', {})
        result['capabilities'] = capabilities()
        result['resources'] = read(run/'rf_resources.json', None)
        result['execution_provenance'] = read(run/'validation/rf_worker_runtime.json', None)
        end = result.get('finished_at') or utc()
        result['elapsed_s'] = max(0., (dt.datetime.fromisoformat(end)-dt.datetime.fromisoformat(job['created_at'])).total_seconds())
        if (run/'STOP').is_file() and result['status'] not in TERMINAL:
            result.update(status='cancelling', message='停止要求を受け付けました。安全な処理境界で中止します。')
        return result

    def list(self, result_id=None):
        rows = []
        for path in sorted((self.root/'runs').glob('rf_*/rf_job.json'), reverse=True):
            try:
                raw = read(path, {})
                if result_id is not None and raw.get('source_dc', {}).get('result_id') != result_id:
                    continue
                rows.append(self.get(path.parent.name))
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if len(rows) == 40:
                break
        return dict(jobs=rows, capabilities=capabilities())

    def _acquire(self, name):
        # The same file and control lock used by DC jobs avoid overlapping future
        # resource-intensive workers. Stage 1 holds it only for bounded preparation.
        lease = self.root/'gui/solver.active'
        if lease.exists():
            old = lease.read_text(encoding='utf-8').strip()
            if JOB_ID.fullmatch(old):
                if not reconcile_lease(self.root, old):
                    raise ValueError('既にRFジョブの準備が進行中です: '+old)
            elif re.fullmatch(r'gui_[0-9]{8}_[0-9]{6}_[a-f0-9]{8}', old):
                state = read(self.root/'runs'/old/'worker_status.json', {})
                if state.get('status') not in {'completed', 'failed', 'cancelled'}:
                    raise ValueError('静磁場の計算が進行中です。終了後にRFジョブを準備してください。')
            else:
                raise ValueError('別の計算の開始処理が進行中です。少し待って再試行してください。')
            lease.unlink()
        descriptor = os.open(lease, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            stream.write(name)

    def prepare(self, result_id, design, mode='rf_single'):
        if mode not in MODES:
            raise ValueError('RFジョブの方式が不正です。')
        payload = self.service.preview(result_id, design)
        if payload['geometry'].get('validation', {}).get('status') != 'passed':
            raise ValueError('RF形状に未適合の条件があります。3Dの幾何診断を確認してください。')
        # Save a durable, content-addressed condition before preparation begins.
        saved = self.service.save(result_id, payload['design'])
        name = 'rf_'+dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8]
        (self.root/'gui').mkdir(parents=True, exist_ok=True)
        with self.lock, control_lock(self.root):
            self._acquire(name)
            try:
                run = self._prepare(name, saved, mode)
            except BaseException:
                lease = self.root/'gui/solver.active'
                if lease.is_file() and lease.read_text(encoding='utf-8').strip() == name:
                    lease.unlink()
                raise
            thread = threading.Thread(target=self._launch, args=(run,), daemon=False,
                                      name='rf-prepare-'+name[-8:])
            thread.start()
        return self.get(name)

    def _prepare(self, name, payload, mode):
        spec = importlib.util.spec_from_file_location('_rf_manage_'+name, self.root/'tools/manage.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        info = module.prepare(name, 'local')
        run = Path(info['run']).resolve()
        if run.parent != (self.root/'runs').resolve() or run.name != name:
            raise ValueError('RFジョブの準備先が不正です。')
        for part in ('config', 'validation', 'logs', 'output'):
            (run/part).mkdir(exist_ok=True)
        shutil.copytree(self.root/'gui/magnet_gui', run/'gui/magnet_gui', ignore=shutil.ignore_patterns('__pycache__'))
        write(run/'rf_design.json', payload['record'])
        write(run/'rf_project.json', payload['project'])
        write(run/'config/rf_request.json', dict(mode=mode, action='prepare_only',
             source_dc=payload['source_dc'], design_id=payload['design_id'],
             backend='none', threads=1, BLAS_threads=1, new_FEM_solves=0))
        write(run/'validation/rf_input_manifest.json',
              {name:sha_file(run/name) for name in ('rf_design.json', 'rf_project.json', 'config/rf_request.json')})
        sources = {p.relative_to(run).as_posix():sha_file(p)
                   for p in sorted((run/'gui/magnet_gui').glob('*.py'))}
        write(run/'validation/rf_runtime_manifest.json', sources)
        identity = process_identity()
        job = dict(id=name, mode=mode, action='prepare_only', status='queued', stage='queued',
                   created_at=utc(), updated_at=utc(), source_dc=payload['source_dc'],
                   design_id=payload['design_id'], input_hash=digest(payload['design']),
                   design_name=payload['design'].get('label', 'RF条件'),
                   backend='none', profile='local', threads=1, BLAS_threads=1,
                   message='条件を固定してRFジョブの準備を開始します。RF求解は行いません。',
                   new_FEM_solves=0, result_id=None, error=None,
                   owner_pid=identity['pid'], owner_created_time=identity['created_time'])
        write(run/'rf_job.json', job)
        write(run/'rf_status.json', dict(status='queued', stage='queued', updated_at=utc()))
        return run

    def start_validation(self, result_id=None, suite='reference'):
        from .rf_validation import SUITES
        if suite not in SUITES:
            raise ValueError('RF基準検証の種類が不正です。')
        source = self.service._context(result_id)[2] if result_id else {}
        name = 'rf_'+dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8]
        (self.root/'gui').mkdir(parents=True, exist_ok=True)
        with self.lock, control_lock(self.root):
            self._acquire(name)
            try:
                spec = importlib.util.spec_from_file_location('_rf_validate_'+name, self.root/'tools/manage.py')
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                run = Path(module.prepare(name, 'local')['run']).resolve()
                if run.parent != (self.root/'runs').resolve() or run.name != name:
                    raise ValueError('RF検証の準備先が不正です。')
                shutil.copytree(self.root/'gui/magnet_gui', run/'gui/magnet_gui', ignore=shutil.ignore_patterns('__pycache__'))
                request = dict(action='validate_reference', suite=suite, source_dc=source,
                               backend='cpu', threads=1, BLAS_threads=1, user_coil_result=False)
                write(run/'config/rf_validation_request.json', request)
                write(run/'validation/rf_input_manifest.json',
                      {'config/rf_validation_request.json':sha_file(run/'config/rf_validation_request.json')})
                write(run/'validation/rf_runtime_manifest.json',
                      {p.relative_to(run).as_posix():sha_file(p) for p in sorted((run/'gui/magnet_gui').glob('*.py'))})
                identity = process_identity()
                write(run/'rf_job.json', dict(id=name, mode='rf_validation', action='validate_reference',
                    suite=suite, status='queued', stage='queued', created_at=utc(), updated_at=utc(),
                    source_dc=source, backend='cpu', profile='local', threads=1, BLAS_threads=1,
                    message='CPU複素RF基準検証を開始します。編集したコイルの解析ではありません。',
                    result_id=None, report_available=False, user_coil_result=False,
                    owner_pid=identity['pid'], owner_created_time=identity['created_time']))
                write(run/'rf_status.json', dict(status='queued', stage='queued', updated_at=utc()))
                threading.Thread(target=self._launch, args=(run,), daemon=False,
                                 name='rf-validation-'+name[-8:]).start()
            except BaseException:
                lease = self.root/'gui/solver.active'
                if lease.is_file() and lease.read_text(encoding='utf-8').strip() == name:
                    lease.unlink()
                raise
        return self.get(name)

    def _launch(self, run):
        host_started = time.monotonic()
        validation = True  # Unknown solve count until the saved action is read.
        process = None
        release_lease = True
        cleanup_error = None
        try:
            action = read(run/'rf_job.json', {}).get('action')
            validation = action in NUMERICAL_ACTIONS
            max_seconds = 1800.
            design = None
            if action in DEVICE_ACTIONS:
                from .rf_results import validate_record
                from .rf_schema import device_wall_time_seconds
                snapshot = validate_record(read(run/'rf_design.json', {}))
                design = snapshot['design']
                if action == 'optimize_device':
                    from .rf_optimization_service import remaining_wall_seconds
                    max_seconds = remaining_wall_seconds(run, design)
                else:
                    max_seconds = device_wall_time_seconds(snapshot['design'])
            limits = resource_settings(design)
            env = worker_environment(os.environ, self.root, limits, run=run)
            python = worker_python(self.root, action, env)
            worker = ('rf_runtime_worker.py' if action in DEVICE_ACTIONS else
                      'rf_validation_worker.py' if validation else 'rf_worker.py')
            command = [python, '-u', '-B', str(run/'gui/magnet_gui'/worker), str(run)]
            launch = dict(started_at=utc(), launch_intent=True, max_wall_seconds=max_seconds if validation else None,
                          resource_limits=limits, python_executable=python, runtime_entry=worker,
                          owned_processes_stopped=False, external_cleanup_confirmed=False)
            write(run/'rf_host.json', launch)
            with (run/'logs'/('rf_validation.log' if validation else 'rf_preparation.log')).open('w', encoding='utf-8') as log:
                process = subprocess.Popen(command, cwd=run, env=env, stdout=log, stderr=subprocess.STDOUT,
                                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                release_lease = False
                self.processes[run.name] = process
                import psutil
                try:
                    created = psutil.Process(process.pid).create_time()
                except psutil.NoSuchProcess:
                    created = None
                write(run/'rf_host.json', dict(**launch,
                                               child_pid=process.pid, child_created_time=created,
                                               ))
                if validation:
                    return_code = self._wait_validation(process, run, max_seconds=max_seconds)
                else:
                    return_code = process.wait()
                release_lease = True
            state = read(run/'rf_status.json', {})
            if action in DEVICE_ACTIONS and state.get('status') == 'completed':
                from .rf_device_service import publish_result
                try:
                    with self.service._lock:
                        archive = publish_result(self.service, run)
                    state.update(archive=archive, archive_error=None, message='RF解析・結果一式の自動保存が完了しました。')
                except Exception as archive_error:
                    # An archive failure does not erase accepted native fields.
                    # The run retains its verified source snapshot for a retry.
                    state.update(archive=None,archive_error=str(archive_error),
                        message='RF計算本体は保存済みですが、結果一式の自動保存に失敗しました。結果欄から再保存できます。')
                write(run/'rf_status.json', state)
            if state.get('status') not in TERMINAL:
                write(run/'rf_status.json', dict(status='cancelled' if (run/'STOP').exists() else 'failed',
                    stage='preparation_failed', updated_at=utc(), finished_at=utc(), result_id=None,
                    new_FEM_solves=None if validation else 0, error=f'RFプロセスが終了しました (code {return_code})。',
                    message='RF基準検証が完了していません。ログを確認してください。' if validation else 'RF求解は実施されていません。ログを確認してください。'))
        except BaseException as exc:
            if process is not None and not release_lease:
                try:
                    self._stop_owned_run(process, run)
                    release_lease = True
                except Exception as cleanup:
                    cleanup_error = str(cleanup)
            write(run/'rf_status.json', dict(status='failed' if release_lease else 'stopping',
                stage='preparation_failed' if release_lease else 'cleanup_pending',
                error=str(exc), cleanup_error=cleanup_error,
                message='RFジョブを完了できませんでした。' if release_lease else 'RFプロセスの停止を確認できないため、計算ロックを保持しています。',
                updated_at=utc(), finished_at=utc() if release_lease else None, result_id=None,
                new_FEM_solves=None if validation else 0))
        finally:
            if release_lease:
                self.processes.pop(run.name, None)
                self.resource_monitors.pop(run.name, None)
            try:
                host = read(run/'rf_host.json', {})
                write(run/'rf_host.json', {**host, 'finished_at':utc() if release_lease else None,
                    'elapsed_wall_seconds':time.monotonic()-host_started,
                    'cleanup_pending':not release_lease, 'cleanup_error':cleanup_error})
            finally:
                if release_lease:
                    self._release(run.name)

    @staticmethod
    def _terminate_owned(process, *, wait_seconds=5., known_descendants=()):
        """Stop this Popen worker and its captured descendants; verify their exit.

        A failure is not proof that native computation stopped. Callers must
        retain the shared solver lease in that case. Popen owns the parent
        handle; psutil child objects retain creation times to detect PID reuse.
        """
        import psutil
        errors, descendants = [], list(known_descendants)
        if process.poll() is None:
            try:
                parent = psutil.Process(process.pid)
                if process.poll() is None:
                    descendants.extend(parent.children(recursive=True))
            except psutil.NoSuchProcess:
                pass
            except (OSError, psutil.Error) as exc:
                errors.append('Cannot inspect worker descendants: '+str(exc))
        unique = {}
        for child in descendants:
            try:
                unique[(child.pid, child.create_time())] = child
            except psutil.NoSuchProcess:
                pass
            except (OSError, psutil.Error) as exc:
                errors.append('Cannot confirm worker descendant identity: '+str(exc))
        descendants = list(unique.values())
        # Stop the spawning worker first, then the children already captured.
        try:
            if process.poll() is None:
                process.kill()
        except OSError as exc:
            # The worker may exit between poll() and kill().
            if process.poll() is None:
                errors.append('Cannot stop RF worker: '+str(exc))
        for child in reversed(descendants):
            try:
                child.kill()
            except psutil.NoSuchProcess:
                pass
            except (OSError, psutil.Error) as exc:
                errors.append('Cannot stop worker descendant: '+str(exc))
        try:
            process.wait(timeout=wait_seconds)
        except (OSError, subprocess.TimeoutExpired) as exc:
            errors.append('RF worker exit not confirmed: '+str(exc))
        if descendants:
            _, alive = psutil.wait_procs(descendants, timeout=wait_seconds)
            if alive:
                errors.append('Worker descendants remain active: '+','.join(str(p.pid) for p in alive))
        if errors:
            raise RuntimeError('; '.join(errors))

    def _stop_owned_run(self, process, run):
        """Do not release the global solver lease until local AND WSL exit is proven."""
        errors = []
        monitor = self.resource_monitors.get(run.name)
        try:
            self._terminate_owned(process, known_descendants=monitor.descendants if monitor else ())
        except Exception as error:
            errors.append(str(error))
        external_confirmed = False
        try:
            if (run/'rf_gpu').exists():
                from .rf_gpu_backend import terminate_gpu_bridges
                if terminate_gpu_bridges(run, timeout_s=5.) is not True:
                    raise RuntimeError('RF WSL GPU worker exit is not confirmed')
            external_confirmed = True
        except Exception as error:
            errors.append(str(error))
        host = read(run/'rf_host.json', {})
        write(run/'rf_host.json', {**host, 'external_cleanup_confirmed':external_confirmed,
                                   'owned_processes_stopped':not errors})
        if errors:
            raise RuntimeError('; '.join(errors))

    def _wait_validation(self, process, run, *, max_seconds=1800., cancel_grace_seconds=10.):
        """Bound uninterruptible native calls; memory samples are not solver progress."""
        import psutil
        started = time.monotonic()
        stop_seen = None
        limits = read(run/'rf_host.json', {}).get('resource_limits') or resource_settings()
        try:
            monitor = ProcessTreeMemory(process)
        except psutil.NoSuchProcess:
            if process.poll() is None:
                raise
            self._stop_owned_run(process, run)
            return process.returncode
        self.resource_monitors[run.name] = monitor
        peak = 0
        while True:
            failure = None
            try:
                local = monitor.sample()
                remote = external_memory(run)
                used = local['accounted_bytes']+remote['rss_bytes']
                peak = max(peak, used)
                telemetry = dict(updated_at=utc(), elapsed_s=time.monotonic()-started,
                    limit_bytes=limits['max_memory_bytes'], accounted_bytes=used, peak_accounted_bytes=peak,
                    limit_kind=limits['memory_limit_kind'], local=local, external=remote,
                    interpretation='Memory watchdog telemetry, not numerical convergence or progress')
                write(run/'rf_resources.json', telemetry)
                if used > limits['max_memory_bytes']:
                    failure = ('memory_limit', f'RF worker memory limit exceeded ({used} > {limits["max_memory_bytes"]} bytes)')
            except (OSError, psutil.Error, ValueError, RuntimeError) as error:
                failure = ('resource_monitor_error', 'RF memory monitoring failed: '+str(error))
            if failure is None:
                try:
                    code = process.wait(timeout=.5)
                    self._stop_owned_run(process, run)
                    return code
                except subprocess.TimeoutExpired:
                    pass
            now = time.monotonic()
            if (run/'STOP').exists() and stop_seen is None:
                stop_seen = now
            cancelled = stop_seen is not None and now-stop_seen >= cancel_grace_seconds
            if failure is None and not cancelled and now-started < max_seconds:
                continue
            (run/'STOP').write_text(utc(), encoding='utf-8')
            self._stop_owned_run(process, run)
            code = process.wait()
            action = read(run/'rf_job.json', {}).get('action')
            label = 'RF最適化' if action == 'optimize_device' else 'RF単発評価' if action == 'solve_device' else 'CPU基準検証'
            write(run/'rf_status.json', dict(status='cancelled' if cancelled and failure is None else 'failed',
                stage=failure[0] if failure else 'cancelled' if cancelled else 'time_limit', updated_at=utc(), finished_at=utc(),
                message='RFのメモリ使用量・監視条件の制限に達したため停止しました。' if failure else '停止要求後の待機上限に達したため、RFプロセスを停止しました。' if cancelled else f'{label}の時間上限{max_seconds/60:g}分に達しました。',
                error=failure[1] if failure else None if cancelled else f'{label} wall-time limit exceeded ({max_seconds:g} s)',
                max_wall_seconds=float(max_seconds),
                result_id=None, report_available=False, new_FEM_solves=None))
            return code

    def cancel(self, job_id):
        run = self._run(job_id)
        state = self.get(job_id)
        if state['status'] not in TERMINAL:
            (run/'STOP').write_text(utc(), encoding='utf-8')
        return self.get(job_id)
