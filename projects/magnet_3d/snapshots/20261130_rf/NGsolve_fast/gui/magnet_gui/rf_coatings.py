"""Finite-thickness, locally planar magnetic-diffusion coating reduction.

RMS phasors use exp(+j omega t), mu=mu_real-j*mu_loss. Layers are ordered
from exposed surface towards the substrate. Conductive contact is perfect;
this one-sided model does not represent insulated coating seams, arbitrary
contact resistances, or penetration through a thin finite substrate. A full
device solve still has to determine the tangential H on each finite surface.
"""
from __future__ import annotations

import cmath
import math
import numpy as np
from scipy.integrate import quad
from scipy.sparse import diags
from scipy.sparse.linalg import spsolve

MU0 = 4e-7 * math.pi
MODEL = 'finite_layer_diffusion_impedance/1.0'
SOURCES = [
    'https://web.mit.edu/6.013_book/www/chapter10/10.7.html',
    'https://doc.comsol.com/6.3/doc/com.comsol.help.rf/rf_ug_radio_frequency.07.038.html',
]


def _positive(x, name, zero=False):
    try:
        number = float(x)
    except (TypeError,ValueError):
        raise ValueError(name+' must be a known finite number') from None
    if isinstance(x, bool) or not np.isfinite(number) or number < 0 or (not zero and number == 0):
        raise ValueError(name + ' must be finite and ' + ('nonnegative' if zero else 'positive'))
    return number


def _medium(record, omega):
    sigma = _positive(record.get('conductivity_S_m', record.get('sigma_S_m')), 'conductivity')
    mur = _positive(record.get('mu_r_real', 1.), 'mu_r_real')
    muloss = _positive(record.get('mu_r_loss', 0.), 'mu_r_loss', True)
    if muloss and record.get('magnetic_loss_model','intrinsic') != 'intrinsic':
        raise ValueError('Layer diffusion requires intrinsic magnetic loss excluding resolved eddy currents')
    mu = MU0 * complex(mur, -muloss)
    q = cmath.sqrt(1j * omega * mu * sigma)
    if q.real <= 0:
        raise ValueError('Passive decaying diffusion branch required')
    return sigma, mu, q, q / sigma


def layered_surface_impedance(frequency_hz, layers, substrate):
    """Return Zs=Et/Ht [ohm], with a semi-infinite conductive substrate."""
    return layered_surface_response(frequency_hz, layers, substrate)['surface_impedance_ohm']


def layered_surface_response(frequency_hz, layers, substrate):
    """Return impedance and layer power for unit RMS surface H [A/m].

    Required material entries are conductivity_S_m, mu_r_real, mu_r_loss;
    each coating also has thickness_m. Unknown values are rejected, not filled
    with nominal Ni/SS400 guesses. Zero-thickness coatings are omitted. Each
    loss coefficient multiplied by integral |Ht|^2 dS is a power in watts.
    """
    f = _positive(frequency_hz, 'frequency_hz')
    omega = 2 * math.pi * f
    layer_data = []
    for n, layer in enumerate(layers):
        thickness = _positive(layer.get('thickness_m'), 'thickness_m', True)
        if thickness:
            layer_data.append((dict(layer), thickness, _medium(layer, omega)))
    substrate = dict(substrate)
    substrate_values = _medium(substrate, omega)
    loads = [None] * len(layer_data)
    z = substrate_values[3]
    for i in reversed(range(len(layer_data))):
        _, thickness, (_, _, q, zc) = layer_data[i]
        loads[i] = z
        tanh = cmath.tanh(q * thickness)
        z = zc * (z + zc * tanh) / (zc + z * tanh)
    surface_z = z
    h = complex(1.)
    entries = []
    quadrature_error = 0.
    for (layer, thickness, (sigma, mu, q, zc)), load in zip(layer_data, loads):
        reflection = (zc - load) / (zc + load)
        denominator = 1 + reflection * cmath.exp(-2 * q * thickness)

        def fields(depth):
            inward = cmath.exp(-q * depth)
            reflected = reflection * cmath.exp(-q * (2 * thickness - depth))
            return h * (inward + reflected) / denominator, h * zc * (inward - reflected) / denominator

        hf, ef = fields(0.)
        hb, eb = fields(thickness)
        power = float((ef * hf.conjugate() - eb * hb.conjugate()).real)
        # Subintervals resolve each boundary skin layer even for very thick films.
        cuts = sorted(set([0., thickness] + [min(thickness, v/q.real) for v in (1., 4., 12., 36.)]
                          + [max(0., thickness-v/q.real) for v in (1., 4., 12., 36.)]))
        joule = magnetic = 0.
        for lo, hi in zip(cuts[:-1], cuts[1:]):
            j, je = quad(lambda x: sigma * abs(fields(x)[1])**2, lo, hi, epsabs=1e-18, epsrel=2e-10)
            m, me = quad(lambda x: -omega * mu.imag * abs(fields(x)[0])**2, lo, hi, epsabs=1e-18, epsrel=2e-10)
            joule += j; magnetic += m; quadrature_error += je + me
        entries.append(dict(id=layer.get('id', layer.get('material_id', f'layer_{len(entries)}')),
                            material_id=layer.get('material_id',layer.get('id','unspecified')),
                            kind='coating', thickness_m=thickness,
                            loss_ohm=max(0., power), joule_loss_ohm=max(0., joule),
                            magnetic_loss_ohm=max(0., magnetic),
                            front_H_ratio=hf, back_H_ratio=hb))
        h = hb
    sigma, mu, q, zc = substrate_values
    joule = sigma * abs(zc*h)**2 / (2*q.real)
    magnetic = -omega * mu.imag * abs(h)**2 / (2*q.real)
    entries.append(dict(id=substrate.get('id', substrate.get('material_id', 'substrate')),
                        material_id=substrate.get('material_id',substrate.get('id','unspecified')),
                        kind='semi_infinite_substrate', loss_ohm=float(zc.real*abs(h)**2),
                        joule_loss_ohm=float(joule), magnetic_loss_ohm=float(magnetic),
                        front_H_ratio=h, back_H_ratio=0j))
    total = sum(e['joule_loss_ohm'] + e['magnetic_loss_ohm'] for e in entries)
    defect = abs(total - surface_z.real) / max(surface_z.real, 1e-300)
    if not np.isfinite(surface_z.real) or surface_z.real <= 0 or defect > 2e-7:
        raise ArithmeticError('Layer power balance failed')
    for entry in entries:
        entry['power_fraction'] = entry['loss_ohm'] / surface_z.real
    return dict(model=MODEL, phasor='RMS_exp(+j*omega*t)', frequency_hz=f,
                surface_impedance_ohm=surface_z, layers=entries,
                power_balance_relative=defect, quadrature_error_ohm=quadrature_error,
                contact='perfect_electrical_contact',
                applicability=dict(local_planarity_required=True, substrate_is_semi_infinite=True,
                                   seams_and_contact_resistance_supported=False,
                                   thin_substrate_transmission_supported=False))


