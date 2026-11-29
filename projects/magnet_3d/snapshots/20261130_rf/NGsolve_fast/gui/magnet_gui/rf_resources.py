"""RF-only execution limits and measured process-tree memory.

The local smoke profile remains serial. Workstation parallelism belongs to
one RF worker; OpenBLAS/NumExpr remain serial while NGSolve and MKL receive
the explicitly selected thread budget. This module never imports NGSolve.
"""
from __future__ import annotations

import math
import os
from pathlib import Path
import sys
import time


def resource_settings(design=None):
    n = (design or {}).get('numerics', {})
    profile = n.get('profile', 'local')
    threads = n.get('worker_threads', 1)
    blas = n.get('blas_threads', 1)
    memory = n.get('max_memory_gib', 24.)
    if profile not in ('local', 'workstation'):
        raise ValueError('RF resource profile must be local or workstation')
    if isinstance(threads, bool) or not isinstance(threads, int) or not 1 <= threads <= 32:
        raise ValueError('RF worker thread budget must be an integer in 1..32')
    if isinstance(blas, bool) or blas != 1:
        raise ValueError('RF OpenBLAS thread count must remain 1')
    if profile == 'local' and threads != 1:
        raise ValueError('The local RF smoke profile is serial')
    if (isinstance(memory, bool) or not isinstance(memory, (int, float)) or
            not math.isfinite(memory) or not 1. <= memory <= 512.):
        raise ValueError('RF memory budget must be finite and in 1..512 GiB')
    return dict(profile=profile, worker_processes=1, ngsolve_threads=threads,
                mkl_threads=threads, openblas_threads=1, numexpr_threads=1,
                max_memory_gib=float(memory), max_memory_bytes=int(memory*1024**3),
                memory_accounting='sum(max(RSS, private_commit_if_available)) for RF worker and owned descendants',
                memory_limit_kind='sampled_host_watchdog_not_OS_allocation_limit',
                memory_sample_interval_seconds=.5,
                external_memory_scope='WSL worker RSS must be supplied separately; device-wide GPU use is not per-job allocation')


def worker_environment(base, root, limits, *, run=None):
    result = dict(base)
    result.update(OMP_NUM_THREADS=str(limits['ngsolve_threads']),
        MKL_NUM_THREADS=str(limits['mkl_threads']), OPENBLAS_NUM_THREADS='1',
        NUMEXPR_NUM_THREADS='1', OMP_DYNAMIC='FALSE', MKL_DYNAMIC='FALSE',
        PYTHONDONTWRITEBYTECODE='1', RF_WORKSPACE_ROOT=str(Path(root).resolve()),
        RF_NGSOLVE_THREADS=str(limits['ngsolve_threads']))
    if run is not None:
        result['RF_JOB_RUN'] = str(Path(run).resolve())
    return result


def worker_python(root, action, environment=None):
    """Keep reference validation/DC in their existing interpreter."""
    if action not in ('solve_device', 'optimize_device'):
        return sys.executable
    environment = os.environ if environment is None else environment
    override = environment.get('RF_WORKER_PYTHON')
    if override:
        path = Path(override).expanduser()
        if not path.is_absolute() or not path.is_file():
            raise ValueError('RF_WORKER_PYTHON must be an existing absolute executable path')
        return str(path.resolve())
    directory = Path(root).resolve()/'.venv-rf'
    candidates = (directory/'Scripts/python.exe', directory/'bin/python')
    return str(next((p for p in candidates if p.is_file()), Path(sys.executable)))


class ProcessTreeMemory:
    """Track only the launched process and descendants captured by identity.

    RSS can double-count shared pages. On Windows private committed memory is
    also checked, so paging does not disguise a large native allocation. The
    original GUI/server process is deliberately outside this worker budget.
    """
    def __init__(self, process):
        import psutil
        self.process = process
        self.parent = psutil.Process(process.pid)
        self.parent_created = self.parent.create_time()
        self._descendants = {}
        self.peak_bytes = 0
        self.samples = 0

    @property
    def descendants(self):
        return tuple(self._descendants.values())

    def sample(self):
        import psutil
        rows = []
        try:
            if self.parent.is_running():
                for child in self.parent.children(recursive=True):
                    try:
                        self._descendants[(child.pid, child.create_time())] = child
                    except psutil.NoSuchProcess:
                        pass
        except psutil.NoSuchProcess:
            pass
        processes = {(self.parent.pid, self.parent_created): self.parent,
                     **self._descendants}
        for (_, created), process in processes.items():
            try:
                if not process.is_running():
                    continue
                info = process.memory_info()
                rss = int(info.rss)
                private = getattr(info, 'private', None)
                private = int(private) if private is not None else None
                accounted = max(rss, private or 0)
                rows.append(dict(pid=process.pid, created_time=created, rss_bytes=rss,
                                 private_commit_bytes=private, accounted_bytes=accounted))
            except psutil.NoSuchProcess:
                continue
            # AccessDenied is not a zero-memory measurement. Propagate so the
            # host stops the run rather than silently dropping its budget.
        total = sum(row['accounted_bytes'] for row in rows)
        self.peak_bytes = max(self.peak_bytes, total)
        self.samples += 1
        return dict(accounted_bytes=total, peak_accounted_bytes=self.peak_bytes,
                    rss_bytes=sum(row['rss_bytes'] for row in rows), sample_count=self.samples,
                    processes=rows, scope='RF worker and captured local descendants',
                    gpu_vram_included=False, wsl_worker_rss_included=False)


