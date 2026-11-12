"""Two shared-state adjoints for the GUI's actual sampled objectives.

The field, ROI element mapping, and material law come from the converged forward
context. Only shape kinematics are differentiated by the motion adapter; no
Newton iterations, remeshing algorithm, or nonlinear solves are differentiated.
Importing this module performs no mesh generation or field solve.
"""
from __future__ import annotations

import hashlib
import json
import math
import time

import numpy as np

from .solver_adapter import analyze_roi, roi_points


class AdjointError(RuntimeError):
    pass


def objective_values_derivatives(B, weights, points_mm, objective):
    """Return the unchanged GUI metrics, dJ/d|B| and d(mean_T)/d|B|.

    The weighted affine fit is an orthogonal projection. Its residual derivative
    therefore simplifies to the residual itself. The volume objective additionally
    differentiates the dimensional fitted gradient, not its fitted variance.
    """
    B = np.asarray(B, dtype=float)
    weights = np.asarray(weights, dtype=float)
    points_mm = np.asarray(points_mm, dtype=float)
    if (B.ndim != 2 or B.shape[1] != 3 or points_mm.shape != B.shape
            or weights.shape != (len(B),) or not len(B)
            or not np.isfinite(points_mm).all()):
        raise ValueError('ROI sample dimensions or coordinates are invalid')
    if objective.get('type') not in ('affine_residual_plus_weighted_slope',
                                     'normalized_residual_plus_gradient_penalty'):
        raise ValueError('Unsupported objective for the two-RHS adjoint')
    metrics = analyze_roi(B, weights, points_mm, objective)
    w = weights / weights.sum()
    p = points_mm * .001
    p = p - w @ p
    area = objective['type'] == 'affine_residual_plus_weighted_slope'
    if area:
        p = p[:, [0, 2]]
    magnitude = np.linalg.norm(B, axis=1)
    mean = float(w @ magnitude)
    covariance = p.T @ (w[:, None] * p)
    g = np.linalg.solve(covariance, p.T @ (w * magnitude))
    slope = p @ g
    residual = magnitude - mean - slope
    if area:
        dJdm = (2 * w * (residual + objective['slope_weight'] * slope) / mean**2
                - 2 * metrics['J'] * w / mean)
    else:
        D = float(w @ (residual * residual)) / mean**2
        dJdm = 2 * w * residual / mean**2 - 2 * D * w / mean
        dJdm += (2 * objective['gradient_weight'] / objective['gradient_reference_T_m']**2
                  * w * (p @ np.linalg.solve(covariance, g)))
    if not np.isfinite(dJdm).all():
        raise AdjointError('Non-finite sampled-objective derivative')
    return metrics, dJdm, w


