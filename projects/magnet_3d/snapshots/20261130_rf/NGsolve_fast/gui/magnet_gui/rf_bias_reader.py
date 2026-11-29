"""Read saved DC H0/B0 inside air, magnets and steel without executing source.

The full saved inverse table reconstructs exactly the original Hermite law.
Its static differential tensor is diagnostic only, never an RF complex mu.
No remeshing, assembly, field solve, or RF material identification is performed.
"""
from __future__ import annotations

import copy

import numpy as np
from scipy.interpolate import CubicHermiteSpline

from .native_field_reader import NativeFieldReader, AIR_MATERIALS, MAX_POINTS, MU0
from .result_bundle import read_json, sha_file


class SavedSteelInverse:
    """Data-only inverse matching the original saved ma2015/vacuum_c1 model."""

    def __init__(self, metadata):
        law = metadata.get('original_law', {})
        if law.get('id') != 'ma2015' or law.get('tail') != 'vacuum_c1' or law.get('tail_transition_T') != .05:
            raise ValueError('Unsupported saved DC steel law; RF reader cannot substitute another steel')
        table = metadata.get('native_inverse_table', {})
        try:
            h, b, slope = (np.asarray(table[k], dtype=float) for k in ('H_A_m', 'B_T', 'dB_dH'))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError('Saved inverse steel table is missing or invalid') from exc
        if (h.ndim != 1 or not 2 <= len(h) <= 100000 or b.shape != h.shape or slope.shape != h.shape
                or not all(np.isfinite(v).all() for v in (h, b, slope))
                or h[0] != 0. or b[0] != 0. or np.any(np.diff(h) <= 0.)
                or np.any(np.diff(b) <= 0.) or np.any(slope <= 0.)
                or h[-1] != metadata.get('inverse_domain_max_H_A_m')
                or b[-1] != metadata.get('inverse_domain_max_B_T') or b[-1] != 4.):
            raise ValueError('Saved inverse steel table is not a monotone supported DC law')
        curve = CubicHermiteSpline(h, b, slope, extrapolate=False)
        # A cubic Hermite derivative is quadratic. Check each stationary point
        # in addition to both interval endpoints, rather than sparse sampling.
        a, bb, cc = 3*curve.c[0], 2*curve.c[1], curve.c[2]
        positions = np.divide(-bb, 2*a, out=np.zeros_like(a), where=a != 0.)
        interior = (positions > 0.) & (positions < np.diff(h)) & (a != 0.)
        minima = a[interior]*positions[interior]**2+bb[interior]*positions[interior]+cc[interior]
        if np.any(minima <= 0.):
            raise ValueError('Saved inverse steel interpolation is not passive monotone DC data')
        self.hmax, self.bmax, self.curve = float(h[-1]), float(b[-1]), curve

    def evaluate(self, h, derivative=0):
        h = np.asarray(h, dtype=float)
        if derivative not in (0, 1) or not np.isfinite(h).all() or np.any(h < 0.):
            raise ValueError('DC inverse input must be finite nonnegative |H|; derivative is 0 or 1')
        clamped = np.minimum(h, self.hmax)
        values = self.curve(clamped, derivative)
        tail = self.bmax+MU0*(h-self.hmax) if derivative == 0 else np.full_like(h, MU0)
        return np.where(h > self.hmax, tail, values)


