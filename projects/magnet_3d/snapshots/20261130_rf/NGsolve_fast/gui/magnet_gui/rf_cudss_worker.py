"""Owned GPU factor service for complex RF matrices, using installed cuDSS.

No material law, FEM assembly, preconditioner or physical tolerance is changed.
The full general complex128 CSR is solved; no SPD/Hermitian assumption is made.
NVIDIA's dependency notice is retained in rf_cudss_NOTICE.txt next to this file.
"""
from __future__ import annotations

import argparse
import ctypes as ct
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import re
import signal
import site
import subprocess
import sys
import threading
import time

DEFAULT_CUDSS = '/home/yashiro/.local/share/ngsolve-fast-deps/setup_accel_20261030_v1/nvidia/cu12/lib/libcudss.so.1'
PREFIX = 'RF_CUDSS_RESPONSE '


def file_fingerprint(path):
    path=Path(path).resolve(strict=True)
    value=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(4*1024*1024),b''):value.update(block)
    return dict(path=str(path),bytes=path.stat().st_size,sha256=value.hexdigest())


def runtime_fingerprint():
    """Read-only provenance; no NGSolve/NumPy import or CUDA initialization.

    Package versions alone cannot detect replacing a shared library in-place.
    Hash the actual resolved native dependencies used by this GPU environment.
    The returned record has no timestamp so strict resume comparisons are stable.
    """
    packages={}
    for name in ('ngsolve','netgen-mesher','numpy','scipy','cupy','cupy-cuda12x','cupy-cuda13x',
                 'nvidia-cuda-runtime-cu12','nvidia-cublas-cu12','nvidia-cuda-nvrtc-cu12',
                 'nvidia-nvjitlink-cu12'):
        try:packages[name]=importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:packages[name]=None
    cudss=Path(os.environ.get('RF_CUDSS_LIBRARY',DEFAULT_CUDSS)).resolve(strict=True)
    libraries={cudss}
    for pattern in ('libcudss_mtlayer_gomp.so*',):
        libraries.update(p.resolve(strict=True) for p in cudss.parent.glob(pattern) if p.is_file())
    names=('libcudart.so*','libcublas.so*','libcublasLt.so*','libnvrtc.so*','libnvrtc-builtins.so*','libnvJitLink.so*')
    for package_dir in site.getsitepackages():
        root=Path(package_dir)/'nvidia'
        for name in names:
            libraries.update(p.resolve(strict=True) for p in root.glob('*/lib/'+name) if p.is_file())
    libraries.update(p.resolve(strict=True) for p in Path('/usr/lib/wsl/lib').glob('libcuda.so*') if p.is_file())
    driver=subprocess.run(['nvidia-smi','--query-gpu=driver_version,name','--format=csv,noheader'],
        check=True,capture_output=True,text=True,timeout=10.)
    return dict(format='rf-gpu-runtime/1.0',python_version=sys.version,python_executable=str(Path(sys.executable).resolve()),
        environment_prefix=str(Path(sys.prefix).resolve()),packages=packages,cudss=file_fingerprint(cudss),
        native_libraries=[file_fingerprint(path) for path in sorted(libraries,key=str)],
        driver_devices=sorted(line.strip() for line in driver.stdout.splitlines() if line.strip()),
        cuda_context_created=False,ngsolve_imported=False)


def write_json(path, record):
    temporary = path.with_name(path.name+'.tmp')
    temporary.write_text(json.dumps(record, allow_nan=False), encoding='utf-8')
    os.replace(temporary, path)


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def linux_identity(pid=None):
    """Linux start ticks disambiguate PID reuse; reading /proc does not signal."""
    pid = os.getpid() if pid is None else int(pid)
    try:
        stat = Path('/proc')/str(pid)/'stat'
        tail = stat.read_text().rsplit(')', 1)[1].split()
        boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        return dict(pid=pid, start_ticks=int(tail[19]), process_state=tail[0],linux_boot_id=boot_id)
    except (OSError, ValueError, IndexError):
        return None


