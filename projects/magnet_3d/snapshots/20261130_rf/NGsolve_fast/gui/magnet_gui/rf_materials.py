"""RF material/design catalogs. Values are assumptions, never RF calibration."""
from __future__ import annotations

import copy


def default_materials():
    result = {}
    for key, description in (('Cu', '銅（公称値）'), ('Ni', 'ニッケルめっき'),
                             ('SS400', 'SS400ヨーク'), ('NdFeB', 'ネオジム磁石'),
                             ('FR4', 'FR4基板'), ('water', '水試料')):
        result[key] = dict(status='unknown', source=description+'：RF実測なし',
                           conductivity_S_m=None, mu_r_real=None, mu_r_loss=None,
                           epsilon_r=None, loss_tangent=None, frequency_hz=None,
                           bias_A_m=None, temperature_K=298.15,
                           uncertainty={key: None for key in ('conductivity_S_m', 'mu_r_real', 'mu_r_loss', 'epsilon_r', 'loss_tangent')},
                           samples=[], interpolation='none', extrapolation='reject')
        result[key].update(magnetic_loss_model='unspecified', dielectric_loss_model='unspecified')
    result['Cu'].update(status='assumed', source='銅の参考導電率58 MS/m（約20℃）。実温度・めっき品質は未同定。',
                        conductivity_S_m=58e6, mu_r_real=1., mu_r_loss=0.)
    result['FR4'].update(status='assumed', source='FR4の仮値。製品とMHz帯物性の確認が必要。',
                         epsilon_r=4.3, loss_tangent=.02, mu_r_real=1., mu_r_loss=0.)
    result['water'].update(status='assumed', source='水の参考誘電率。試料導電率は未設定。',
                           epsilon_r=78.3, mu_r_real=1., mu_r_loss=0.)
    return result


def catalogs():
    """Illustrative choices are explicitly NOT a list of purchased products."""
    return dict(format='magnet-rf-catalog/1.0',
                pcb_copper=[dict(nominal_oz=n, reference_thickness_m=n*35e-6,
                                 status='nominal', label=f'{n} oz（公称 {n*35} µm）') for n in range(1, 5)],
                pcb_layers=[1, 2, 3, 4],
                pcb_connections=[dict(id='series', label='直列'), dict(id='parallel', label='並列')],
                litz=[dict(id=f'unconfirmed_40um_{n}', label=f'40 µm × {n} 本（製品未確認）',
                           bare_diameter_m=40e-6, strands=n, status='unconfirmed',
                           manufacturer=None, part_number=None) for n in (20, 40, 60, 80, 100)],
                coating_targets=['none', 'magnets', 'yoke', 'both'],
                material_statuses=['unknown', 'assumed', 'documented', 'measured'],
                materials=copy.deepcopy(default_materials()),
                capabilities=dict(geometry_preview=True, prepare_job=True, rf_solve=True,
                                  rf_optimization=True, measured_validation=False))