class RfBiasReader(NativeFieldReader):
    """Dedicated full-material DC reader, using the existing verification gate."""

    def __init__(self, run):
        super().__init__(run)
        try:
            import ngsolve as ng
            cfg_path = self.run/'output/field_state/case3d.json'
            cfg = read_json(cfg_path)
            if sha_file(cfg_path) != self.provenance['file_sha256']['output/field_state/case3d.json']:
                raise ValueError('Saved DC configuration changed during RF reader construction')
            self._materials = tuple(self._mesh.GetMaterials())
            self._material_index = self._mesh.MaterialCF({name:i for i,name in enumerate(self._materials)}, default=-1)
            self._magnets = copy.deepcopy(cfg.get('magnets', {}))
            self._mur = cfg.get('mur')
            if self._magnets:
                if isinstance(self._mur, bool) or not isinstance(self._mur, (float, int)) or not np.isfinite(self._mur) or self._mur <= 0:
                    raise ValueError('Original common magnet permeability is missing')
                for name, value in self._magnets.items():
                    br = np.asarray(value.get('Br_xyz_T'), dtype=float)
                    if br.shape != (3,) or not np.isfinite(br).all() or value.get('mur', self._mur) != self._mur:
                        raise ValueError('Magnet law differs from the saved common-mu formulation: '+name)
            known = set(AIR_MATERIALS) | set(self._magnets) | {'steel'}
            if not set(self._materials) <= known:
                raise ValueError('Saved DC material has no supported constitutive law')
            self._steel = SavedSteelInverse(self.metadata.get('material_inverse', {})) if 'steel' in self._materials else None
            self.provenance.update(format='magnet-rf-dc-bias-reader/1.0',
                field_law='H0=-grad(phi); B0=mu0*H0 in air, mu0*mur*H0+Br in magnets, saved inverse law in steel',
                steel_norm_regularization_A2_m2=1e-16,
                static_differential_tensor_is_rf_permeability=False,
                rf_material_identification=False, bundled_python_executed=False)
        except Exception:
            self.close()
            raise

    def evaluate(self, points_mm):
        """Evaluate interior DC points, returning H0, B0 and static Jacobian.

        Points on material interfaces are not unambiguously classified; callers
        must sample interior points when mapping bias to an RF mesh/material.
        """
        points = np.asarray(points_mm, dtype=np.float64)
        if points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all() or len(points) > MAX_POINTS:
            raise ValueError('RF bias points must be finite [N,3] millimetre coordinates within the batch limit')
        with self._lock:
            if self._closed:
                raise ValueError('Saved DC bias reader is closed')
            if not len(points):
                return dict(B_T=np.empty((0,3)), H_A_m=np.empty((0,3)), bias_norm_A_m=np.empty(0),
                            direction=np.empty((0,3)), material=[], static_dB_dH_H_m=np.empty((0,3,3)))
            scaled = points*.001
            mapped = self._mesh(scaled[:,0], scaled[:,1], scaled[:,2])
            if np.any(mapped['nr'] < 0):
                raise ValueError('RF bias points are outside the saved DC mesh')
            indices = np.asarray(self._material_index(mapped)).reshape(-1).astype(int)
            if np.any(indices < 0) or np.any(indices >= len(self._materials)):
                raise ValueError('RF bias points have an unknown material')
            names = np.asarray(self._materials)[indices]
            H = -np.asarray(self._gradient(mapped), dtype=np.float64).reshape((-1,3))
            B = MU0*H
            jacobian = np.repeat((MU0*np.eye(3))[None], len(points), axis=0)
            for name, magnet in self._magnets.items():
                mask = names == name
                B[mask] = MU0*self._mur*H[mask]+np.asarray(magnet['Br_xyz_T'])
                jacobian[mask] = MU0*self._mur*np.eye(3)
            mask = names == 'steel'
            if np.any(mask):
                hvec = H[mask]
                h = np.sqrt(np.sum(hvec*hvec, axis=1)+1e-16)
                b, slope = self._steel.evaluate(h), self._steel.evaluate(h, 1)
                factor = b/h
                B[mask] = factor[:,None]*hvec
                radial = (slope*h-b)/h**3
                jacobian[mask] = factor[:,None,None]*np.eye(3)+radial[:,None,None]*hvec[:,:,None]*hvec[:,None,:]
            if not np.isfinite(H).all() or not np.isfinite(B).all() or not np.isfinite(jacobian).all():
                raise ValueError('Saved DC constitutive reconstruction is not finite')
            magnitude = np.linalg.norm(H, axis=1)
            direction = np.divide(H, magnitude[:,None], out=np.zeros_like(H), where=magnitude[:,None] > 0)
            return dict(B_T=B, H_A_m=H, bias_norm_A_m=magnitude, direction=direction,
                        material=names.tolist(), static_dB_dH_H_m=jacobian)

    def close(self):
        with self._lock:
            self._material_index = self._steel = None
            super().close()