class Observation:
    """Exact sparse derivative of the retained FE samples at fixed physical ROI."""

    def __init__(self, mesh, fes, cfg, mapped_points):
        import ngsolve as ng
        import scipy.sparse as sp
        from material_inverse import MU0

        self.mesh, self.fes = mesh, fes
        self.signature = json.dumps({'ROI': cfg['ROI'], 'objective': cfg['objective']},
                                    sort_keys=True, separators=(',', ':'), allow_nan=False)
        self.points, self.weights = roi_points(cfg)
        self.weights = self.weights / self.weights.sum()
        if mapped_points is None:
            raise AdjointError('Adjoint requires the exact forward ROI element mapping')
        np.testing.assert_array_equal(mapped_points['points_mm'], self.points)
        np.testing.assert_allclose(mapped_points['weights'] / np.sum(mapped_points['weights']),
                                   self.weights, rtol=1e-14, atol=1e-16)
        xyz = self.points * .001
        self.mps = mesh(xyz[:, 0], xyz[:, 1], xyz[:, 2])
        for key in ('x', 'y', 'z', 'nr', 'VorB', 'facetnr', 'eb'):
            self.mps[key] = mapped_points['mapped_' + key]
        physical = np.asarray(ng.CF((ng.x, ng.y, ng.z))(self.mps)).reshape(-1, 3)
        np.testing.assert_allclose(physical, xyz, rtol=0, atol=1e-12)
        self.elements = np.unique(self.mps['nr'])
        jac = np.asarray(ng.specialcf.JacobianMatrix(3)(self.mps)).reshape(-1, 3, 3)
        invjac = np.linalg.inv(jac)
        rows, cols, data, elements = [], [], [], {}
        for i, p in enumerate(self.mps):
            nr = int(p['nr'])
            if nr not in elements:
                eid = ng.ElementId(ng.VOL, nr)
                if not mesh[eid].mat.startswith('air'):
                    raise AdjointError('ROI samples must lie in air for the fixed-ROI adjoint')
                dofs = np.asarray(fes.GetDofNrs(eid), dtype=int)
                if np.any(dofs < 0):
                    raise AdjointError('Unsupported eliminated DOFs in the ROI observation')
                elements[nr] = fes.GetFE(eid), dofs
            fe, dofs = elements[nr]
            ds = np.asarray(fe.CalcDShape(float(p['x']), float(p['y']), float(p['z']))) @ invjac[i]
            rows.append(np.repeat(np.arange(3*i, 3*i+3), len(dofs)))
            cols.append(np.tile(dofs, 3))
            data.append((-MU0 * ds.T).ravel())
        self.E = sp.coo_matrix((np.concatenate(data), (np.concatenate(rows), np.concatenate(cols))),
                              shape=(3*len(xyz), fes.ndof)).tocsr()

    def matches(self, mesh, fes, cfg, mapped_points):
        signature = json.dumps({'ROI': cfg['ROI'], 'objective': cfg['objective']},
                               sort_keys=True, separators=(',', ':'), allow_nan=False)
        return (mesh is self.mesh and fes is self.fes and signature == self.signature
                and all(np.array_equal(self.mps[key], mapped_points['mapped_' + key])
                        for key in ('x', 'y', 'z', 'nr', 'VorB', 'facetnr', 'eb')))

    def values_rhs(self, phi, cfg):
        B = (self.E @ phi.vec.FV().NumPy()).reshape(-1, 3)
        metrics, dJdm, w = objective_values_derivatives(B, self.weights, self.points, cfg['objective'])
        magnitude = np.linalg.norm(B, axis=1)
        rhs = {}
        for name, derivative in (('J', dJdm), ('mean_T', w)):
            b = phi.vec.CreateVector()
            b.FV().NumPy()[:] = self.E.T @ ((derivative / magnitude)[:, None] * B).ravel()
            rhs[name] = b
        return {'J': metrics['J'], 'mean_T': metrics['mean_mT'] / 1000}, rhs, B


def require_converged_state(form, phi, free):
    zero = phi.vec.CreateVector()
    zero[:] = 0
    residual = zero.CreateVector()
    form.Apply(zero, residual)
    source_norm = float(np.linalg.norm(residual.FV().NumPy()[free]))
    if not math.isfinite(source_norm) or source_norm <= 0:
        raise AdjointError('Missing finite magnetic source')
    form.Apply(phi.vec, residual)
    relative = float(np.linalg.norm(residual.FV().NumPy()[free]) / source_norm)
    if not math.isfinite(relative) or relative >= 1e-12:
        raise AdjointError(f'Adjoint requires a converged field; nonlinear residual={relative}')
    return relative


def velocity_gradient(velocity):
    """A genuine 3x3 gradient for both FE motion and constant/source-only CFs.

    NGSolve's grad of a constant vector can retain vector dimensions, even when
    spacedim=3. Explicit coordinate derivatives preserve the matrix shape. FE
    fields must still use their native mapped gradient operator.
    """
    import ngsolve as ng
    if hasattr(velocity, 'vec'):
        return ng.grad(velocity)
    return ng.CF(tuple(velocity[i].Diff(axis) for i in range(3)
                       for axis in (ng.x, ng.y, ng.z)), dims=(3, 3))


