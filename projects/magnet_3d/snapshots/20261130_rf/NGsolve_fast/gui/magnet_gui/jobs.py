"""Managed local solver jobs. No arbitrary commands or external host execution."""
from __future__ import annotations

import copy
import contextlib
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid

TERMINAL = {'completed', 'failed', 'cancelled'}
GPU_ENV = '/home/yashiro/.local/share/ngsolve-fast-envs/gpu_adjoint_20261029T123102Z'
DISTRO = 'Ubuntu-24.04'
SOLVER_SOURCE = 'opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1'
PLUGIN_SOURCE = 'opt_3mm6seg_raise_addlower_depth70_roi36_gpu_20261107_v1'
GRADIENT_METHODS = ('adjoint', 'finite_difference')
CPU_THREAD_CHOICES = (1, 2, 4)


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def read(path, default=None):
    for attempt in range(10):
        try:
            return json.loads(Path(path).read_text(encoding='utf-8'))
        except PermissionError:
            time.sleep(.03)
        except (FileNotFoundError, json.JSONDecodeError):
            return default
    raise OSError('計算状態ファイルを一時的に読み込めません。再試行してください。')


def write(path, value):
    path = Path(path)
    temp = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    for attempt in range(20):
        try:
            os.replace(temp, path)
            return
        except PermissionError:
            time.sleep(.03)
    os.replace(temp, path)


@contextlib.contextmanager
def control_lock(root):
    """Serialize lease replacement across Windows GUI server processes."""
    import msvcrt
    path = Path(root)/'gui/solver.control.lock'
    with path.open('a+b') as handle:
        if not path.stat().st_size:
            handle.write(b'0'); handle.flush()
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        try:
            yield
        finally:
            handle.seek(0); msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def linux_path(path):
    value = str(Path(path).resolve()).replace('\\', '/')
    if not re.fullmatch(r'[A-Za-z]:/[^\r\n]*', value):
        raise ValueError('WSL実行にはローカルドライブ上のワークスペースが必要です。')
    return '/mnt/' + value[0].lower() + value[2:]


def storage_estimates():
    return {'strategy': 'mesh_and_scalar_potential', 'description': '3Dメッシュ＋FP64磁気スカラーポテンシャルを保存。密な3D格子は作らず、任意点のBを再評価できます。',
            'potential_bytes_per_dof': 8,
            'dense_grids': [{'n': n, 'points': n**3, 'float32_bytes': n**3*3*4,
                             'float64_bytes': n**3*3*8} for n in (101, 201, 301, 501)],
            'note': '格子はBの3成分のみの非圧縮容量。座標・材質ID・追加量・メッシュは別です。'}


def execution_options(mode, options=None):
    """Bounded execution controls; these never alter the physical conditions."""
    if mode not in ('single', 'optimize'):
        raise ValueError('解析方式が不正です。')
    if options is None:
        options = {}
    if not isinstance(options, dict) or set(options)-{'max_iterations', 'gradient_method', 'threads'}:
        raise ValueError('未対応の計算オプションです。')
    iterations = options.get('max_iterations', 25)
    if isinstance(iterations, bool) or not isinstance(iterations, int) or not 1 <= iterations <= 100:
        raise ValueError('最適化の反復上限は1〜100の整数です。')
    gradient_method = options.get('gradient_method', 'adjoint')
    if gradient_method not in GRADIENT_METHODS:
        raise ValueError('勾配の計算方法は随伴法または有限差分を選択してください。')
    threads = options.get('threads', 1)
    if isinstance(threads, bool) or not isinstance(threads, int) or threads not in CPU_THREAD_CHOICES:
        raise ValueError('CPU補助処理のスレッド数は1・2・4から選択してください。')
    return dict(max_iterations=iterations, gradient_method=gradient_method if mode == 'optimize' else None,
                threads=threads)


