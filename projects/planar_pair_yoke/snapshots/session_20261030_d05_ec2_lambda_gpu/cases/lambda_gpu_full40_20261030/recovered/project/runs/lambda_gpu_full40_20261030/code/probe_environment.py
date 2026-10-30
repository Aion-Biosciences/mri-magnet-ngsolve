"""Read-only dependency/device probe; output goes to the prepared run."""
import os
for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[name] = '1'
import json, sys, platform, importlib.metadata, traceback
from pathlib import Path

root = Path(__file__).resolve().parents[1]
info = dict(python=sys.version, platform=platform.platform(), executable=sys.executable)
info['packages'] = {d.metadata['Name']: d.version for d in importlib.metadata.distributions()}
try:
    import ngsolve as ng
    from ngsolve import config
    ng.SetNumThreads(1)
    info.update(ngsolve=ng.__version__, use_cuda=config.USE_CUDA)
    import ngsolve.gpu as gpu
    dev = gpu.GetGPUDevice()
    info.update(backend=gpu.backend, device=dev.name, has_float64=dev.has_float64,
                gpu_symbols=[x for x in dir(gpu) if 'Solver' in x or 'Device' in x])
except Exception:
    info['error'] = traceback.format_exc()
(root/'validation/environment.json').write_text(json.dumps(info, indent=2)+'\n')
print(json.dumps(info, indent=2), flush=True)
if info.get('backend')!='cuda' or not info.get('has_float64') or 'error' in info:
    raise SystemExit('CUDA FP64 environment verification failed; see validation/environment.json')
