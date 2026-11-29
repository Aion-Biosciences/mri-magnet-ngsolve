"""Reciprocal complex RF fields to an ideal t=0 NMR terminal signal and noise.

All inputs use SI; B1 is complex T per A_rms at the same port to which losses
are referred. Lorentz reciprocity is bilinear (no conjugation of B1), and the
complex spatial integral precedes magnitude and RMS conversion. The ideal
90-degree excitation is the existing common-phase convention, not a simulated
transmit pulse. No receive circuit time/filter response is silently assumed.

References: Hoult, JMRI 12:46-67 (2000), doi:10.1002/1522-2586(200007)12:1<46::AID-JMRI6>3.0.CO;2-D;
Hoult & Richards, JMR 24:71-85 (1976), doi:10.1016/0022-2364(76)90233-X.
"""
from __future__ import annotations

import json
import math

import numpy as np

from .nmr_physics import (GAMMA_HZ_T, KB, PROTON_DENSITY_M3,
                          _transmit_axis, signal_density_complex_V_m3, _points, _roi)

FORMAT = 'magnet-rf-nmr/1.0'
MODEL_VERSION = 'rf-complex-reciprocal-terminal/1.0'
QUADRATURE_POLICY = 'nested_sobol_min16384_two_consecutive/1.0'


def _number(value, name, *, positive=True):
    if isinstance(value, (bool, np.bool_)):
        raise ValueError(name+': finite real value required')
    value = float(value)
    if not math.isfinite(value) or value < 0 or (positive and value == 0):
        raise ValueError(name+': finite nonnegative value required')
    return value


def _pair(value):
    return [float(complex(value).real), float(complex(value).imag)]


def refer_winding_fields_and_losses(B1_per_A_T, losses_per_A2, circuit_result):
    """Apply the circuit's winding/terminal current ratio without losing phase.

    Returned sensitivities and resistances share one terminal normalization.
    External coupling is excluded: this is the internal source-terminal SNR,
    with amplifier excess noise subsequently modelled by its matched NF.
    """
    target = circuit_result['target']
    pair = target['coil_current_per_terminal_current']
    transfer = complex(*pair)
    scale = _number(target['loss_resistance_scale'], 'current loss scale', positive=False)
    if not math.isclose(scale, abs(transfer)**2, rel_tol=1e-10, abs_tol=1e-14):
        raise ValueError('Circuit field/current and loss normalization disagree')
    fields = np.asarray(B1_per_A_T, dtype=complex)*transfer
    losses = [dict(row, resistance_ohm=float(row['resistance_ohm'])*scale) for row in losses_per_A2]
    losses.extend(dict(row) for row in target['additional_loss_terms_per_A2'])
    return fields, losses