def validate_directory(directory, nonce):
    directory = Path(directory).resolve()
    if not re.fullmatch('[0-9a-f]{32}', nonce) or directory.name != nonce or directory.parent.name != 'rf_gpu':
        raise ValueError('Invalid owned RF GPU directory or nonce')
    request = read_json(directory/'request.json')
    if request.get('nonce') != nonce:
        raise ValueError('GPU request nonce does not match directory')
    worker = Path(request['worker_linux_path']).resolve()
    if worker != Path(__file__).resolve():
        raise ValueError('GPU request does not name this worker snapshot')
    actual_hash = hashlib.sha256(worker.read_bytes()).hexdigest()
    if request['worker_sha256'] != actual_hash:
        raise ValueError('GPU worker snapshot hash mismatch')
    return directory, request


def owns_process(directory, request, status):
    if status.get('nonce') != request['nonce'] or status.get('worker_sha256') != request['worker_sha256']:
        raise ValueError('GPU status ownership mismatch')
    identity = linux_identity(status.get('pid', -1))
    if identity is None or identity['process_state'] == 'Z':
        return False
    if identity['start_ticks'] != status.get('start_ticks') or identity['linux_boot_id']!=status.get('linux_boot_id'):
        # A reused PID or restarted WSL kernel is proof that the OLD owned
        # process is absent. Never signal the replacement process.
        return False
    wanted = [request['worker_linux_path'].encode(), b'--serve', str(directory).encode(), b'--nonce', request['nonce'].encode()]
    # During exit Linux may clear cmdline before /proc/stat reports zombie.
    # Retry that transient state; never infer ownership from PID alone.
    for attempt in range(10):
        try:cmd = (Path('/proc')/str(identity['pid'])/'cmdline').read_bytes().split(b'\0')
        except FileNotFoundError:return False
        if all(value in cmd for value in wanted):return True
        after=linux_identity(identity['pid'])
        if after is None or after['process_state']=='Z' or after['start_ticks']!=identity['start_ticks'] or after['linux_boot_id']!=identity['linux_boot_id']:
            return False
        time.sleep(.025)
    raise ValueError(f'GPU command line does not match the owned worker: expected {wanted!r}, observed {cmd!r}')


def terminate_owned(directory, nonce, timeout_s=5.):
    directory, request = validate_directory(directory, nonce)
    try:
        status = read_json(directory/'status.json')
    except FileNotFoundError:
        # A service that has never reached startup must be checked by its
        # Windows Popen owner. An absent status alone does not prove exit.
        return dict(stopped=False, reason='service_identity_not_written')
    if not owns_process(directory, request, status):
        return dict(stopped=True, reason='owned_process_absent')
    pid = int(status['pid'])
    (directory/'STOP').write_text('owned cancellation', encoding='utf-8')
    for sig, delay in ((signal.SIGTERM, min(2., timeout_s/2)), (signal.SIGKILL, max(1., timeout_s/2))):
        if not owns_process(directory, request, status):
            return dict(stopped=True, reason='owned_process_exited')
        os.kill(pid, sig)
        until = time.monotonic()+delay
        while time.monotonic() < until:
            if not owns_process(directory, request, status):
                return dict(stopped=True, reason='owned_process_exited')
            time.sleep(.05)
    return dict(stopped=not owns_process(directory, request, status), reason='termination_checked')


