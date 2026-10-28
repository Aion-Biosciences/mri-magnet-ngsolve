import os
import ngsolve as ng
def resource_policy():
    threads=int(os.environ.get('NGS_THREADS','24'))
    if ng.GetNumThreads()!=threads:ng.SetNumThreads(threads)
    return dict(ngsolve_threads=threads,BLAS_threads=1,environment={k:os.environ.get(k) for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS')})