def volume_slab_reference(frequency_hz, layers, substrate, elements_per_skin_depth=12,
                          minimum_layer_elements=4, substrate_skin_depths=12):
    """Independent 1-D P1 volume FEM benchmark, H(0)=1, H(back)=0.

    This solves -(H'/sigma)' + j omega mu H=0 in every finite layer and a
    truncated substrate. Z is the complex input energy (Dirichlet reaction).
    Compare refinements and substrate truncations before accepting a device
    IBC. This checks thickness reduction only, not curvature/current loops.
    """
    f = _positive(frequency_hz, 'frequency_hz'); omega = 2*math.pi*f
    density = _positive(elements_per_skin_depth, 'elements_per_skin_depth')
    min_n = int(_positive(minimum_layer_elements, 'minimum_layer_elements'))
    sub_depth = _positive(substrate_skin_depths, 'substrate_skin_depths')
    sub = _medium(substrate, omega)
    stack = [(dict(x), _positive(x['thickness_m'], 'thickness_m')) for x in layers if x['thickness_m'] > 0]
    stack.append((dict(substrate), sub_depth/sub[2].real))
    positions = [0.]; elements = []; material_indices = []
    for mi, (material, thickness) in enumerate(stack):
        sigma, mu, q, _ = _medium(material, omega)
        count = max(min_n, int(math.ceil(thickness*q.real*density)))
        step = thickness/count
        for _ in range(count):
            positions.append(positions[-1]+step)
            elements.append((step, sigma, mu)); material_indices.append(mi)
    n = len(positions)
    main = np.zeros(n, dtype=complex); off = np.zeros(n-1, dtype=complex)
    for i, (step, sigma, mu) in enumerate(elements):
        diagonal = 1/(sigma*step) + 1j*omega*mu*step/3
        main[i] += diagonal; main[i+1] += diagonal
        off[i] = -1/(sigma*step) + 1j*omega*mu*step/6
    matrix = diags([off, main, off], [-1, 0, 1], format='csc')
    h = np.zeros(n, dtype=complex); h[0] = 1
    rhs = -matrix[1:-1, 0].toarray().ravel()
    h[1:-1] = spsolve(matrix[1:-1, 1:-1], rhs)
    reaction = matrix @ h
    z = complex(reaction[0])
    loss_by_layer = []
    for mi, (material, _) in enumerate(stack):
        joule = magnetic = 0.
        for i, ((step, sigma, mu), mat_i) in enumerate(zip(elements, material_indices)):
            if mat_i != mi:
                continue
            joule += abs(h[i+1]-h[i])**2 / (sigma*step)
            magnetic += -omega*mu.imag*step/3 * (abs(h[i])**2+abs(h[i+1])**2+(h[i]*h[i+1].conjugate()).real)
        loss_by_layer.append(dict(id=material.get('id', material.get('material_id', f'layer_{mi}')),
                                  joule_loss_ohm=float(joule), magnetic_loss_ohm=float(magnetic)))
    power = sum(x['joule_loss_ohm']+x['magnetic_loss_ohm'] for x in loss_by_layer)
    residual = np.linalg.norm(reaction[1:-1])/max(np.linalg.norm(rhs), 1e-300)
    return dict(model='P1_volume_diffusion_1d/1.0', surface_impedance_ohm=z,
                ndof=n, relative_residual=float(residual), layers=loss_by_layer,
                power_balance_relative=float(abs(power-z.real)/max(z.real, 1e-300)),
                substrate_skin_depths=sub_depth)
