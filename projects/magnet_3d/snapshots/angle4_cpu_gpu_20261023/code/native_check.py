"""Independent physical-mesh vs reference pullback residual equivalence."""
from types import SimpleNamespace
import ngsolve as ng
from angle_shape import ShapeBenchmark,close,dump
args=SimpleNamespace(tag='native_pullback',model='depth60_coarse_p2',threads=8,mode='native_check')
ng.SetNumThreads(8);b=ShapeBenchmark(args)
try:
    with ng.TaskManager():
        b.setup();b.make_roi();b.prepare_shape();r=b.native_pullback_check();r['memory']=close(b);dump(b.out/'result.json',r)
finally:
    if not b.stop.is_set():close(b)
