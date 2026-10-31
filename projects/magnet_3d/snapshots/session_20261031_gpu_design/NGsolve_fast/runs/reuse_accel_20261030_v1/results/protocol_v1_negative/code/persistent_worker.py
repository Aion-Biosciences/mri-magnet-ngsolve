"""One numerical process per retained design, controlled by atomic JSON receipts."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

import psutil

PROTOCOL = 1


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f'.{os.getpid()}.tmp')
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')
    os.replace(temporary, path)


def configuration_identity(root):
    root = Path(root)
    files = ['request.json', 'config/case3d.json', 'config/geometry_template.json',
             'worker_code_manifest.json']
    files += [p.relative_to(root).as_posix() for p in sorted((root/'inputs_2d').rglob('*')) if p.is_file()]
    hashes = {name: hashlib.sha256((root/name).read_bytes()).hexdigest() for name in files}
    return hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()


def validate_sources(root):
    root = Path(root)
    manifest = json.loads((root/'worker_code_manifest.json').read_text())
    for name, expected in manifest['files'].items():
        if Path(name).name != name:
            raise ValueError('Invalid worker source name')
        if hashlib.sha256((root/'code'/name).read_bytes()).hexdigest() != expected:
            raise RuntimeError(f'Worker source identity changed: {name}')


class PersistentWorker:
    """A single synchronous command is outstanding; stdout is never a protocol."""
    def __init__(self, folder, spec, on_start=lambda p: None, on_finish=lambda: None):
        self.folder = Path(folder).resolve()
        self.spec = spec
        self.on_finish = on_finish
        self.process = None
        self.closed = False
        self.sequence = 0
        self.peak = 0
        self.session_id = uuid.uuid4().hex
        self.session = self.folder/'ipc'/self.session_id
        self.session.mkdir(parents=True, exist_ok=False)
        (self.session/'commands').mkdir()
        (self.session/'receipts').mkdir()
        self.identity = configuration_identity(self.folder)
        self.limits = {key: spec[key] for key in ('evaluation_timeout_s', 'max_worker_RSS_gib', 'memory_reserve_gib')}
        atomic_json(self.session/'session.json', dict(protocol=PROTOCOL, session=self.session_id,
                    identity=self.identity, parent_pid=os.getpid(), limits=self.limits))
        env = dict(os.environ)
        env.update(TMPDIR=str(self.folder/'tmp'), XDG_CACHE_HOME=str(self.folder/'cache'),
                   PYTHONDONTWRITEBYTECODE='1', NGSOLVE_SETUP_BACKEND=spec['setup_backend'],
                   NGSOLVE_RESIDENT_CSR='1',
                   OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1', NUMEXPR_NUM_THREADS='1')
        self.log = (self.folder/'logs'/f'persistent_{self.session_id}.log').open('x')
        started = time.monotonic()
        try:
            self.process = subprocess.Popen([sys.executable, '-u', '-B',
                str(self.folder/'code/evaluate_gpu_candidate.py'), '--serve', str(self.session),
                '--setup-backend', spec['setup_backend'], '--adjoint-setup-backend', spec['adjoint_setup_backend']],
                cwd=self.folder, env=env, stdin=subprocess.DEVNULL, stdout=self.log, stderr=subprocess.STDOUT)
            on_start(self.process)
            ready = self._wait(self.session/'ready.json', started)
            if ready.get('session') != self.session_id or ready.get('identity') != self.identity or ready.get('protocol') != PROTOCOL:
                raise RuntimeError('Persistent worker ready identity mismatch')
        except BaseException:
            self.abort()
            raise
        self.startup_s = time.monotonic() - started

    def _guard(self, started):
        try:
            self.peak = max(self.peak, psutil.Process(self.process.pid).memory_info().rss)
        except psutil.NoSuchProcess:
            pass
        if (time.monotonic()-started > self.limits['evaluation_timeout_s'] or
                self.peak > self.limits['max_worker_RSS_gib']*2**30 or
                psutil.virtual_memory().available < self.limits['memory_reserve_gib']*2**30):
            raise RuntimeError(f'Persistent worker resource guard: {self.folder}')

    def _wait(self, path, started):
        while True:
            self._guard(started)
            if path.exists():
                return json.loads(path.read_text())
            fatal = self.session/'fatal.json'
            if fatal.exists():
                raise RuntimeError(f'Persistent worker failed: {json.loads(fatal.read_text())}')
            if self.process.poll() is not None:
                raise RuntimeError(f'Persistent worker exited without a receipt: {self.folder} ({self.process.returncode})')
            time.sleep(.1)

    def run(self, mode):
        if self.closed or mode not in ('field', 'gradient', 'validate-gradient'):
            raise ValueError('Invalid command or closed persistent worker')
        if configuration_identity(self.folder) != self.identity:
            self.abort()
            raise RuntimeError('Prepared configuration changed while its field was retained')
        self.sequence += 1
        started = time.monotonic()
        command = dict(protocol=PROTOCOL, session=self.session_id, identity=self.identity,
                       sequence=self.sequence, mode=mode)
        atomic_json(self.session/'commands'/f'{self.sequence:06d}.json', command)
        try:
            receipt = self._wait(self.session/'receipts'/f'{self.sequence:06d}.json', started)
            if any(receipt.get(k) != v for k, v in command.items()):
                raise RuntimeError('Persistent worker receipt identity mismatch')
            if not receipt.get('complete'):
                raise RuntimeError(f'Unconverged/failed {mode}: {receipt.get("error")}')
            if self.process.poll() is not None:
                raise RuntimeError('Persistent worker exited after numerical command')
        except BaseException:
            self.abort()
            raise
        seconds = time.monotonic()-started+self.startup_s
        self.startup_s = 0.
        return seconds, self.peak

    def abort(self):
        if self.closed:
            return
        self.closed = True
        try:
            if self.process is not None and self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=5)
        finally:
            self.log.close()
            self.on_finish()

    def close(self):
        if self.closed:
            return
        try:
            if self.process.poll() is None:
                self.sequence += 1
                command = dict(protocol=PROTOCOL, session=self.session_id, identity=self.identity,
                               sequence=self.sequence, mode='close')
                atomic_json(self.session/'commands'/f'{self.sequence:06d}.json', command)
                self.process.wait(timeout=30)
                path = self.session/'receipts'/f'{self.sequence:06d}.json'
                receipt = json.loads(path.read_text())
                if not receipt.get('complete') or any(receipt.get(k) != v for k,v in command.items()):
                    raise RuntimeError('Persistent worker close receipt mismatch')
            if self.process.returncode:
                raise RuntimeError(f'Persistent worker exited with status {self.process.returncode}')
        except BaseException:
            self.abort()
            raise
        finally:
            if not self.closed:
                self.closed = True
                self.log.close()
                self.on_finish()
