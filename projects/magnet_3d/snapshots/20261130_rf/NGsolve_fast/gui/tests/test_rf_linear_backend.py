"""Small actual complex solves and failure policy for selectable RF backends."""
import numpy as np
import pytest

from magnet_gui.rf_linear_backend import execution_context, execution_report, factorize_matrix, reduced_csr


def model():
    ng=pytest.importorskip('ngsolve')
    from netgen.geom2d import unit_square
    mesh=ng.Mesh(unit_square.GenerateMesh(maxh=.5))
    space=ng.H1(mesh,order=2,complex=True,dirichlet='left')
    u,v=space.TnT()
    form=ng.BilinearForm(space,symmetric=True)
    form+=(ng.grad(u)*ng.grad(v)+(-4+2j)*u*v)*ng.dx
    load=ng.LinearForm(space);load+=(1+.4j*ng.x)*v*ng.dx
    form.Assemble();load.Assemble()
    return ng,space,form.mat,load.vec


def solve_backend(name, matrix, rhs, free):
    with execution_context(linear_backend=name,worker_threads=1):
        factor=factorize_matrix(matrix,free,stage='complex_test')
        first=factor.solve(rhs)
        second=factor.solve(rhs)
        assert np.allclose(first.FV().NumPy(),second.FV().NumPy(),rtol=1e-13,atol=1e-15)
        evidence=execution_report()
        factor.close()
    return first,evidence


def test_reduced_full_csr_matches_complex_constrained_matrix_action():
    ng,space,matrix,rhs=model()
    csr,indices,proof=reduced_csr(matrix,space.FreeDofs())
    assert proof['csr_action_relative_error']<1e-12
    assert csr.dtype==np.complex128
    assert np.max(np.abs((csr-csr.T).data),initial=0.)<1e-12
    assert np.linalg.norm((csr-csr.getH()).data)>0
    solution,evidence=solve_backend('umfpack',matrix,rhs,space.FreeDofs())
    assert np.linalg.norm(csr@solution.FV().NumPy()[indices]-rhs.FV().NumPy()[indices])<1e-11
    assert evidence['factorizations'][0]['solved_rhs_count']==2


def test_actual_pardiso_matches_umfpack_on_same_complex_system():
    ng,space,matrix,rhs=model()
    import ngsolve.solvers.mkl_pardiso as official
    if official._pardiso is None:
        pytest.skip('Optional MKL runtime is unavailable')
    reference,_=solve_backend('umfpack',matrix,rhs,space.FreeDofs())
    accelerated,evidence=solve_backend('pardiso',matrix,rhs,space.FreeDofs())
    assert np.linalg.norm(accelerated.FV().NumPy()-reference.FV().NumPy())/np.linalg.norm(reference.FV().NumPy())<1e-10
    factor=evidence['factorizations'][0]
    assert factor['requested_backend']==factor['effective_backend']=='pardiso'
    assert not factor['fallback_used']


def test_missing_gpu_only_falls_back_when_explicitly_allowed(monkeypatch):
    from magnet_gui import rf_gpu_backend
    # Patch the actual imported module: another test may already have populated
    # the package attribute, which is independent of sys.modules replacement.
    monkeypatch.setattr(rf_gpu_backend,'factorize',
        lambda csr,**kwargs:(_ for _ in ()).throw(RuntimeError('No device')))
    ng,space,matrix,rhs=model()
    with execution_context(linear_backend='cudss',worker_threads=1):
        with pytest.raises(RuntimeError,match='No device'):
            factorize_matrix(matrix,space.FreeDofs())
    with execution_context(linear_backend='cudss',worker_threads=1,fallback_backend='umfpack'):
        factor=factorize_matrix(matrix,space.FreeDofs())
        solution=factor.solve(rhs)
        assert np.isfinite(solution.FV().NumPy()).all()
        proof=execution_report()['factorizations'][0]
        assert proof['fallback_used'] and proof['effective_backend']=='umfpack'
        assert proof['attempts'][0]['error']=='No device'
        factor.close()


def test_gpu_budget_and_cancel_are_forwarded_without_serializing_callback(monkeypatch):
    import json
    from magnet_gui import rf_gpu_backend
    observed=[]
    def refuse(csr,**kwargs):
        observed.append(kwargs)
        raise InterruptedError('user cancelled')
    monkeypatch.setattr(rf_gpu_backend,'factorize',refuse)
    ng,space,matrix,rhs=model()
    stop=lambda:None
    with execution_context(linear_backend='cudss',worker_threads=1,fallback_backend='umfpack',
                           max_gpu_memory_gib=12.,check_stop=stop):
        with pytest.raises(InterruptedError,match='user cancelled'):
            factorize_matrix(matrix,space.FreeDofs())
        report=execution_report()
        json.dumps(report)
        assert '_check_stop' not in report
    assert observed[0]==dict(threads=1,max_gpu_memory_gib=12.,check_stop=stop)


@pytest.mark.parametrize('threads',[0,33,True,1.5])
def test_thread_budget_rejects_invalid_values(threads):
    with pytest.raises(ValueError,match='worker threads'):
        with execution_context(worker_threads=threads):
            pass
