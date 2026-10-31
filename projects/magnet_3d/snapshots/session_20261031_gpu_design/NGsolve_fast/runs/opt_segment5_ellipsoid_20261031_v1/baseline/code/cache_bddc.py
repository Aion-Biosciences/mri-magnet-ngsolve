"""Load the exact BDDC variant retaining symbolic coarse factorization data."""
import ctypes,json
from pathlib import Path

_lib=None
def load():
    global _lib
    if _lib is None:
        import ngsolve
        _lib=ctypes.CDLL(str(Path(__file__).with_name('libcache_bddc.so')),mode=ctypes.RTLD_GLOBAL)
        _lib.cache_bddc_json.restype=ctypes.c_char_p
    return _lib

def stats():
    return json.loads(load().cache_bddc_json())

def reset_stats():
    load().cache_bddc_reset_stats()
