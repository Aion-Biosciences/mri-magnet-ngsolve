"""Scalar, passive small-signal RF material data with explicit applicability.

Convention: RMS phasors, exp(+j*omega*t), mu=mu'-j*mu'', epsilon=epsilon'-j*epsilon''.
This module does not convert a static B-H curve into an RF permeability.
Sources: https://doc.comsol.com/6.3/doc/com.comsol.help.comsol/comsol_ref_acdc.26.08.html
https://doc.comsol.com/6.3/doc/com.comsol.help.acdc/acdc_ug_modeling.06.24.html
"""
from __future__ import annotations

import copy
import itertools
import math

import numpy as np
from scipy.interpolate import RegularGridInterpolator

from .rf_schema import MATERIAL_RANGES

MU0 = 4*math.pi*1e-7
EPSILON0 = 8.8541878128e-12
AXES = ('frequency_hz', 'bias_A_m', 'temperature_K')


def _number(value, name, minimum=None, maximum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(name+': finite real value required')
    if minimum is not None and value < minimum or maximum is not None and value > maximum:
        raise ValueError(name+': value outside the passive material domain')
    return float(value)


def _same(a, b):
    return math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12)


def _query_property(material, key, query, allow_assumed):
    """Rectilinear interpolation only: holes cannot be bridged or invented."""
    warnings = []
    rows = material.get('samples', [])
    if not isinstance(rows, list) or len(rows) > 512:
        raise ValueError('Material samples must be a list of at most 512 points')
    if any(not isinstance(row, dict) for row in rows):
        raise ValueError('Material sample rows must be property mappings')
    mode, extrapolation = material.get('interpolation', 'none'), material.get('extrapolation', 'reject')
    if mode not in ('none', 'linear', 'log_frequency') or extrapolation not in ('reject', 'hold'):
        raise ValueError('Unknown interpolation/extrapolation policy')
    relevant = [r for r in rows if r.get(key) is not None]
    if relevant:
        values = {}
        for row in relevant:
            point = tuple(_number(row.get(a), a, lo) for a, lo in zip(AXES, (1e-30, 0., 1e-30)))
            if point in values:
                raise ValueError('Duplicate material sample location')
            values[point] = _number(row[key], key, *MATERIAL_RANGES[key])
        for point, value in values.items():
            if all(_same(a, b) for a, b in zip(point, query)):
                return value, warnings, 'sample'
        if mode == 'none':
            raise ValueError(key+': requested operating point has no exact material sample')
        axes = [sorted(set(p[i] for p in values)) for i in range(3)]
        if len(values) != math.prod(map(len, axes)):
            raise ValueError(key+': incomplete frequency/bias/temperature grid; interpolation refused')
        requested = list(query)
        for i, axis in enumerate(axes):
            if requested[i] < axis[0] and not _same(requested[i], axis[0]) or requested[i] > axis[-1] and not _same(requested[i], axis[-1]):
                if extrapolation != 'hold':
                    raise ValueError(key+': '+AXES[i]+' outside material support')
                warnings.append(key+': '+AXES[i]+' outside support; explicit hold policy applied')
            requested[i] = min(axis[-1], max(axis[0], requested[i]))
        grid = np.empty(tuple(map(len, axes)))
        for indices in itertools.product(*(range(len(axis)) for axis in axes)):
            grid[indices] = values[tuple(axes[i][idx] for i, idx in enumerate(indices))]
        if mode == 'log_frequency':
            axes[0] = np.log(axes[0]).tolist()
            requested[0] = math.log(requested[0])
        value = float(RegularGridInterpolator(axes, grid, bounds_error=True)([requested])[0])
        return value, warnings, mode
    value = material.get(key)
    if value is None:
        raise ValueError(key+': required RF material property is unknown')
    value = _number(value, key, *MATERIAL_RANGES[key])
    for axis, requested in zip(AXES, query):
        reference = material.get(axis)
        if reference is None:
            if not allow_assumed:
                raise ValueError(key+': unspecified '+axis+' applicability requires explicit assumption acceptance')
            warnings.append(key+': constant '+axis+' dependence is an explicit assumption')
        elif not _same(requested, _number(reference, axis, 0.)):
            if extrapolation != 'hold':
                raise ValueError(key+': '+axis+' differs from scalar material reference')
            warnings.append(key+': scalar reference held outside '+axis+' support')
    return value, warnings, 'scalar'


