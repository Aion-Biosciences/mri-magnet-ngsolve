"""Explicit cuDSS backend for RF, with an owned Windows-to-WSL factor service.

This adapter never silently falls back to a CPU solver. Its caller decides
whether an explicitly configured CPU fallback is permitted and records it.
Matrix assembly and physical acceptance gates remain in the RF solver.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import threading
import time
import uuid

DEFAULT_WSL_ENV='/home/yashiro/.local/share/ngsolve-fast-envs/gpu_adjoint_20261029T123102Z'
DEFAULT_DISTRO='Ubuntu-24.04'
PREFIX='RF_CUDSS_RESPONSE '


def linux_path(path):
    path=Path(path).resolve()
    drive=path.drive
    if not re.fullmatch('[A-Za-z]:',drive):
        raise ValueError('RF GPU bridge requires a local Windows drive path')
    return '/mnt/'+drive[0].lower()+'/'+path.as_posix()[3:]


def _read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def _write(path,value):
    temporary=path.with_name(path.name+'.tmp')
    temporary.write_text(json.dumps(value,allow_nan=False),encoding='utf-8')
    os.replace(temporary,path)


def _worker_path():
    return Path(__file__).with_name('rf_cudss_worker.py').resolve()


def _workspace_root(work_directory):
    explicit=os.environ.get('RF_WORKSPACE_ROOT')
    if explicit:
        root=Path(explicit).resolve()
        if not (root/'acceleration/linux_python.sh').is_file():
            raise ValueError('RF_WORKSPACE_ROOT lacks the existing GPU environment launcher')
        return root
    for root in [Path(work_directory).resolve(),*Path(work_directory).resolve().parents]:
        if (root/'acceleration/linux_python.sh').is_file(): return root
    raise ValueError('Cannot locate the existing RF GPU environment launcher')


def _command(root,worker,*arguments):
    return ['wsl.exe','-d',os.environ.get('RF_WSL_DISTRO',DEFAULT_DISTRO),'--','env',
        'NGSOLVE_FAST_ENV='+os.environ.get('RF_WSL_ENV',DEFAULT_WSL_ENV),
        'bash',linux_path(Path(root)/'acceleration/linux_python.sh'),linux_path(worker),*map(str,arguments)]


def _parse_response(output):
    rows=[line[len(PREFIX):] for line in output.splitlines() if line.startswith(PREFIX)]
    if not rows:raise RuntimeError('GPU helper did not return an ownership confirmation')
    return json.loads(rows[-1])


def runtime_fingerprint(work_directory=None,timeout_s=45.):
    """Fingerprint the actual GPU runtime without starting a factor service."""
    if os.name!='nt':
        from .rf_cudss_worker import runtime_fingerprint as native_fingerprint
        return native_fingerprint()
    work=Path(work_directory or os.environ.get('RF_GPU_WORKDIR') or Path.cwd()).resolve()
    root=_workspace_root(work);worker=_worker_path();launcher=root/'acceleration/linux_python.sh'
    result=subprocess.run(_command(root,worker,'--runtime-fingerprint'),capture_output=True,text=True,
        encoding='utf-8',errors='replace',timeout=timeout_s,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if result.returncode:
        raise RuntimeError('RF GPU runtime provenance probe failed: '+(result.stdout+result.stderr)[-2000:])
    runtime=_parse_response(result.stdout)
    if runtime.get('format')!='rf-gpu-runtime/1.0' or not runtime.get('native_libraries'):
        raise ValueError('RF GPU runtime provenance response is incomplete')
    runtime['bridge']=dict(distro=os.environ.get('RF_WSL_DISTRO',DEFAULT_DISTRO),
        environment_path=os.environ.get('RF_WSL_ENV',DEFAULT_WSL_ENV),launcher_path=linux_path(launcher),
        launcher_sha256=hashlib.sha256(launcher.read_bytes()).hexdigest())
    return runtime


def _terminate_one(directory, *, timeout_s=8.):
    directory=Path(directory).resolve();request=_read(directory/'request.json')
    nonce=directory.name
    if not re.fullmatch('[0-9a-f]{32}',nonce) or request.get('nonce')!=nonce or directory.parent.name!='rf_gpu':
        raise ValueError('Invalid GPU bridge identity')
    worker=Path(request['worker_windows_path']).resolve()
    if hashlib.sha256(worker.read_bytes()).hexdigest()!=request.get('worker_sha256'):
        raise ValueError('GPU cleanup worker snapshot hash mismatch')
    # Directory-local STOP requests are recoverable state, not data deletion.
    (directory/'STOP').write_text('owned RF GPU cancellation',encoding='utf-8')
    command=_command(request['workspace_root'],worker,'--terminate',linux_path(directory),
        '--nonce',nonce,'--timeout',max(1.,min(5.,timeout_s/2)))
    result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace',
        timeout=max(10.,timeout_s+5.),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if result.returncode:raise RuntimeError('GPU ownership cleanup failed: '+(result.stdout+result.stderr)[-2000:])
    confirmation=_parse_response(result.stdout)
    if confirmation.get('stopped'):
        _write(directory/'exit_verified.json',dict(nonce=nonce,worker_sha256=request['worker_sha256'],
            verified_at_epoch_s=time.time(),**confirmation))
    return bool(confirmation.get('stopped'))


def terminate_gpu_bridges(run, timeout_s=8.):
    """Stop only identity-verified services recorded under this run.

    False/exception means exit was not proven; the caller must retain its
    shared numerical lease. A stale status marked 'closed' is not sufficient.
    """
    parent=Path(run).resolve()/'rf_gpu'
    if not parent.exists():return True
    if parent.is_symlink():raise ValueError('RF GPU ownership directory may not be a symlink')
    success=True
    for directory in sorted(parent.iterdir()):
        if not directory.is_dir() or not re.fullmatch('[0-9a-f]{32}',directory.name):continue
        if directory.is_symlink():raise ValueError('RF GPU service directory may not be a symlink')
        verified=directory/'exit_verified.json'
        if verified.exists():
            proof=_read(verified);request=_read(directory/'request.json')
            if proof.get('stopped') is True and proof.get('nonce')==directory.name and proof.get('worker_sha256')==request.get('worker_sha256'):
                continue
        success=_terminate_one(directory,timeout_s=timeout_s) and success
    return success


class WSLFactorization:
    def __init__(self,csr,*,threads=1,work_directory=None,max_gpu_memory_bytes=24*1024**3,
                 check_stop=None,timeout_s=7200.):
        import numpy as np
        from scipy.sparse import csr_matrix
        self.np=np;self.a=csr_matrix(csr,dtype=np.complex128,copy=True)
        self.a.sum_duplicates();self.a.sort_indices()
        n=self.a.shape[0]
        if n<1 or self.a.shape!=(n,n) or n>=2**31 or self.a.nnz>=2**31 or not np.isfinite(self.a.data).all():
            raise ValueError('GPU backend needs finite nonempty square CSR')
        self.n=n;self.check_stop=check_stop or (lambda:None);self.timeout=float(timeout_s)
        self._closed=False;self._process=None;self._sequence=0;self._heartbeat_end=threading.Event()
        self._responses=queue.Queue();self._reader=None;self._heartbeat=None
        self.report=dict(backend='cudss',transport='persistent_WSL_CSR_files',precision='complex128',
            matrix_type='GENERAL',bridge_times_s={},rhs_solves=0,cpu_numeric_fallback=False)
        work=Path(work_directory or os.environ.get('RF_GPU_WORKDIR') or Path.cwd()).resolve()
        root=_workspace_root(work);worker=_worker_path()
        self.directory=work/'rf_gpu'/uuid.uuid4().hex
        preparing=self.directory.with_name('.preparing_'+self.directory.name)
        preparing.mkdir(parents=True,exist_ok=False)
        self.nonce=self.directory.name
        self.report['bridge_directory']=str(self.directory)
        started=time.perf_counter()
        request=dict(format='rf_gpu_bridge_request/1.0',nonce=self.nonce,threads=int(threads),
            max_gpu_memory_bytes=int(max_gpu_memory_bytes),heartbeat_timeout_s=12.,
            worker_sha256=hashlib.sha256(worker.read_bytes()).hexdigest(),worker_windows_path=str(worker),
            worker_linux_path=linux_path(worker),workspace_root=str(root),parent_pid=os.getpid())
        np.savez(preparing/'matrix.npz',values=self.a.data,indices=self.a.indices.astype(np.int32),
            indptr=self.a.indptr.astype(np.int32),shape=np.asarray(self.a.shape,dtype=np.int64))
        _write(preparing/'request.json',request)
        preparing.rename(self.directory)
        self.report['bridge_times_s']['matrix_file_write']=time.perf_counter()-started
        self._touch_heartbeat()
        def beat():
            while not self._heartbeat_end.wait(1.):
                try:self._touch_heartbeat()
                except OSError:break
        self._heartbeat=threading.Thread(target=beat,daemon=True);self._heartbeat.start()
        command=_command(root,worker,'--serve',linux_path(self.directory),'--nonce',self.nonce)
        try:
            launch=time.perf_counter()
            self._process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                text=True,encoding='utf-8',errors='replace',bufsize=1,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            _write(self.directory/'host.json',dict(nonce=self.nonce,windows_pid=self._process.pid,
                parent_pid=os.getpid(),started_at_epoch_s=time.time()))
            def read_output():
                try:
                    with (self.directory/'worker.log').open('a',encoding='utf-8') as log:
                        for line in self._process.stdout:
                            log.write(line);log.flush()
                            if line.startswith(PREFIX):
                                try:self._responses.put(json.loads(line[len(PREFIX):]))
                                except ValueError:self._responses.put(dict(kind='error',error='Invalid GPU response JSON'))
                finally:self._responses.put(dict(kind='eof'))
            self._reader=threading.Thread(target=read_output,daemon=True);self._reader.start()
            response=self._wait('ready')
            self.report.update(response['report'])
            self.report['bridge_times_s']['launch_and_factorization']=time.perf_counter()-launch
            self.report['bridge_times_s']['factorization_total']=time.perf_counter()-started
        except BaseException:
            self.close()
            raise

    def _touch_heartbeat(self):
        _write(self.directory/'parent_heartbeat.json',dict(nonce=self.nonce,epoch_s=time.time(),parent_pid=os.getpid()))

    def _wait(self,kind):
        deadline=time.monotonic()+self.timeout
        while time.monotonic()<deadline:
            self.check_stop()
            if (self.directory/'STOP').exists() or (self.directory.parent.parent/'STOP').exists():
                raise InterruptedError('RF GPU solve cancelled')
            try:response=self._responses.get(timeout=.1)
            except queue.Empty:
                if self._process.poll() is not None:
                    raise RuntimeError('RF GPU service exited before result, see '+str(self.directory/'worker.log'))
                continue
            if response.get('kind')=='error':raise RuntimeError(response['error'])
            if response.get('kind')=='eof':raise RuntimeError('RF GPU service EOF before accepted result')
            if response.get('kind')!=kind:raise RuntimeError('Unexpected RF GPU response kind')
            return response
        raise TimeoutError('RF GPU factor service exceeded its time limit')

    def solve(self,rhs):
        np=self.np
        if self._closed:raise RuntimeError('GPU factorization is closed')
        rhs=np.asarray(rhs,dtype=np.complex128)
        if rhs.ndim==2:return np.column_stack([self.solve(rhs[:,j]) for j in range(rhs.shape[1])])
        if rhs.shape!=(self.n,) or not np.isfinite(rhs).all():raise ValueError('Invalid GPU RHS')
        index=self._sequence;self._sequence+=1
        started=time.perf_counter()
        np.save(self.directory/f'rhs_{index}.npy',rhs,allow_pickle=False)
        try:
            self._process.stdin.write(json.dumps(dict(action='solve',index=index,nonce=self.nonce))+'\n')
            self._process.stdin.flush()
            response=self._wait('solved')
            if response.get('index')!=index:raise RuntimeError('RF GPU response sequence mismatch')
            answer=np.load(self.directory/f'solution_{index}.npy',allow_pickle=False)
            if answer.shape!=rhs.shape or answer.dtype!=np.complex128 or not np.isfinite(answer).all():
                raise ArithmeticError('RF GPU solution format is invalid')
            residual=float(np.linalg.norm(self.a@answer-rhs)/max(np.linalg.norm(rhs),1e-300))
            if not np.isfinite(residual) or residual>1e-8:
                raise ArithmeticError(f'Windows-side original CSR residual {residual:.6g} exceeds 1e-8')
            self.report.update(response['report'])
            self.report['original_host_csr_relative_residual']=residual
            self.report['bridge_times_s']['rhs_total']=self.report['bridge_times_s'].get('rhs_total',0.)+time.perf_counter()-started
            return answer
        except BaseException:
            self.close()
            raise

    def close(self):
        if self._closed:return
        self._closed=True
        process=self._process
        try:
            if process is not None and process.poll() is None:
                try:
                    process.stdin.write(json.dumps(dict(action='close',nonce=self.nonce))+'\n');process.stdin.flush()
                    process.wait(timeout=3.)
                except (OSError,subprocess.TimeoutExpired):pass
            if process is not None and process.poll() is None:
                if not _terminate_one(self.directory,timeout_s=6.):
                    raise RuntimeError('Owned RF GPU process exit could not be verified')
                process.wait(timeout=5.)
            elif process is not None:
                # A normally reaped WSL launcher plus a closed worker status
                # is sufficient; failures get the independent /proc check.
                status=_read(self.directory/'status.json') if (self.directory/'status.json').exists() else {}
                if process.returncode==0 and status.get('nonce')==self.nonce and status.get('phase')=='closed':
                    _write(self.directory/'exit_verified.json',dict(nonce=self.nonce,
                        worker_sha256=status['worker_sha256'],stopped=True,reason='reaped_normal_service_exit',
                        verified_at_epoch_s=time.time()))
                elif status and not _terminate_one(self.directory,timeout_s=6.):
                    raise RuntimeError('GPU failed service exit is unverified')
                elif not status:
                    # The Popen process is reaped and startup never wrote its
                    # identity, e.g. unavailable WSL or failed interpreter load.
                    _write(self.directory/'exit_verified.json',dict(nonce=self.nonce,
                        worker_sha256=_read(self.directory/'request.json')['worker_sha256'],stopped=True,
                        reason='reaped_launch_failure_before_worker_start',verified_at_epoch_s=time.time()))
            elif (self.directory/'request.json').exists():
                _write(self.directory/'exit_verified.json',dict(nonce=self.nonce,
                    worker_sha256=_read(self.directory/'request.json')['worker_sha256'],stopped=True,
                    reason='launcher_not_started',verified_at_epoch_s=time.time()))
        finally:
            self._heartbeat_end.set()
            if self._heartbeat:self._heartbeat.join(timeout=2.)
            if self._reader:self._reader.join(timeout=1.)
            if process is not None:
                for stream in (process.stdin,process.stdout):
                    if stream:
                        try:stream.close()
                        except OSError:pass

    def __enter__(self):return self
    def __exit__(self,*args):self.close()
    def __del__(self):
        try:self.close()
        except Exception:pass


def factorize(csr,*,threads=1,work_directory=None,max_gpu_memory_bytes=24*1024**3,
              max_gpu_memory_gib=None,check_stop=None,timeout_s=7200.):
    if max_gpu_memory_gib is not None:max_gpu_memory_bytes=int(float(max_gpu_memory_gib)*1024**3)
    if os.name=='nt':
        return WSLFactorization(csr,threads=threads,work_directory=work_directory,
            max_gpu_memory_bytes=max_gpu_memory_bytes,check_stop=check_stop,timeout_s=timeout_s)
    from .rf_cudss_worker import CuDSSFactorization
    work=Path(work_directory or os.environ.get('RF_GPU_WORKDIR') or Path.cwd()).resolve()
    if check_stop:check_stop()
    return CuDSSFactorization(csr,threads=threads,max_gpu_memory_bytes=max_gpu_memory_bytes,
        cache_directory=work/'rf_gpu_jit_cache')
