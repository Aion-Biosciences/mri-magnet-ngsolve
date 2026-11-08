"""Load the isolated cuDSS integration; does not install packages or run a solve."""
import ctypes,json,os
from pathlib import Path

_lib=None
def load():
    global _lib
    if _lib is not None:return _lib
    import ngsolve.gpu as gpu
    if gpu.backend!='cuda' or not gpu.GetGPUDevice().has_float64:
        raise RuntimeError('Real CUDA FP64 device required; no fallback')
    diagnostic_root=Path(__file__).resolve().parents[1]/'diagnostics/coarse'
    diagnostic_root.mkdir(parents=True,exist_ok=True)
    os.environ['NGSOLVE_CUDSS_DIAGNOSTIC_DIR']=str(diagnostic_root)
    _lib=ctypes.CDLL(str(Path(__file__).with_name('libgpu_coarse.so')),mode=ctypes.RTLD_GLOBAL)
    _lib.gpu_coarse_stats_json.restype=ctypes.c_char_p
    return _lib

def stats():return json.loads(load().gpu_coarse_stats_json())
def reset_stats():load().gpu_coarse_reset_stats()