def residual_shape(mesh, fes, cfg, inverse, phi, velocity, dbr):
    """ALE dR/dq with the forward quadrature, material law, and radian units."""
    import ngsolve as ng
    from material_inverse import MU0

    g = ng.grad(phi)
    G = velocity_gradient(velocity)
    dg = -G.trans * g
    gv = ng.grad(fes.TestFunction())
    br = mesh.MaterialCF({name: ng.CF(tuple(m['Br_xyz_T'])) for name, m in cfg['magnets'].items()},
                         default=ng.CF((0, 0, 0)))
    mur = mesh.MaterialCF({name: cfg['mur'] for name in cfg['magnets']}, default=1.)
    flux = mur * g - br / MU0
    q = mur * dg - G * flux + ng.Trace(G) * flux - dbr / MU0
    h = ng.sqrt(g*g + 1e-16).MakeVariable()
    rho = inverse.cf(h) / (MU0 * h)
    flux_s = rho * g
    q_s = rho * dg + rho.Diff(h) * (g*dg) / h * g - G * flux_s + ng.Trace(G) * flux_s
    rules = {ng.ET.TET: ng.IntegrationRule(ng.ET.TET, 2*fes.globalorder)}
    f = ng.LinearForm(fes)
    linear_materials = '|'.join(name for name in mesh.GetMaterials() if name != 'steel')
    f += (q*gv).Compile() * ng.dx(definedon=mesh.Materials(linear_materials), intrules=rules)
    f += (q_s*gv).Compile() * ng.dx(definedon=mesh.Materials('steel'), intrules=rules)
    f.Assemble()
    return f.vec