def external_memory(run, *, now=None, max_age_seconds=5., startup_grace_seconds=30.):
    """Add fresh Linux worker RSS; Windows wsl.exe RSS does not cover it.

    A cold WSL bridge has 30 seconds to publish its first identity/measurement.
    A stopped bridge contributes zero only with nonce/hash-matched exit proof.
    Device-wide CUDA free/total is reported separately, never charged to a job.
    """
    from .jobs import read
    root = Path(run)/'rf_gpu'
    now = time.time() if now is None else now
    rows = []
    if not root.exists():
        return dict(rss_bytes=0, processes=[], scope='no external RF bridge')
    if root.is_symlink():
        raise RuntimeError('RF GPU memory directory may not be a symbolic link')
    for directory in sorted(root.iterdir()):
        if not directory.is_dir():
            continue
        # CSR staging directories are still local-only allocations. The GPU
        # bridge becomes observable only when atomically renamed to its nonce.
        if len(directory.name) != 32 or any(c not in '0123456789abcdef' for c in directory.name):
            continue
        if directory.is_symlink():
            raise RuntimeError('RF GPU service directory may not be a symbolic link')
        request_path = directory/'request.json'
        if not request_path.exists():
            if now-directory.stat().st_mtime > startup_grace_seconds:
                raise RuntimeError('RF GPU bridge request identity is unavailable')
            continue
        request = read(request_path, {})
        nonce = directory.name
        sha = request.get('worker_sha256')
        if (request.get('format') != 'rf_gpu_bridge_request/1.0' or
                request.get('nonce') != nonce or len(nonce) != 32 or
                any(c not in '0123456789abcdef' for c in nonce) or not isinstance(sha, str) or
                len(sha) != 64 or any(c not in '0123456789abcdef' for c in sha)):
            raise RuntimeError('RF GPU bridge request identity is invalid')
        proof = read(directory/'exit_verified.json', {})
        if proof.get('stopped') is True and proof.get('nonce') == nonce and proof.get('worker_sha256') == sha:
            continue
        status = read(directory/'status.json', {})
        if not status and now-request_path.stat().st_mtime <= startup_grace_seconds:
            continue
        if (status.get('format') != 'rf_gpu_bridge_status/1.0' or
                status.get('nonce') != nonce or status.get('worker_sha256') != sha or
                status.get('worker_linux_path') != request.get('worker_linux_path')):
            raise RuntimeError('RF GPU bridge memory identity is unavailable or changed')
        stamp, rss = status.get('updated_at_epoch_s'), status.get('rss_bytes')
        if (isinstance(stamp, bool) or not isinstance(stamp, (float, int)) or not math.isfinite(stamp) or
                not -1. <= now-stamp <= max_age_seconds):
            raise RuntimeError('RF GPU bridge memory heartbeat is stale')
        if isinstance(rss, bool) or not isinstance(rss, int) or rss < 0:
            raise RuntimeError('RF GPU bridge memory measurement is invalid')
        for key in ('pid', 'start_ticks'):
            value = status.get(key)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise RuntimeError('RF GPU bridge process identity is invalid')
        rows.append(dict(nonce=nonce, pid=status.get('pid'), start_ticks=status.get('start_ticks'),
                         linux_boot_id=status.get('linux_boot_id'),
                         rss_bytes=rss, updated_at_epoch_s=stamp, phase=status.get('phase'),
                         device_free_memory_bytes=status.get('device_free_memory_bytes'),
                         device_total_memory_bytes=status.get('device_total_memory_bytes'),
                         gpu_memory_scope='device-wide; not per-job allocation'))
    return dict(rss_bytes=sum(row['rss_bytes'] for row in rows), processes=rows,
                scope='sum of fresh owned Linux worker RSS; excludes WSL VM overhead and filesystem cache')
