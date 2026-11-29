"""Explicit RF linear backends, bounded thread contexts, and timing evidence.

No solver is selected by NGSolve's process-wide default inverse. The RF
algebraic residual and physical power gates remain in the caller. A permitted
fallback is recorded rather than reported as acceleration on the requested
device. GPU adapters receive a checked full, reduced CSR matrix.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import importlib
import inspect
import os
import time
import numpy as np

BACKENDS = ('umfpack', 'pardiso', 'cudss')
ORDERINGS = ('minimum_degree', 'metis', 'parallel_metis')
_execution = ContextVar('rf_linear_execution', default=None)


def _settings(design=None, **overrides):
    numerics = (design or {}).get('numerics', {})
    defaults = dict(linear_backend='umfpack', worker_threads=1,
                    fallback_backend=None, linear_ordering='metis', max_gpu_memory_gib=24.)
    settings = {key: overrides.get(key) if overrides.get(key) is not None else
                numerics.get(key, value) for key, value in defaults.items()}
    if settings['linear_backend'] not in BACKENDS:
        raise ValueError('Unsupported RF linear backend')
    if settings['fallback_backend'] not in (None, 'umfpack', 'pardiso'):
        raise ValueError('RF fallback must be an explicitly selected CPU backend')
    if settings['linear_ordering'] not in ORDERINGS:
        raise ValueError('Unsupported RF sparse ordering')
    threads = settings['worker_threads']
    if isinstance(threads, bool) or not isinstance(threads, int) or not 1 <= threads <= 32:
        raise ValueError('RF worker threads must be an integer in 1..32')
    gpu_memory = settings['max_gpu_memory_gib']
    if isinstance(gpu_memory, bool) or not isinstance(gpu_memory,(int,float)) or not np.isfinite(gpu_memory) or not 1 <= gpu_memory <= 192:
        raise ValueError('RF GPU memory budget must be finite in 1..192 GiB')
    return settings


@contextmanager
def execution_context(design=None, *, check_stop=None, **overrides):
    """NGSolve assembly and the official MKL adapter share one thread budget."""
    import ngsolve as ng
    settings = _settings(design, **overrides)
    previous = _execution.get()
    if previous is not None:
        if any(settings[k] != previous[k] for k in settings):
            raise RuntimeError('Nested RF execution cannot change its thread/backend budget')
        yield previous
        return
    previous_threads = ng.GetNumThreads()
    ng.SetNumThreads(settings['worker_threads'])
    try:
        with ng.TaskManager():
            actual = ng.GetNumThreads()
            if actual != settings['worker_threads']:
                raise RuntimeError('Active NGSolve TaskManager has a different RF thread budget')
            context = dict(settings, actual_ngsolve_threads=actual, factorizations=[],
                           _check_stop=check_stop,
                           numpy_blas_environment={key: os.environ.get(key) for key in
                               ('OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'OMP_NUM_THREADS')})
            token = _execution.set(context)
            try:
                yield context
            finally:
                _execution.reset(token)
    finally:
        ng.SetNumThreads(previous_threads)


def with_rf_execution(function):
    """Preserve the public signature while giving all nested solves one scope."""
    signature = inspect.signature(function)
    @wraps(function)
    def wrapped(*args, **kwargs):
        bound = signature.bind(*args, **kwargs)
        with execution_context(bound.arguments.get('design'), check_stop=bound.arguments.get('check_stop'), **{
            key: bound.arguments.get(key) for key in
            ('linear_backend', 'worker_threads', 'fallback_backend', 'linear_ordering')}):
            return function(*args, **kwargs)
    return wrapped


def execution_report():
    context = _execution.get()
    if context is None:
        return dict(linear_backend='umfpack', worker_threads=1, factorizations=[])
    # Metadata consists only of scalar/list/dict values; never capture native
    # matrix or factorization objects in a saved result.
    import copy
    return copy.deepcopy({key:value for key,value in context.items() if not key.startswith('_')})


def capabilities():
    import ngsolve as ng
    available = dict(umfpack=bool(getattr(ng.config, 'USE_UMFPACK', False)), pardiso=False,
                     cudss=False, ngsolve_version=ng.__version__)
    try:
        module = importlib.import_module('ngsolve.solvers.mkl_pardiso')
        available['pardiso'] = bool(module._pardiso is not None and module._mkl_free_buffers is not None)
    except (ImportError, AttributeError):
        available['pardiso'] = bool(getattr(ng.config, 'USE_MKL', False) or getattr(ng.config, 'USE_PARDISO', False))
    # A GPU bridge may be present without an available device. Its explicit
    # capability probe is owned by the adapter, not guessed from its filename.
    try:
        gpu = importlib.import_module('.rf_gpu_backend', __package__)
        if hasattr(gpu, 'capabilities'):
            available['gpu'] = gpu.capabilities()
            available['cudss'] = bool(available['gpu'].get('available'))
    except (ImportError, OSError, RuntimeError) as error:
        available['gpu_error'] = str(error)
    return available


def reduced_csr(matrix, freedofs):
    """Full CSR on free DOFs, independently checked against NGSolve's matvec.

    NGSolve usually exposes full storage here. If a symmetric-storage matrix
    exposes one triangle, use transpose (not conjugate transpose). The random
    deterministic check rejects an incompatible representation.
    """
    from scipy.sparse import coo_matrix, diags
    free = np.asarray(list(freedofs), dtype=bool)
    if free.shape != (matrix.height,) or matrix.width != matrix.height or not free.any():
        raise ValueError('RF factorization requires a nonempty square free-DOF system')
    rows, columns, values = matrix.COO()
    csr = coo_matrix((np.asarray(values, dtype=np.complex128),
                     (np.asarray(rows), np.asarray(columns))), shape=(matrix.height, matrix.width)).tocsr()
    csr.sum_duplicates(); csr.sort_indices()
    if not np.isfinite(csr.data).all():
        raise ValueError('RF matrix contains nonfinite coefficients')
    indices = np.flatnonzero(free)
    reduced = csr[indices][:, indices].tocsr()
    # Validate only the free system actually sent to the GPU, with zero fixed
    # coefficients. This also covers nonzero prescribed data already in RHS.
    vector = matrix.CreateColVector()
    target = matrix.CreateRowVector()
    rng = np.random.default_rng(482039)
    values = rng.standard_normal(len(indices))
    if np.iscomplexobj(vector.FV().NumPy()):
        values = values + 1j*rng.standard_normal(len(indices))
    vector.FV().NumPy()[:] = 0
    vector.FV().NumPy()[indices] = values
    target.data = matrix*vector
    expected = np.asarray(target.FV().NumPy())[indices]
    def error(value):
        return float(np.linalg.norm(value@values-expected)/max(np.linalg.norm(expected), 1e-300))
    relative = error(reduced)
    storage = 'full'
    if relative > 1e-11:
        candidate = reduced+reduced.T-diags(reduced.diagonal())
        candidate.sum_duplicates(); candidate.sort_indices()
        if error(candidate) > 1e-11:
            raise ValueError('GPU CSR representation fails the NGSolve matrix-action check')
        reduced = candidate.tocsr(); relative = error(reduced); storage = 'symmetric_triangle_expanded'
    return reduced, indices, dict(csr_action_relative_error=relative, storage=storage,
                                  reduced_dofs=len(indices), nnz=int(reduced.nnz), dtype='complex128')


class Factorization:
    def __init__(self, matrix, freedofs, settings, stage, check_stop=None):
        self.matrix = matrix
        self.freedofs = freedofs
        self.inverse = None
        self.gpu = None
        self.indices = None
        self.settings = settings
        self.metadata = dict(stage=stage, requested_backend=settings['linear_backend'],
            effective_backend=None, fallback_used=False, attempts=[], factorization_seconds=0.,
            rhs_solve_seconds=0., solved_rhs_count=0, threads=settings['worker_threads'])
        choices = [settings['linear_backend']]
        fallback = settings['fallback_backend']
        if fallback is not None and fallback not in choices:
            choices.append(fallback)
        for index, backend in enumerate(choices):
            started = time.perf_counter()
            attempt = dict(backend=backend, accepted=False)
            try:
                if backend == 'cudss':
                    from . import rf_gpu_backend
                    csr, self.indices, evidence = reduced_csr(matrix, freedofs)
                    self.metadata.update(evidence)
                    self.gpu = rf_gpu_backend.factorize(csr,threads=settings['worker_threads'],
                        max_gpu_memory_gib=settings['max_gpu_memory_gib'],check_stop=check_stop)
                    self.metadata['gpu'] = dict(getattr(self.gpu, 'report', {}))
                else:
                    if backend == 'pardiso':
                        from pyngcore import Flags
                        flags = Flags(ordering=settings['linear_ordering'])
                        self.inverse = matrix.Inverse(freedofs, inverse=backend, flags=flags)
                    else:
                        self.inverse = matrix.Inverse(freedofs, inverse=backend)
                self.metadata.update(effective_backend=backend, fallback_used=index > 0)
                attempt['accepted'] = True
            except (InterruptedError, TimeoutError) as error:
                attempt.update(error=str(error),cancelled=True)
                raise
            except (ImportError, OSError, RuntimeError, ValueError) as error:
                attempt['error'] = str(error)
                if index == len(choices)-1:
                    raise RuntimeError('RF factorization failed: '+str([*self.metadata['attempts'], attempt])) from error
            finally:
                elapsed = time.perf_counter()-started
                attempt['seconds'] = elapsed
                self.metadata['factorization_seconds'] += elapsed
                self.metadata['attempts'].append(attempt)
            if attempt['accepted']:
                break

    def solve(self, rhs):
        started = time.perf_counter()
        solution = rhs.CreateVector()
        try:
            if self.gpu is not None:
                values = np.asarray(rhs.FV().NumPy())[self.indices].astype(np.complex128)
                result = np.asarray(self.gpu.solve(values), dtype=np.complex128)
                if result.shape != values.shape or not np.isfinite(result).all():
                    raise RuntimeError('GPU RF solve returned a nonfinite or mismatched vector')
                destination = solution.FV().NumPy()
                destination[:] = 0
                if not np.iscomplexobj(destination):
                    if np.linalg.norm(result.imag) > 1e-11*max(np.linalg.norm(result.real), 1e-300):
                        raise RuntimeError('Complex GPU result cannot represent the real auxiliary solve')
                    result = result.real
                destination[self.indices] = result
                self.metadata['gpu'] = dict(getattr(self.gpu, 'report', {}))
            else:
                solution.data = self.inverse*rhs
            self.metadata['solved_rhs_count'] += 1
            return solution
        finally:
            self.metadata['rhs_solve_seconds'] += time.perf_counter()-started

    def close(self):
        if self.gpu is not None:
            self.gpu.close(); self.gpu = None
        self.inverse = None

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


def factorize_matrix(matrix, freedofs, *, stage='linear_system', backend=None,
                     fallback_backend=None, ordering=None, threads=None,
                     max_gpu_memory_gib=None, check_stop=None):
    context = _execution.get()
    settings = _settings(**dict(linear_backend=backend if backend is not None else
                               (context or {}).get('linear_backend'),
        fallback_backend=fallback_backend if fallback_backend is not None else (context or {}).get('fallback_backend'),
        linear_ordering=ordering if ordering is not None else (context or {}).get('linear_ordering'),
        worker_threads=threads if threads is not None else (context or {}).get('worker_threads'),
        max_gpu_memory_gib=max_gpu_memory_gib if max_gpu_memory_gib is not None else (context or {}).get('max_gpu_memory_gib')))
    factorization = Factorization(matrix, freedofs, settings, stage,
        check_stop=check_stop if check_stop is not None else (context or {}).get('_check_stop'))
    if context is not None:
        context['factorizations'].append(factorization.metadata)
    return factorization
