"""Explicit, uncalibrated RF material hypotheses for controlled comparisons.

These are not SS400/Ni measurements or confidence intervals. Applying a
scenario is a user action and changes the saved physics fingerprint.
"""
from __future__ import annotations

from .rf_schema import normalize_design

SCENARIOS = {
    'nominal_assumed': ('仮定材料・基準', 100., 10., 6e6, 14.3e6),
    'low_mu_assumed': ('仮定材料・低透磁率', 20., 2., 6e6, 14.3e6),
    'high_mu_assumed': ('仮定材料・高透磁率', 300., 30., 6e6, 14.3e6),
}


def apply_scenario(design, scenario='nominal_assumed'):
    if scenario not in SCENARIOS:
        raise ValueError('未対応のRF材料シナリオです。')
    result = normalize_design(design)
    label, mu, loss, steel_sigma, ni_sigma = SCENARIOS[scenario]
    values = {
        'Cu': dict(conductivity_S_m=58e6, mu_r_real=1., mu_r_loss=0.),
        'NdFeB': dict(conductivity_S_m=.667e6, mu_r_real=1.05, mu_r_loss=0.),
        'SS400': dict(conductivity_S_m=steel_sigma, mu_r_real=mu, mu_r_loss=loss),
        'Ni': dict(conductivity_S_m=ni_sigma, mu_r_real=mu, mu_r_loss=loss),
        'FR4': dict(conductivity_S_m=0., mu_r_real=1., mu_r_loss=0., epsilon_r=4.3, loss_tangent=.02),
        'water': dict(conductivity_S_m=.05, mu_r_real=1., mu_r_loss=0., epsilon_r=78.3, loss_tangent=0.),
    }
    for key, properties in values.items():
        material = result['materials'][key]
        material.update(properties, status='assumed', source=f'{label} ({scenario}): 未同定の比較用仮値。実材料の精度・上下限を保証しない。',
                        frequency_hz=None, bias_A_m=None, temperature_K=298.15,
                        magnetic_loss_model='intrinsic', dielectric_loss_model='polarization_only',
                        samples=[], interpolation='none', extrapolation='reject')
        material['uncertainty'] = {k:None for k in material['uncertainty']}
    # Original coatings are not measured. Keep already specified thicknesses.
    for key in ('magnet_layers', 'yoke_layers'):
        for layer in result['coatings'][key]:
            if layer['thickness_m'] is None:
                layer.update(thickness_m=5e-6 if layer['material_id']=='Cu' else 10e-6, status='assumed')
    # Never silently select an electrical contact law for touching components.
    result['numerics']['allow_assumed_materials'] = True
    return normalize_design(result)


def catalog():
    return [dict(id=key, label=value[0], measured=False,
                 note='実測の範囲ではなく、仮定を変えた感度比較です。') for key,value in SCENARIOS.items()]
