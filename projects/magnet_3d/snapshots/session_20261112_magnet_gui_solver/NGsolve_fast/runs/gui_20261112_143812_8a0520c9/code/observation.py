import numpy as np
import scipy.sparse as sp
import ngsolve as ng
from material_inverse import MU0
from roi_objective import roi_points,values_and_derivative
class Observation:
    """Exact FE gradient evaluation, in the same local basis as NGSolve."""
    def __init__(self, mesh, fes, cfg, mapped_points=None):
        self.cfg = cfg
        self.points, self.weights = roi_points(cfg)
        self.weights = self.weights / self.weights.sum()
        xyz = self.points * .001
        self.mps = mesh(xyz[:, 0], xyz[:, 1], xyz[:, 2])
        if mapped_points is not None:
            # Point location may select a neighbouring element after .vol reload.
            # Preserve the actual forward sampler, while retaining this mesh pointer.
            np.testing.assert_array_equal(mapped_points['points_mm'], self.points)
            for key in ('x','y','z','nr','VorB','facetnr','eb'):
                self.mps[key] = mapped_points['mapped_'+key]
            physical = np.asarray(ng.CF((ng.x,ng.y,ng.z))(self.mps)).reshape(-1,3)
            np.testing.assert_allclose(physical,xyz,rtol=0,atol=1e-12)
        self.elements = np.unique(self.mps['nr'])
        mats = mesh.GetMaterials()
        jac = np.asarray(ng.specialcf.JacobianMatrix(3)(self.mps)).reshape(-1, 3, 3)
        invjac = np.linalg.inv(jac)
        rows, cols, data = [], [], []
        cache = {}
        for i, p in enumerate(self.mps):
            nr = int(p['nr'])
            if nr not in cache:
                eid = ng.ElementId(ng.VOL, nr)
                el = mesh[eid]
                assert el.mat.startswith('air'), f'ROI must stay in air: {el.mat}'
                cache[nr] = fes.GetFE(eid), np.asarray(fes.GetDofNrs(eid), dtype=int)
            fe, dofs = cache[nr]
            ds = np.asarray(fe.CalcDShape(float(p['x']), float(p['y']), float(p['z']))) @ invjac[i]
            rows.append(np.repeat(np.arange(3*i, 3*i+3), len(dofs)))
            cols.append(np.tile(dofs, 3))
            data.append((-MU0 * ds.T).ravel())
        self.E = sp.coo_matrix((np.concatenate(data), (np.concatenate(rows), np.concatenate(cols))),
                               shape=(3*len(xyz), fes.ndof)).tocsr()

    def values_rhs(self, phi):
        B = (self.E @ phi.vec.FV().NumPy()).reshape(-1, 3)
        w = self.weights
        m = np.linalg.norm(B, axis=1); mu = float(w @ m)
        assert m.min() > 0
        metrics, dJdm, w = values_and_derivative(B, w, self.points, self.cfg['objective'])
        J = metrics['J']
        rhs = {}
        for name, d in [('J', dJdm), ('mean_T', w)]:
            b = phi.vec.CreateVector()
            b.FV().NumPy()[:] = self.E.T @ ((d/m)[:, None]*B).ravel()
            rhs[name] = b
        return dict(J=J, mean_T=mu), rhs, B


def require_converged_state(a, phi, free):
    zero=phi.vec.CreateVector();zero[:]=0;residual=zero.CreateVector()
    a.Apply(zero,residual);source_norm=np.linalg.norm(residual.FV().NumPy()[free])
    if not source_norm>0:raise RuntimeError('Missing magnetic source')
    a.Apply(phi.vec,residual)
    relative=float(np.linalg.norm(residual.FV().NumPy()[free])/source_norm)
    if not relative<1e-12:
        raise RuntimeError(f'A converged base field is required for an adjoint: residual={relative}')
    return relative


