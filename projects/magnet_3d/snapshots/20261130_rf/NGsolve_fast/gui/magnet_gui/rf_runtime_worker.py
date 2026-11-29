"""Record the actual isolated RF runtime before importing its numerical code."""
from __future__ import annotations

import importlib.metadata
import os
from pathlib import Path
import platform
import runpy
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from magnet_gui.jobs import read, write
from magnet_gui.rf_results import utc
from magnet_gui.rf_resources import resource_settings


def runtime_record(design):
    packages = {}
    for name in ('ngsolve', 'netgen-mesher', 'numpy', 'scipy', 'psutil', 'mkl',
                 'intel-openmp', 'cupy-cuda12x', 'nvidia-cudss-cu12'):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    numerics = design.get('numerics', {})
    record = dict(format='magnet-rf-worker-runtime/1.0', created_at=utc(),
        python_executable=str(Path(sys.executable).resolve()), python_version=sys.version,
        platform=platform.platform(), packages=packages, resource_limits=resource_settings(design),
        requested_backend=numerics.get('backend', 'cpu'),
        requested_linear_backend=numerics.get('linear_backend'),
        backend_note='Requested backend only; actual factorization and fallback are recorded by each solve',
        environment={key:os.environ.get(key) for key in (
            'OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS',
            'OMP_DYNAMIC','MKL_DYNAMIC','RF_NGSOLVE_THREADS')})
    if numerics.get('backend') == 'gpu' or numerics.get('linear_backend') == 'cudss':
        try:
            from magnet_gui.rf_gpu_backend import runtime_fingerprint
            record['requested_gpu_runtime'] = dict(available=True,
                fingerprint=runtime_fingerprint(os.environ.get('RF_JOB_RUN'), timeout_s=45.))
        except Exception as error:
            # An explicitly configured CPU fallback may still run. An unknown
            # GPU environment can never qualify for strict cache resumption.
            record['requested_gpu_runtime'] = dict(available=False,
                error=type(error).__name__+': '+str(error))
    return record


def run(run_directory):
    run_directory = Path(run_directory).resolve()
    request = read(run_directory/'config/rf_request.json', {})
    action = request.get('action')
    if action not in ('solve_device', 'optimize_device'):
        raise ValueError('RF runtime entry is restricted to the actual-device worker')
    design = read(run_directory/'rf_design.json', {})['design']
    write(run_directory/'validation/rf_worker_runtime.json', runtime_record(design))
    module = 'rf_optimization_worker' if action == 'optimize_device' else 'rf_device_worker'
    sys.argv = [str(Path(__file__).with_name(module+'.py')), str(run_directory)]
    runpy.run_module('magnet_gui.'+module, run_name='__main__')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('usage: rf_runtime_worker.py <prepared-run>')
    run(sys.argv[1])