class CuDSSFactorization:
    """One complex128 GENERAL factorization; serial repeated RHS reuse."""
    def __init__(self, csr, *, threads=1, max_gpu_memory_bytes=24*1024**3,
                 cache_directory=None, phase_callback=None, library_path=None):
        import numpy as np
        self.np = np
        self.a = csr.astype(np.complex128, copy=True).tocsr()
        self.a.sum_duplicates(); self.a.sort_indices()
        self.n = self.a.shape[0]
        if self.n < 1 or self.a.shape != (self.n, self.n) or self.n >= 2**31 or self.a.nnz >= 2**31:
            raise ValueError('cuDSS requires a nonempty square int32-indexed CSR')
        if not np.isfinite(self.a.data).all():
            raise ValueError('Nonfinite CSR data')
        if isinstance(threads, bool) or not isinstance(threads, int) or not 1 <= threads <= 32:
            raise ValueError('cuDSS host threads must be in 1..32')
        self._closed = False; self.buffers = []; self.matrices = []
        self.handle = ct.c_void_p(); self.config = ct.c_void_p(); self.data = ct.c_void_p()
        self.callback = phase_callback or (lambda phase, report: None)
        self.limit = int(max_gpu_memory_bytes)
        if self.limit <= 0: raise ValueError('A positive GPU memory limit is required')
        self.report = dict(backend='cudss', precision='complex128', matrix_type='GENERAL',
            cpu_numeric_fallback=False, fp64_emulation=False, downcast_factors=False,
            host_threads=threads, n=self.n, nnz=self.a.nnz, rhs_solves=0,
            max_gpu_memory_bytes=self.limit, times_s={})
        started = time.perf_counter()
        try:
            self._bind(library_path or os.environ.get('RF_CUDSS_LIBRARY', DEFAULT_CUDSS))
            self._check(self.create(ct.byref(self.handle)), 'create')
            if cache_directory is not None:
                cache = Path(cache_directory).resolve(); cache.mkdir(parents=True, exist_ok=True)
                self._check(self.jit_dir(self.handle, str(cache).encode()), 'JIT cache directory')
            self._check(self.config_create(ct.byref(self.config)), 'config create')
            self._check(self.data_create(self.handle, ct.byref(self.data)), 'data create')
            # Exact double arithmetic: no emulation, no factor downcast, no
            # hidden host numeric factorization or diagonal perturbation.
            for key, value, kind in ((11,0,ct.c_int),(15,0,ct.c_int),(26,0,ct.c_int),
                                     (28,0,ct.c_int),(14,threads,ct.c_int),(5,3,ct.c_int),(9,0.,ct.c_double)):
                val = kind(value)
                self._check(self.config_set(self.config,key,ct.byref(val),ct.sizeof(val)), 'config '+str(key))
            if threads > 1:
                layer = str(Path(self.library_path).with_name('libcudss_mtlayer_gomp.so.1'))
                self._check(self.thread_layer(self.handle, layer.encode()), 'host threading layer')
            inputs = self.a.nnz*(16+4)+(self.n+1)*4+self.n*32
            free, total = self.memory_info()
            if inputs > self.limit or inputs > free:
                raise MemoryError('cuDSS input buffers exceed GPU memory limit')
            self.report.update(device_free_before_bytes=free, device_total_bytes=total, input_device_bytes=inputs)
            t = time.perf_counter()
            rows = self._upload(self.a.indptr.astype(np.int32)); columns = self._upload(self.a.indices.astype(np.int32))
            values = self._upload(self.a.data)
            self.rhs_device = self._upload(np.zeros(self.n, dtype=np.complex128))
            self.solution_device = self._upload(np.zeros(self.n, dtype=np.complex128))
            self.matrix = ct.c_void_p(); self.x_matrix = ct.c_void_p(); self.b_matrix = ct.c_void_p()
            self._check(self.csr_create(ct.byref(self.matrix),self.n,self.n,self.a.nnz,rows,None,columns,values,10,10,5,0,0,0), 'CSR')
            self.matrices.append(self.matrix)
            for target, buffer in ((self.x_matrix,self.solution_device),(self.b_matrix,self.rhs_device)):
                self._check(self.dn_create(ct.byref(target),self.n,1,self.n,buffer,5,0), 'dense RHS')
                self.matrices.append(target)
            self.report['times_s']['matrix_upload'] = time.perf_counter()-t
            self._phase(3, 'analysis')
            estimates = (ct.c_int64*16)(); written = ct.c_size_t()
            self._check(self.data_get(self.handle,self.data,13,estimates,ct.sizeof(estimates),ct.byref(written)), 'memory estimates')
            self.report['memory_estimates_bytes'] = dict(permanent_device=int(estimates[0]), peak_device=int(estimates[1]),
                permanent_host=int(estimates[2]), peak_host=int(estimates[3]), state=int(estimates[6]))
            # Estimates exclude our matrix/RHS storage. Refuse before numeric LU
            # if the requested budget or actually free GPU capacity is exceeded.
            required = int(estimates[1])+inputs
            self.report['estimated_total_gpu_peak_bytes'] = required
            if required > self.limit or required > free:
                raise MemoryError(f'cuDSS estimated GPU peak {required} exceeds budget/free memory')
            self._phase(4, 'factorization')
            self.report['times_s']['factorization_total'] = time.perf_counter()-started
        except BaseException:
            self.close()
            raise

    def _bind(self, path):
        P=ct.c_void_p; I=ct.c_int; L=ct.c_int64; Z=ct.c_size_t
        self.library_path = path
        runtime = ct.CDLL('libcudart.so.12'); dss = ct.CDLL(path)
        self.runtime=runtime; self.library=dss
        def bind(lib, name, args):
            fn=getattr(lib,name); fn.argtypes=args; fn.restype=I; return fn
        self.malloc=bind(runtime,'cudaMalloc',[ct.POINTER(P),Z]); self.free=bind(runtime,'cudaFree',[P])
        self.copy=bind(runtime,'cudaMemcpy',[P,P,Z,I]); self.sync=bind(runtime,'cudaDeviceSynchronize',[])
        self.mem_info=bind(runtime,'cudaMemGetInfo',[ct.POINTER(Z),ct.POINTER(Z)])
        self.create=bind(dss,'cudssCreate',[ct.POINTER(P)]); self.destroy=bind(dss,'cudssDestroy',[P])
        self.config_create=bind(dss,'cudssConfigCreate',[ct.POINTER(P)]); self.config_destroy=bind(dss,'cudssConfigDestroy',[P])
        self.config_set=bind(dss,'cudssConfigSet',[P,I,P,Z]); self.data_create=bind(dss,'cudssDataCreate',[P,ct.POINTER(P)])
        self.data_destroy=bind(dss,'cudssDataDestroy',[P,P]); self.data_get=bind(dss,'cudssDataGet',[P,P,I,P,Z,ct.POINTER(Z)])
        self.csr_create=bind(dss,'cudssMatrixCreateCsr',[ct.POINTER(P),L,L,L,P,P,P,P,I,I,I,I,I,I])
        self.dn_create=bind(dss,'cudssMatrixCreateDn',[ct.POINTER(P),L,L,L,P,I,I])
        self.matrix_destroy=bind(dss,'cudssMatrixDestroy',[P]); self.execute=bind(dss,'cudssExecute',[P,I,P,P,P,P,P])
        self.jit_dir=bind(dss,'cudssSetJitCacheDir',[P,ct.c_char_p]); self.thread_layer=bind(dss,'cudssSetThreadingLayer',[P,ct.c_char_p])
        get_property=bind(dss,'cudssGetProperty',[I,ct.POINTER(I)])
        version=[]
        for part in range(3):
            v=I(); self._check(get_property(part,ct.byref(v)), 'version'); version.append(v.value)
        if version[:2] != [1,0]:
            raise RuntimeError('RF cuDSS adapter verified for API 1.0 only, installed '+str(version))
        self.report['cudss_version']='.'.join(map(str,version))

    @staticmethod
    def _check(status, phase):
        if status: raise RuntimeError(f'CUDA/cuDSS {phase} failed: status {status}')

    def memory_info(self):
        free=ct.c_size_t(); total=ct.c_size_t()
        self._check(self.mem_info(ct.byref(free),ct.byref(total)), 'memory info')
        return free.value,total.value

    def _upload(self, array):
        pointer=ct.c_void_p(); self._check(self.malloc(ct.byref(pointer),array.nbytes),'allocation')
        self.buffers.append(pointer)
        self._check(self.copy(pointer,ct.c_void_p(array.ctypes.data),array.nbytes,1),'host to GPU')
        return pointer

    def _phase(self, phase, label):
        self.callback(label,self.report)
        started=time.perf_counter()
        self._check(self.execute(self.handle,phase,self.config,self.data,self.matrix,self.x_matrix,self.b_matrix),label)
        self._check(self.sync(),label+' synchronize')
        info=ct.c_int(); written=ct.c_size_t()
        self._check(self.data_get(self.handle,self.data,0,ct.byref(info),ct.sizeof(info),ct.byref(written)),label+' info')
        if info.value: raise ArithmeticError(f'cuDSS {label} device-side failure {info.value}')
        self.report['times_s'][label]=self.report['times_s'].get(label,0.)+time.perf_counter()-started

    def solve(self, rhs):
        np=self.np
        if self._closed: raise RuntimeError('cuDSS factorization is closed')
        rhs=np.asarray(rhs,dtype=np.complex128)
        if rhs.ndim==2:
            return np.column_stack([self.solve(rhs[:,i]) for i in range(rhs.shape[1])])
        if rhs.shape!=(self.n,) or not np.isfinite(rhs).all():
            raise ValueError('Expected finite complex RHS of matching dimension')
        rhs=np.ascontiguousarray(rhs); answer=np.empty_like(rhs)
        started=time.perf_counter()
        self._check(self.copy(self.rhs_device,ct.c_void_p(rhs.ctypes.data),rhs.nbytes,1),'RHS upload')
        self._phase(1008,'solve')
        self._check(self.copy(ct.c_void_p(answer.ctypes.data),self.solution_device,answer.nbytes,2),'solution download')
        self.report['times_s']['rhs_total']=self.report['times_s'].get('rhs_total',0.)+time.perf_counter()-started
        self.report['rhs_solves']+=1
        residual=float(np.linalg.norm(self.a@answer-rhs)/max(np.linalg.norm(rhs),1e-300))
        self.report['last_relative_residual']=residual
        if not np.isfinite(answer).all() or not np.isfinite(residual) or residual>1e-8:
            raise ArithmeticError(f'cuDSS true CSR residual {residual:.6g} exceeds 1e-8')
        return answer

    def close(self):
        if getattr(self,'_closed',True): return
        self._closed=True
        # Cleanup attempts every owned resource even after an earlier failure.
        for p in self.matrices:
            if p.value: self.matrix_destroy(p)
        self.matrices=[]
        if self.data.value: self.data_destroy(self.handle,self.data); self.data=ct.c_void_p()
        if self.config.value: self.config_destroy(self.config); self.config=ct.c_void_p()
        if self.handle.value: self.destroy(self.handle); self.handle=ct.c_void_p()
        for p in self.buffers: self.free(p)
        self.buffers=[]

    def __enter__(self): return self
    def __exit__(self,*args): self.close()
    def __del__(self):
        try: self.close()
        except Exception: pass