def gradient(ctx, base_project, q_rad, *, only_columns=None, emit=None):
    """Differentiate a converged forward context with exactly two linear solves.

    Unsupported/nonsmooth geometry columns are explicitly returned as None with
    reasons. The caller decides whether to compute those few columns by full FEM
    finite differences; this function never silently launches such solves.
    """
    import ngsolve as ng
    from .solver_motion import GeometryMotion, NonDifferentiableGeometry

    started = time.perf_counter()
    mesh, fes, cfg, phi = (ctx[k] for k in ('mesh', 'fes', 'cfg', 'phi'))
    if not ctx.get('converged'):
        raise AdjointError('Shared context is not marked converged')
    snapshot = json.dumps(cfg, sort_keys=True, separators=(',', ':'), allow_nan=False)
    if snapshot != ctx.get('cfg_snapshot'):
        raise AdjointError('Configuration changed after the forward solve')
    if hashlib.sha256(phi.vec.FV().NumPy().tobytes()).hexdigest() != ctx.get('phi_sha256'):
        raise AdjointError('Field changed after the forward solve')
    q_rad = np.asarray(q_rad, dtype=float)
    stored_q = np.asarray(cfg['design_variables'], dtype=float)
    if q_rad.shape != stored_q.shape or not np.isfinite(q_rad).all() or not np.allclose(q_rad, stored_q, rtol=0, atol=1e-12):
        raise AdjointError('Sensitivity coordinates do not match the solved design')
    requested = list(range(len(q_rad))) if only_columns is None else list(only_columns)
    if len(requested) != len(set(requested)) or any(not isinstance(j, (int, np.integer)) or not 0 <= j < len(q_rad) for j in requested):
        raise ValueError('Requested sensitivity column indices are invalid')
    notify = emit or (lambda *args, **kwargs: None)
    notify('adjoint_preparing', message='収束した磁場から目的関数と平均磁場の随伴を準備しています。')
    free = np.asarray(fes.FreeDofs(), dtype=bool)
    residual = require_converged_state(ctx['setup'].residual_form, phi, free)
    observation_start = time.perf_counter()
    obs = ctx.get('gui_observation')
    reused_observation = obs is not None and obs.matches(mesh, fes, cfg, ctx['roi_samples'])
    if not reused_observation:
        obs = Observation(mesh, fes, cfg, ctx['roi_samples'])
        ctx['gui_observation'] = obs
    values, rhs, B = obs.values_rhs(phi, cfg)
    sample_error = float(np.max(np.abs(B - ctx['roi_samples']['B_T'])))
    if sample_error >= 1e-12:
        raise AdjointError(f'Forward and adjoint ROI fields differ: {sample_error} T')
    timings = {'observation_s': time.perf_counter() - observation_start}
    setup_start = time.perf_counter()
    mat, pre = ctx['setup'].assemble(phi.vec, True)
    ctx['linear'].update(mat, pre, True, device_mat=ctx['setup'].device_matrix)
    timings['converged_tangent_s'] = time.perf_counter() - setup_start
    adjoints, linear_stats = {}, {}
    solve_start = time.perf_counter()
    for name, b in rhs.items():
        notify('adjoint_solving', rhs=name, message=f'随伴方程式を解いています: {name}')
        b.FV().NumPy()[~free] = 0
        lam, stats = ctx['linear'].solve(b, mat, free, 1e-12)
        if not math.isfinite(stats['actual_relative_residual']) or stats['actual_relative_residual'] >= 1e-9:
            raise AdjointError(f'Unconverged {name} adjoint')
        adjoints[name], linear_stats[name] = lam, stats
    timings['two_linear_adjoints_s'] = time.perf_counter() - solve_start
    motion_start = time.perf_counter()
    motion = GeometryMotion(mesh, base_project, q_rad, obs.elements)
    timings['motion_setup_s'] = time.perf_counter() - motion_start
    derivatives = {name: [None] * len(q_rad) for name in adjoints}
    fallback, column_times = [], {}
    for j in requested:
        column_start = time.perf_counter()
        try:
            velocity = motion.make(j)
            br_derivative = motion.dbr(j)
            dbr = mesh.MaterialCF({name: ng.CF(tuple(value)) for name, value in br_derivative.items()},
                                 default=ng.CF((0, 0, 0)))
            raw = residual_shape(mesh, fes, cfg, ctx['inv'], phi, velocity, dbr)
            r = raw.FV().NumPy()[free]
            for name, lam in adjoints.items():
                value = -float(lam.FV().NumPy()[free] @ r)
                if not math.isfinite(value):
                    raise AdjointError(f'Non-finite derivative in column {j}')
                derivatives[name][j] = value
        except NonDifferentiableGeometry as exc:
            fallback.append({'index': int(j), 'variable': cfg['variable_names'][j], 'reason': str(exc)})
        column_times[str(j)] = time.perf_counter() - column_start
        notify('adjoint_column', column=int(j), columns_completed=len(column_times), columns_requested=len(requested),
               fallback=any(row['index'] == j for row in fallback), message='形状・磁化の感度を計算しています。')
    complete = not fallback and len(requested) == len(q_rad)
    return {'complete': complete, 'method': 'two_rhs_shared_adjoint_geometry_sensitivity',
            'values': values, 'gradients_per_variable': derivatives,
            'requested_columns': requested, 'fallback_columns': fallback,
            'unrequested_columns': [j for j in range(len(q_rad)) if j not in requested],
            'base_nonlinear_residual': residual, 'ROI_vector_max_difference_T': sample_error,
            'linear': linear_stats, 'linear_solves': len(adjoints), 'shared_context': True,
            'ROI_observation_reused': reused_observation,
            'ROI_explicit_shape_term': 'zero: motion is fixed on all ROI sample-containing elements',
            'geometry_diagnostics': motion.diagnostics, 'shape_column_wall_s': column_times,
            'timing_s': timings, 'wall_s': time.perf_counter() - started,
            'timing_note': 'Diagnostic internal timers; end-to-end comparisons use host wall time.'}


def directional_comparison(gradient_values, direction, minus_values, plus_values, step):
    """Compare externally measured central FD against an adjoint direction.

    This pure helper intentionally performs no FEM solve. Repeat with step/2
    when verifying a new geometry branch and report both discrepancies.
    """
    d = np.asarray(direction, dtype=float)
    if not math.isfinite(step) or step <= 0 or d.ndim != 1 or not np.isfinite(d).all():
        raise ValueError('A finite positive step and finite direction are required')
    comparisons = {}
    for name in ('J', 'mean_T'):
        g = np.asarray(gradient_values[name], dtype=float)
        if g.shape != d.shape or not np.isfinite(g).all():
            raise ValueError('A complete finite gradient is required for directional verification')
        adjoint = float(g @ d)
        fd = (float(plus_values[name]) - float(minus_values[name])) / (2 * step)
        if not math.isfinite(fd):
            raise ValueError('Non-finite finite-difference values')
        error = abs(adjoint - fd)
        comparisons[name] = {'adjoint': adjoint, 'finite_difference': fd, 'absolute_error': error,
                             'relative_error': error / max(abs(adjoint), abs(fd), 1e-30)}
    return comparisons
