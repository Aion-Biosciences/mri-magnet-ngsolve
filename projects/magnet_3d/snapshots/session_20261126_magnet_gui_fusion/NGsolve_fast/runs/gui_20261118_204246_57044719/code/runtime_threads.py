"""Explicit CPU thread policy; does not change BLAS, precision or worker count."""
from pathlib import Path
import json,os
ROOT=Path(__file__).resolve().parents[1]
def selected_threads():
    spec=json.loads((ROOT/'config/experiment.json').read_text())
    threads=int(os.environ.get('NGSOLVE_FAST_THREADS',spec.get('worker_threads',1)))
    if threads not in (1,2,4):raise ValueError('This bounded comparison allows NGSolve1,2,4 threads only')
    assert spec['BLAS_threads']==1 and spec['maximum_concurrent_workers']==1
    return threads
def configure_ngsolve():
    import ngsolve as ng
    threads=selected_threads();ng.SetNumThreads(threads)
    # GetNumThreads reports 1 outside TaskManager, even after SetNumThreads.
    # Verify the actual task team, not the inactive caller context.
    with ng.TaskManager():
        if hasattr(ng,'GetNumThreads'):assert ng.GetNumThreads()==threads
    return threads