def serve(directory, nonce):
    directory, request=validate_directory(directory,nonce)
    identity=linux_identity()
    if identity is None: raise RuntimeError('Linux process identity is unavailable')
    status=dict(format='rf_gpu_bridge_status/1.0',nonce=nonce,worker_sha256=request['worker_sha256'],
        worker_linux_path=request['worker_linux_path'],**identity,phase='starting',rss_bytes=0,
        gpu_process_used_bytes=None,gpu_memory_scope='device-wide; not process allocation',
        device_free_memory_bytes=None,device_total_memory_bytes=None)
    lock=threading.Lock(); ending=threading.Event(); factor=None
    def update(phase=None):
        with lock:
            if phase is not None: status['phase']=phase
            status['updated_at_epoch_s']=time.time()
            try: status['rss_bytes']=int(Path('/proc/self/statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')
            except (OSError,ValueError): pass
            write_json(directory/'status.json',dict(status))
    def watchdog():
        while not ending.wait(.5):
            reason=None
            if (directory/'STOP').exists() or (directory.parent.parent/'STOP').exists(): reason='cancelled'
            try:
                heartbeat=read_json(directory/'parent_heartbeat.json')
                if heartbeat.get('nonce')!=nonce: reason='heartbeat_identity_mismatch'
                elif time.time()-float(heartbeat['epoch_s'])>float(request['heartbeat_timeout_s']): reason='parent_heartbeat_expired'
            except (OSError,ValueError,KeyError): reason='parent_heartbeat_unavailable'
            if reason:
                update(reason)
                # ctypes CDLL releases the GIL, including during long native LU.
                # Process exit destroys this process's CUDA context and factors.
                os._exit(143)
            update()
    def phase_callback(phase,report):
        with lock:
            status['numerical_phase']=phase
            if factor is not None:
                try:
                    free,total=factor.memory_info();status.update(device_free_memory_bytes=free,device_total_memory_bytes=total)
                except Exception: pass
        update(phase)
    def respond(value):
        print(PREFIX+json.dumps(value,allow_nan=False),flush=True)
    update(); thread=threading.Thread(target=watchdog,daemon=True);thread.start()
    try:
        import numpy as np
        from scipy.sparse import csr_matrix
        with np.load(directory/'matrix.npz',allow_pickle=False) as arrays:
            matrix=csr_matrix((arrays['values'],arrays['indices'],arrays['indptr']),shape=tuple(arrays['shape']))
        factor=CuDSSFactorization(matrix,threads=request['threads'],max_gpu_memory_bytes=request['max_gpu_memory_bytes'],
            cache_directory=directory/'jit_cache',phase_callback=phase_callback)
        free,total=factor.memory_info()
        with lock: status.update(device_free_memory_bytes=free,device_total_memory_bytes=total)
        update('ready');respond(dict(kind='ready',report=factor.report))
        for line in sys.stdin:
            command=json.loads(line)
            if command.get('nonce')!=nonce: raise ValueError('GPU command nonce mismatch')
            if command.get('action')=='close': break
            index=command.get('index')
            if command.get('action')!='solve' or isinstance(index,bool) or not isinstance(index,int) or index<0:
                raise ValueError('Invalid GPU solve command')
            rhs=np.load(directory/f'rhs_{index}.npy',allow_pickle=False)
            answer=factor.solve(rhs)
            np.save(directory/f'solution_{index}.npy',answer,allow_pickle=False)
            update('ready');respond(dict(kind='solved',index=index,report=factor.report))
    except BaseException as error:
        update('failed');respond(dict(kind='error',error=type(error).__name__+': '+str(error)))
        return 1
    finally:
        if factor is not None: factor.close()
        ending.set();thread.join(timeout=2);update('closed')
    return 0


def main():
    parser=argparse.ArgumentParser()
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--serve');group.add_argument('--terminate');group.add_argument('--probe')
    group.add_argument('--runtime-fingerprint',action='store_true')
    parser.add_argument('--nonce');parser.add_argument('--timeout',type=float,default=5.)
    args=parser.parse_args()
    if args.runtime_fingerprint:
        print(PREFIX+json.dumps(runtime_fingerprint()),flush=True)
        return 0
    if not args.nonce:parser.error('--nonce is required for GPU service operations')
    if args.serve:return serve(args.serve,args.nonce)
    if args.terminate:
        result=terminate_owned(args.terminate,args.nonce,args.timeout)
    else:
        directory,request=validate_directory(args.probe,args.nonce)
        try: result=dict(alive=owns_process(directory,request,read_json(directory/'status.json')))
        except FileNotFoundError: result=dict(alive=None,reason='service_identity_not_written')
    print(PREFIX+json.dumps(result),flush=True)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