class JobManager:
    def __init__(self, root, validate, trusted_source=None, project_directory=None):
        self.root = Path(root).resolve()
        self.validate = validate
        self.trusted_source = trusted_source or (lambda project: None)
        self.lock = threading.Lock()
        self._availability = None
        self._probe_time = 0
        self.processes = {}
        from .result_archive import ResultArchive
        self.result_archive = ResultArchive(self.root, project_directory)

    def availability(self):
        with self.lock:
            if self._availability is not None and time.monotonic()-self._probe_time < 60:
                return copy.deepcopy(self._availability)
            gpu = False
            reason = ''
            device = None
            try:
                command = ['wsl.exe', '-d', DISTRO, '--', 'env', 'NGSOLVE_FAST_ENV='+GPU_ENV,
                           'bash', linux_path(self.root/'acceleration/linux_python.sh'), '-c',
                           "import ngsolve.gpu as g; assert g.backend=='cuda' and g.GetGPUDevice().has_float64; print('DEVICE='+g.GetGPUDevice().name)"]
                probe = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=20,
                                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                if probe.returncode:
                    raise RuntimeError((probe.stderr or probe.stdout or 'GPU availability probe failed')[-1200:])
                device = next(x[7:] for x in probe.stdout.splitlines() if x.startswith('DEVICE='))
                for name in ('gpu_assembly_ext.so', 'libcache_bddc.so', 'libgpu_coarse.so', 'gpu_resident_csr.so'):
                    if not (self.root/'runs'/PLUGIN_SOURCE/'code'/name).is_file():
                        raise RuntimeError('GPUプラグインがありません: '+name)
                gpu = True
            except (OSError, subprocess.SubprocessError, RuntimeError, StopIteration, ValueError) as exc:
                reason = 'ローカルCUDA環境を利用できません: '+str(exc)
            cpu = importlib.util.find_spec('ngsolve') is not None
            self._availability = {'single': {'available': gpu or cpu, 'backend': 'gpu' if gpu else 'cpu',
                                            'reason': '' if gpu or cpu else 'NGSolveがありません。'},
                                  'optimize': {'available': gpu, 'backend': 'gpu', 'reason': reason},
                                  'device': device, 'storage': storage_estimates(),
                                  'gradient_method': 'adjoint', 'gradient_methods': list(GRADIENT_METHODS),
                                  'threads': 1, 'thread_choices': list(CPU_THREAD_CHOICES)}
            self._probe_time = time.monotonic()
            return copy.deepcopy(self._availability)

    def _run(self, job_id):
        if not isinstance(job_id, str) or not re.fullmatch(r'gui_[0-9]{8}_[0-9]{6}_[a-f0-9]{8}', job_id):
            raise ValueError('計算IDが不正です。')
        run = (self.root/'runs'/job_id).resolve()
        if run.parent != (self.root/'runs').resolve() or not (run/'job.json').is_file():
            raise FileNotFoundError(job_id)
        return run

    def get(self, job_id):
        run = self._run(job_id)
        job = read(run/'job.json', {})
        status = read(run/'worker_status.json', {})
        job.update(status)
        host = read(run/'host_execution.json', {})
        if job.get('status') not in TERMINAL and job.get('owner_pid'):
            from .job_recovery import reconcile
            recovery = reconcile(run, job, host, self.root, DISTRO)
            if recovery:
                final_check = read(run/'worker_status.json', {})
                if final_check.get('status') in TERMINAL:
                    job.update(final_check)
                else:
                    write(run/'worker_status.json', recovery)
                    job.update(recovery)
                    host = {**host, 'finished_at':recovery['finished_at']}
                    write(run/'host_execution.json', host)
        beat = read(run/'heartbeat.json', {})
        job['heartbeat_at'] = beat.get('utc')
        start = dt.datetime.fromisoformat(job['created_at'])
        end = dt.datetime.fromisoformat(host.get('finished_at', utc()))
        job['elapsed_s'] = max(0, (end-start).total_seconds())
        job['worker_updated_at'] = job.get('updated_at')
        job['updated_at'] = utc()  # UI ordering uses one host clock.
        if host.get('finished_at'):
            job['finished_at'] = host['finished_at']
        if (run/'STOP').exists() and job['status'] not in TERMINAL:
            job['status'] = 'cancelling'
            job['message'] = '停止要求を受け付けました。実行中の処理が安全な境界に達すると停止します。'
        if job.get('status') == 'completed':
            job.update(self.result_archive.status(run))
        return job

    def list(self):
        rows = []
        for path in sorted((self.root/'runs').glob('gui_*/job.json'), reverse=True):
            try:
                rows.append(self.get(path.parent.name))
            except (OSError, ValueError, KeyError):
                continue
        return {'jobs': rows[:40], 'availability': self.availability()}

    def start(self, project, mode, options=None):
        execution = execution_options(mode, options)
        from .schema import validate_project
        from .solver_adapter import export_case
        errors = validate_project(project)
        if errors:
            raise ValueError('\n'.join(errors[:20]))
        exported = export_case(project)
        if mode == 'optimize' and not exported['diagnostics']['optimization_supported']:
            raise ValueError('旧方式の支持角度は、外側磁石エディタで内側底辺軸へ適用してから最適化してください。')
        if mode == 'optimize' and not exported['initial_rad']:
            raise ValueError('最適化する角度がありません。固定を解除するか、外側角度を最適化対象にしてください。')
        availability = self.availability()[mode]
        if not availability['available']:
            raise ValueError(availability['reason'])
        with self.lock, control_lock(self.root):
            # Check persisted state too, so two GUI server processes cannot start
            # overlapping memory-intensive workers. The exclusive lease below
            # provides the cross-process atomic guard.
            lease = self.root/'gui'/'solver.active'
            try:
                descriptor = os.open(lease, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                old_id = lease.read_text(encoding='utf-8').strip()
                try:
                    if old_id.startswith('rf_'):
                        from .rf_jobs import reconcile_lease
                        if not reconcile_lease(self.root, old_id):
                            raise ValueError('RFジョブの準備が進行中です。')
                        old = {'status':'completed'}  # lease only; no RF field is certified.
                    else:
                        old = self.get(old_id)
                except (ValueError, FileNotFoundError):
                    raise ValueError('別の計算の開始処理が進行中です。少し待って再試行してください。')
                if old['status'] not in TERMINAL:
                    raise ValueError('既に計算が進行中です: '+old_id)
                lease.unlink()
                descriptor = os.open(lease, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            name = 'gui_'+dt.datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8]
            with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
                stream.write(name)
            try:
                run = self._prepare(name, project, exported, mode, availability['backend'], execution['max_iterations'],
                                    gradient_method=execution['gradient_method'], threads=execution['threads'])
                job = read(run/'job.json')
                thread = threading.Thread(target=self._launch, args=(run,), daemon=False)
                thread.start()
            except BaseException:
                if lease.read_text(encoding='utf-8').strip() == name:
                    lease.unlink()
                raise
            return job

    def _prepare(self, name, project, exported, mode, backend, iterations, *, gradient_method='adjoint', threads=1):
        execution = execution_options(mode, dict(max_iterations=iterations,
                                                gradient_method=gradient_method if gradient_method is not None else 'adjoint',
                                                threads=threads))
        gradient_method = execution['gradient_method']
        spec = importlib.util.spec_from_file_location('_gui_manage', self.root/'tools/manage.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        info = module.prepare(name, 'local')
        run = Path(info['run'])
        sources = {}
        for folder in (self.root/'runs'/SOLVER_SOURCE/'code', self.root/'runs'/PLUGIN_SOURCE/'code'):
            for path in folder.iterdir():
                if path.is_file() and (path.suffix == '.so' or folder.name == 'code' and folder.parent.name == SOLVER_SOURCE and path.suffix in ('.py', '.json', '.txt')):
                    target = run/'code'/path.name
                    shutil.copy2(path, target)
                    sources[str(target.relative_to(run))] = {'source': str(path.relative_to(self.root)), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        # Immutable copy of the adapter and worker accompanies each result.
        shutil.copytree(self.root/'gui/magnet_gui', run/'gui/magnet_gui', ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copy2(self.root/'acceleration/linux_python.sh', run/'linux_python.sh')
        write(run/'project_input.json', project)
        write(run/'project_source.json', self.trusted_source(project))
        write(run/'config/case3d.json', exported['cfg'])
        limits = read(self.root/'profiles/local.json')
        limits['worker_threads'] = threads
        write(run/'config/experiment.json', {**exported['numerics'], **limits, 'linear_backend':backend,
              'setup_backend':'gpu-assembly' if backend == 'gpu' else 'stock', 'mode':mode,
              'CPU_fallback_allowed':False, 'max_accepted_iterations':iterations, 'max_field_evaluations':200,
              'gradient_method':gradient_method,
              'objective':project['objective'], 'constraints':project['constraints'], 'source':'project_input.json'})
        write(run/'config/gui_solver.json', {'mode': mode, 'backend': backend, 'max_iterations': iterations,
                                           'max_evaluations': 200, 'fd_step_rad': 1e-4,
                                           'ftol': 1e-9, 'gradient_method':gradient_method, 'threads': threads, 'BLAS_threads': 1,
                                           'resource_limits':limits})
        write(run/'validation/solver_sources.json', sources)
        write(run/'validation/gui_runtime_manifest.json', {str(p.relative_to(run)):hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted((run/'gui/magnet_gui').glob('*.py'))})
        job = {'id': name, 'mode': mode, 'status': 'queued', 'stage': 'queued', 'message': '計算条件を保存しました。',
               'created_at': utc(), 'updated_at': utc(), 'backend': backend, 'gradient_method': gradient_method,
               'threads':threads, 'BLAS_threads':1, 'result_storage':'bundle/2',
               'project_hash': exported['project_hash'], 'input_revision': project.get('revision'),
               'project_name': project.get('name'), 'progress': {}, 'result_id': None, 'error': None}
        import psutil
        job.update(owner_pid=os.getpid(), owner_created_time=psutil.Process().create_time())
        write(run/'job.json', job)
        return run

    def _launch(self, run):
        try:
            write(run/'host_execution.json', {'started_at':utc(), 'owner_pid':os.getpid(), 'launch_intent':False})
            job = read(run/'job.json')
            write(run/'worker_status.json', {'status': 'validating', 'stage': 'validating', 'updated_at': utc()})
            validation = self.validate(read(run/'project_input.json'))
            write(run/'validation/input_geometry.json', validation)
            if validation['status'] != 'passed':
                raise ValueError('初期条件の幾何検査が未適合です。幾何診断を確認してください。')
            env = os.environ.copy()
            env.update(OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1', NUMEXPR_NUM_THREADS='1', PYTHONDONTWRITEBYTECODE='1')
            if job['backend'] == 'gpu':
                command = ['wsl.exe', '-d', DISTRO, '--', 'env', 'NGSOLVE_FAST_ENV='+GPU_ENV,
                           'bash', linux_path(run/'linux_python.sh'), linux_path(run/'gui/magnet_gui/solver_worker.py'), linux_path(run)]
            else:
                command = [sys.executable, '-u', '-B', str(run/'gui/magnet_gui/solver_worker.py'), str(run)]
            with (run/'logs/solver.log').open('w', encoding='utf-8') as log:
                host = read(run/'host_execution.json')
                write(run/'host_execution.json', {**host, 'launch_intent':True})
                process = subprocess.Popen(command, cwd=run, env=env, stdout=log, stderr=subprocess.STDOUT,
                                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                import psutil
                write(run/'host_execution.json', {**host, 'launch_intent':True, 'child_pid':process.pid,
                                                 'child_created_time':psutil.Process(process.pid).create_time()})
                self.processes[run.name] = process
                code = process.wait()
            state = read(run/'worker_status.json', {})
            if state.get('status') == 'completed':
                self.result_archive.status(run)
            if state.get('status') not in TERMINAL:
                write(run/'worker_status.json', {**state, 'status': 'cancelled' if (run/'STOP').exists() else 'failed',
                      'error': f'計算プロセスが終了しました (code {code})。logs/solver.log を確認してください。',
                      'finished_at': utc(), 'updated_at': utc(), 'result_id': None})
        except BaseException as exc:
            write(run/'worker_status.json', {'status': 'failed', 'error': str(exc), 'finished_at': utc(), 'updated_at': utc(), 'result_id': None})
        finally:
            host = read(run/'host_execution.json', {})
            write(run/'host_execution.json', {**host, 'finished_at':utc()})
            self.processes.pop(run.name, None)
            with control_lock(self.root):
                lease = self.root/'gui/solver.active'
                if lease.exists() and lease.read_text(encoding='utf-8').strip() == run.name:
                    lease.unlink()

    def cancel(self, job_id):
        run = self._run(job_id)
        if self.get(job_id)['status'] not in TERMINAL:
            (run/'STOP').write_text(utc(), encoding='utf-8')
        return self.get(job_id)