def evaluate_rf_nmr(B0_T, B1_per_A_T, weights_m3, center_B0_T, design, losses_per_A2,
                    *, frequency_hz=None, reciprocal=True, transmit_axis=None,
                    expected_resistance_ohm=None, resistance_relative_tolerance=.01):
    """Integrate ROI water samples and return finite JSON-native quantities.

    ``weights_m3`` are physical volume quadrature weights, not probabilities.
    Each loss row has ``resistance_ohm`` (= W/A_rms²) and ``temperature_K``.
    ``expected_resistance_ohm`` optionally checks the sum against Re(Z) at the
    same port, preventing loss omissions/double counting from yielding an SNR.
    B1 is evaluated at f0 and held over the excitation band; this is explicit in
    the report, not a full off-resonance, finite-pulse or receiver transient model.
    """
    if reciprocal is not True:
        raise ValueError('Nonreciprocal media require a distinct receive/adjoint field; transmit B1 is insufficient')
    raw_b0, raw_center = np.asarray(B0_T), np.asarray(center_B0_T)
    if np.iscomplexobj(raw_b0) or np.iscomplexobj(raw_center):
        raise ValueError('Static B0 must be real')
    b0, b1 = np.asarray(raw_b0, dtype=float), np.asarray(B1_per_A_T, dtype=complex)
    weights, center = np.asarray(weights_m3, dtype=float), np.asarray(raw_center, dtype=float)
    if (b0.ndim != 2 or b0.shape[1] != 3 or len(b0) == 0 or b1.shape != b0.shape
            or weights.shape != (len(b0),) or center.shape != (3,)
            or not all(np.isfinite(a).all() for a in (b0, b1, weights, center))
            or np.any(weights < 0) or float(weights.sum()) <= 0):
        raise ValueError('Finite B0/B1 Nx3, nonnegative volume weights, and a center XYZ field are required')
    magnitude = np.linalg.norm(b0, axis=1)
    center_magnitude = float(np.linalg.norm(center))
    if center_magnitude <= 1e-12 or np.any(magnitude <= 1e-12):
        raise ValueError('Zero B0 has no defined local proton precession axis')
    receiver = design.get('receiver', {})
    for key, expected in [('nucleus', '1H_water'), ('sample', 'water_fills_ROI'), ('excitation', 'ideal_90')]:
        if receiver.get(key, expected) != expected:
            raise ValueError('Unsupported RF-NMR '+key)
    temperature = _number(receiver.get('temperature_K', 298.15), 'sample temperature')
    half_width = _number(receiver.get('half_bandwidth_hz', 10000.), 'excitation half bandwidth')
    enbw = _number(receiver.get('receive_bandwidth_hz', 20000.), 'fixed receive ENBW')
    nf = _number(receiver.get('nf_db', 1.), 'amplifier noise figure', positive=False)
    if nf > 100:
        raise ValueError('Noise figure is outside the supported range')
    f0 = GAMMA_HZ_T*center_magnitude
    if half_width >= f0:
        raise ValueError('Excitation half bandwidth must be less than the center frequency')
    rf_frequency = f0 if frequency_hz is None else _number(frequency_hz, 'RF field frequency')
    if not math.isclose(rf_frequency, f0, rel_tol=1e-6, abs_tol=.01):
        raise ValueError('RF B1 must be solved at the actual saved-DC ROI-center resonance frequency')
    axis = _transmit_axis(center) if transmit_axis is None else np.asarray(transmit_axis, dtype=float)
    if axis.shape != (3,) or not np.isfinite(axis).all() or np.linalg.norm(axis) <= 1e-12:
        raise ValueError('A finite nonzero common excitation axis is required')
    axis = axis/np.linalg.norm(axis)
    active = np.abs(GAMMA_HZ_T*magnitude-f0) <= half_width
    density = signal_density_complex_V_m3(b0, b1, axis, temperature)
    integral = complex(np.sum(density[active]*weights[active]))
    signal = float(abs(integral)/math.sqrt(2))
    incoherent_bound = float(np.sum(np.abs(density[active])*weights[active])/math.sqrt(2))
    if not isinstance(losses_per_A2, (list, tuple)) or not losses_per_A2:
        raise ValueError('Loss-resolved terminal noise needs a nonempty resistance/temperature list')
    loss_rows, total_r, weighted_rt = [], 0., 0.
    for index, row in enumerate(losses_per_A2):
        if not isinstance(row, dict) or 'temperature_K' not in row or 'resistance_ohm' not in row:
            raise ValueError('Every RF loss requires its resistance_ohm and material temperature_K')
        resistance = _number(row['resistance_ohm'], 'loss resistance', positive=False)
        loss_temperature = _number(row['temperature_K'], 'loss temperature')
        variance = 4*KB*resistance*loss_temperature*enbw
        total_r += resistance
        weighted_rt += resistance*loss_temperature
        loss_rows.append(dict(id=str(row.get('id', index)), material_id=str(row['material_id']) if row.get('material_id') is not None else None,
                              resistance_ohm=resistance, temperature_K=loss_temperature,
                              noise_variance_V2=float(variance)))
    if total_r <= 0:
        raise ValueError('A positive total dissipative resistance is required for finite thermal-noise SNR')
    balance = None
    if expected_resistance_ohm is not None:
        expected = _number(expected_resistance_ohm, 'terminal Re(Z)')
        tolerance = _number(resistance_relative_tolerance, 'resistance balance tolerance')
        balance = abs(total_r-expected)/expected
        if balance > tolerance:
            raise ValueError('Loss resistance sum does not match terminal Re(Z); refusing incomplete noise')
    amplifier_temperature = 290.*(10**(nf/10)-1)
    thermal_variance = 4*KB*weighted_rt*enbw
    amplifier_variance = 4*KB*total_r*amplifier_temperature*enbw
    noise = math.sqrt(thermal_variance+amplifier_variance)
    volume = float(weights.sum())
    excited_volume = float(weights[active].sum())
    observation = receiver.get('observation', 'terminal_t0')
    if observation not in ('terminal_t0', 'receiver_output'):
        raise ValueError('Unsupported observation mode')
    warnings = ['B1/I is evaluated at the ROI-center frequency and held across the excitation band',
                'Ideal common-phase 90 degree excitation at t=0; no dead time, T2*, finite-pulse or filter transient',
                'NF assumes matched conditions at this frequency; external coupling and output gain are not a receiver simulation']
    output_missing = [key for key in ('observation_time_s', 'window_s', 'filter_reference')
                      if receiver.get(key) is None]
    if observation == 'receiver_output':
        warnings.append('Requested receiver-output SNR is unavailable; only the explicitly labelled ideal source-terminal SNR is calculated')
    result = dict(format=FORMAT, model_version=MODEL_VERSION, mode='loss_resolved_complex_RF',
                  phasor_convention='RMS exp(+j omega t); peak magnetization converted to RMS voltage once',
                  center_B0_T=center.tolist(), center_B0_magnitude_T=center_magnitude,
                  center_frequency_hz=float(f0), rf_field_frequency_hz=float(rf_frequency),
                  frequency_bounds_hz=[float(f0-half_width), float(f0+half_width)],
                  sample=dict(nucleus='1H_water', fills='entire_ROI', temperature_K=temperature,
                              proton_density_m3=float(PROTON_DENSITY_M3)),
                  excitation=dict(kind='ideal_90_common_phase', half_bandwidth_hz=half_width,
                                  transmit_axis=axis.tolist(), active_samples=int(active.sum()),
                                  total_samples=len(active), volume_m3=excited_volume,
                                  volume_mm3=excited_volume*1e9, roi_volume_m3=volume,
                                  roi_volume_mm3=volume*1e9, roi_percent=100*excited_volume/volume,
                                  scope='ROI_only', quadrature_convergence='caller_must_check_refinement'),
                  signal=dict(terminal_rms_V=signal, integrated_peak_complex_V=_pair(integral),
                              incoherent_upper_bound_rms_V=incoherent_bound,
                              coherent_fraction=signal/incoherent_bound if incoherent_bound > 0 else 0.,
                              definition='magnitude of weighted complex spatial integral / sqrt(2)'),
                  noise=dict(terminal_rms_V=float(noise), thermal_variance_V2=float(thermal_variance),
                             amplifier_variance_V2=float(amplifier_variance),
                             total_resistance_ohm=float(total_r), effective_loss_temperature_K=float(weighted_rt/total_r),
                             amplifier_equivalent_temperature_K=float(amplifier_temperature),
                             reference_temperature_K=290., nf_db=nf, receive_enbw_hz=enbw,
                             loss_resistance_balance_relative=balance, loss_terms=loss_rows),
                  snr_terminal_ideal_t0=float(signal/noise),
                  receiver_output=dict(snr=None, status='missing_observation_definition' if output_missing else
                                       'transfer_and_transient_not_implemented', missing_parameters=output_missing,
                                       requested=observation == 'receiver_output'),
                  assumptions=['linear reciprocal scalar material response', 'all supplied weights are water volume inside ROI',
                               'thermal reservoirs uncorrelated; loss-temperature products add',
                               'matched amplifier NF uses the fixed 290 K reference temperature'], warnings=warnings)
    json.dumps(result, allow_nan=False)
    return result