def evaluate_material(material, frequency_hz, *, bias_A_m=0., temperature_K=298.15,
                      required=('conductivity_S_m', 'mu_r_real', 'mu_r_loss'),
                      magnetic_loss_model='unspecified', dielectric_loss_model='unspecified',
                      allow_assumed=False):
    """Evaluate one scalar incremental RF material at a specified operating point.

    magnetic_loss_model: intrinsic (excludes explicitly resolved macroscopic
    eddy currents), effective (includes them), or unspecified. Combining positive
    sigma and positive mu loss requires intrinsic. Dielectric loss similarly
    requires polarization_only when conductivity is resolved separately.
    Unknown or unverified material properties are never replaced by zero.
    Anisotropy is deliberately rejected by the scalar data contract.
    """
    if not isinstance(material, dict):
        raise ValueError('RF material record must be a mapping')
    if any(key in material for key in ('mu_tensor', 'mu_r_tensor', 'epsilon_tensor')):
        raise ValueError('Anisotropic RF materials require a separately validated tensor model')
    status = material.get('status', 'unknown')
    if status not in ('assumed', 'documented', 'measured'):
        raise ValueError('Unknown RF material provenance cannot be used in a solve')
    if status == 'assumed' and not allow_assumed:
        raise ValueError('Assumed RF material requires explicit acceptance')
    if not isinstance(material.get('source'), str) or not material['source'].strip():
        raise ValueError('RF material source/assumption description is required')
    if magnetic_loss_model not in ('unspecified', 'intrinsic', 'effective'):
        raise ValueError('Unknown magnetic loss provenance')
    if dielectric_loss_model not in ('unspecified', 'polarization_only', 'effective'):
        raise ValueError('Unknown dielectric loss provenance')
    query = (_number(frequency_hz, 'frequency_hz', 1e-30),
             _number(bias_A_m, 'bias_A_m', 0.), _number(temperature_K, 'temperature_K', 1e-30))
    if not required or any(k not in MATERIAL_RANGES for k in required):
        raise ValueError('Unknown or empty required RF property set')
    # Missing optional epsilon is allowed for MQS, but not silently assigned.
    keys = set(required)
    for group in (('mu_r_real', 'mu_r_loss'), ('epsilon_r', 'loss_tangent')):
        if keys.intersection(group):
            keys.update(group)
    values, origins, warnings = {}, {}, []
    if status == 'assumed':
        warnings.append('Material parameters are assumed, not measured verification')
    for key in sorted(keys):
        value, notes, origin = _query_property(material, key, query, allow_assumed)
        values[key], origins[key] = value, origin
        warnings.extend(notes)
    sigma = values.get('conductivity_S_m')
    mu_loss = values.get('mu_r_loss')
    dielectric_loss = values.get('loss_tangent')
    if sigma and mu_loss and magnetic_loss_model != 'intrinsic':
        raise ValueError('Positive conductivity plus magnetic loss needs intrinsic mu provenance; eddy-current double counting is not allowed')
    if sigma and dielectric_loss and dielectric_loss_model != 'polarization_only':
        raise ValueError('Positive conductivity plus dielectric loss needs polarization_only provenance; conduction double counting is not allowed')
    if mu_loss and magnetic_loss_model == 'unspecified':
        raise ValueError('Magnetic loss provenance is unspecified')
    if dielectric_loss and dielectric_loss_model == 'unspecified':
        raise ValueError('Dielectric loss provenance is unspecified')
    return dict(format='magnet-rf-material-evaluation/1.0', model='scalar_incremental_rf',
                phasor='rms_exp_positive_j_omega_t', operating_point=dict(zip(AXES, query)),
                **values,
                mu_r=complex(values['mu_r_real'], -values['mu_r_loss']) if 'mu_r_real' in values else None,
                epsilon_r_complex=complex(values['epsilon_r'], -values['epsilon_r']*values['loss_tangent']) if 'epsilon_r' in values else None,
                source=material['source'], status=status, interpolation=origins,
                magnetic_loss_model=magnetic_loss_model, dielectric_loss_model=dielectric_loss_model,
                uncertainty=copy.deepcopy(material.get('uncertainty', {})),
                warnings=list(dict.fromkeys(warnings)), measured_validation=False)


def loss_density(evaluated, E, H, *, phasor='rms'):
    """Separate passive volume losses in W/m3 using the same solved E and H."""
    if phasor not in ('rms', 'peak'):
        raise ValueError('Phasor amplitude must be rms or peak')
    E, H = np.asarray(E, dtype=complex), np.asarray(H, dtype=complex)
    if E.shape != H.shape or E.ndim < 1 or E.shape[-1] != 3 or not np.isfinite(E).all() or not np.isfinite(H).all():
        raise ValueError('E/H must be matching finite complex vectors')
    factor = 1. if phasor == 'rms' else .5
    omega = 2*math.pi*evaluated['operating_point']['frequency_hz']
    e2, h2 = np.sum(abs(E)**2, axis=-1), np.sum(abs(H)**2, axis=-1)
    sigma, mu_loss = evaluated.get('conductivity_S_m'), evaluated.get('mu_r_loss')
    eps, tan = evaluated.get('epsilon_r'), evaluated.get('loss_tangent')
    ohmic = None if sigma is None else factor*sigma*e2
    magnetic = None if mu_loss is None else factor*omega*MU0*mu_loss*h2
    dielectric = None if eps is None or tan is None else factor*omega*EPSILON0*eps*tan*e2
    return dict(ohmic_W_m3=ohmic, magnetic_W_m3=magnetic, dielectric_W_m3=dielectric,
                total_W_m3=None if any(x is None for x in (ohmic, magnetic, dielectric)) else ohmic+magnetic+dielectric,
                phasor=phasor)