def evaluate_rf_roi_quadrature(project, design, evaluate_B0_T, evaluate_B1_per_A_T,
                               center_B0_T, circuit_result, losses_per_A2, *,
                               frequency_hz=None, cancel=None):
    """Sample saved fields only, with an explicit conservative stopping policy.

    ``evaluate_B0_T(points_mm)`` returns real Nx3 tesla at millimetre positions.
    ``evaluate_B1_per_A_T(points_m)`` returns complex Nx3 T/A_rms at metre
    positions. These callbacks may read native fields; this module performs no
    mesh generation, matrix assembly or field solve. Returned field arrays are
    winding-normalized, while ``nmr`` uses the circuit source-terminal transfer.
    A single fortunate plateau never certifies the ROI indicator integral.
    """
    cancel = cancel or (lambda: None)
    powers = (10, 12, 14, 16, 18)
    minimum_points, required_passes = 2**14, 2
    volume_tolerance, signal_tolerance = .15, .01
    _, radii = _roi(project)
    volume = float(4*math.pi/3*np.prod(radii)*1e-9)
    b0 = np.empty((0,3));b1 = np.empty((0,3),complex)
    levels=[];consecutive=0;converged=False
    for power in powers:
        cancel()
        points_mm = _points(project,power)
        fresh = points_mm[len(b0):]
        new_b0 = np.asarray(evaluate_B0_T(fresh))
        new_b1 = np.asarray(evaluate_B1_per_A_T(fresh*.001),dtype=complex)
        if (np.iscomplexobj(new_b0) or new_b0.shape!=(len(fresh),3) or new_b1.shape!=(len(fresh),3)
                or not np.isfinite(new_b0).all() or not np.isfinite(new_b1).all()):
            raise ValueError('ROI field callbacks must return finite Nx3 real B0 and complex B1')
        b0 = np.concatenate((b0,new_b0.astype(float)))
        b1 = np.concatenate((b1,new_b1))
        weights = np.full(len(points_mm),volume/len(points_mm))
        fields,losses = refer_winding_fields_and_losses(b1,losses_per_A2,circuit_result)
        nmr = evaluate_rf_nmr(b0,fields,weights,center_B0_T,design,losses,frequency_hz=frequency_hz,
            expected_resistance_ohm=circuit_result['target']['internal_resistance_ohm'])
        level=dict(points=len(points_mm),roi_percent=nmr['excitation']['roi_percent'],
                   signal_rms_V=nmr['signal']['terminal_rms_V'],within_tolerance=False)
        if levels:
            level.update(volume_change_percentage_points=abs(level['roi_percent']-levels[-1]['roi_percent']),
                signal_relative_change=abs(level['signal_rms_V']-levels[-1]['signal_rms_V'])/max(level['signal_rms_V'],1e-30))
            level['within_tolerance']=(level['volume_change_percentage_points']<=volume_tolerance
                                       and level['signal_relative_change']<=signal_tolerance)
        consecutive = consecutive+1 if level['within_tolerance'] else 0
        level['consecutive_passing_refinements']=consecutive
        levels.append(level)
        if len(points_mm)>=minimum_points and consecutive>=required_passes:
            converged=True
            break
    cancel()
    nmr['excitation']['quadrature_convergence']=dict(policy=QUADRATURE_POLICY,converged=converged,
        levels=levels,sample_powers=list(powers),minimum_points=minimum_points,
        maximum_points=2**powers[-1],required_consecutive_passes=required_passes,
        consecutive_passing_refinements=consecutive,volume_tolerance_percentage_points=volume_tolerance,
        signal_relative_tolerance=signal_tolerance,stop_reason='tolerances_met' if converged else 'refinement_limit',
        interpretation='Successive nested-sample stability, not a rigorous error bound or mesh-convergence certificate')
    nmr['status']='estimated' if converged else 'quadrature_refinement_limit'
    return dict(nmr=nmr,points_m=points_mm*.001,B0_T=b0,B1_per_A_T=b1,weights_m3=weights)
