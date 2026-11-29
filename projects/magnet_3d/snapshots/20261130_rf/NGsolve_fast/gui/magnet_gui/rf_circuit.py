"""Passive one-port resonator evaluation, using RMS exp(+j omega t) phasors.

Topology: (winding Z || lossy parasitic C), then leads and a series tuning
capacitor with ESR/ESL. External coupling is an explicitly referred series R.
Qinternal/Qloaded come from the current-response half-power bandwidth, not the
reactance/resistance ratio of a tuned circuit. Qcoil is the untuned inductive
component ratio and is deliberately named separately.

Reference: https://scikit-rf.readthedocs.io/en/v2.0.0/tutorials/Q-Factor.html
"""
from __future__ import annotations

import json
import math

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.optimize import brentq, minimize_scalar

FORMAT = 'magnet-rf-circuit/1.0'
MODEL_VERSION = 'rf-series-resonator/1.0'


def _positive(value, name, *, zero=False):
    if isinstance(value, (bool, np.bool_)):
        raise ValueError(name+': finite real number required')
    value = float(value)
    if not math.isfinite(value) or value < 0 or (not zero and value == 0):
        raise ValueError(name+': passive finite value required')
    return value


def _complex_pair(value):
    return [float(complex(value).real), float(complex(value).imag)]


def _validated_samples(frequencies_hz, impedances_ohm):
    frequencies = np.asarray(frequencies_hz, dtype=float)
    impedances = np.asarray(impedances_ohm, dtype=complex)
    if (frequencies.ndim != 1 or len(frequencies) < 2 or len(frequencies) > 10001
            or impedances.shape != frequencies.shape or not np.isfinite(frequencies).all()
            or not np.isfinite(impedances).all() or np.any(frequencies <= 0)
            or np.any(impedances.real <= 0)):
        raise ValueError('At least two finite frequencies and strictly passive lossy impedances are required')
    order = np.argsort(frequencies)
    frequencies, impedances = frequencies[order], impedances[order]
    if np.any(np.diff(frequencies) <= 0):
        raise ValueError('Frequency samples must be unique')
    return frequencies, impedances


def _interpolator(frequencies, impedances):
    # Interpolate L=X/omega in the inductive regime. This preserves an exact RL
    # circuit even from two samples and avoids fabricating curvature in X.
    inductive = bool(np.all(impedances.imag > 0))
    resistance = PchipInterpolator(frequencies, impedances.real, extrapolate=False)
    reactive = PchipInterpolator(frequencies, impedances.imag/(2*math.pi*frequencies)
                                if inductive else impedances.imag, extrapolate=False)

    def evaluate(frequency):
        value = np.asarray(frequency)
        if np.any(value < frequencies[0]) or np.any(value > frequencies[-1]):
            raise ValueError('Circuit impedance extrapolation is not allowed')
        return resistance(value)+1j*reactive(value)*(2*math.pi*value if inductive else 1.)

    return evaluate, 'shape_preserving_R_and_L' if inductive else 'shape_preserving_R_and_X'


def _response(evaluate, lower, upper, target):
    """Find a peak and its half-power crossings, including very narrow peaks."""
    span = upper-lower
    step = min(max(target*1e-6, span*1e-8), span*.001)
    left, right = max(lower, target-step), min(upper, target+step)
    derivative = (evaluate(right).imag-evaluate(left).imag)/(right-left)
    estimated_width = max(abs(evaluate(target).real/derivative) if derivative else span*.1,
                          target*1e-12)
    offsets = estimated_width*np.geomspace(1e-4, 1e5, 129)
    points = np.unique(np.concatenate((np.geomspace(lower, upper, 257), [target],
                                      target-offsets, target+offsets)))
    points = points[(points >= lower) & (points <= upper)]
    power = np.abs(evaluate(points))**2
    k = int(np.argmin(power))
    if k == 0 or k == len(points)-1:
        return dict(status='peak_outside_sweep', Q=None, bandwidth_hz=None,
                    resonance_frequency_hz=None, half_power_frequencies_hz=None), points
    fit = minimize_scalar(lambda x: float(abs(evaluate(x))**2),
                          bounds=(float(points[k-1]), float(points[k+1])), method='bounded',
                          options={'xatol': max(target*1e-12, 1e-9)})
    # Include the target itself: automatic tuning has an exact zero reactance
    # there, and bounded minimization need not land on an extremely narrow peak.
    candidates = [target, float(points[k]), float(fit.x)]
    peak = min(candidates, key=lambda x: abs(evaluate(x)))
    threshold = 2*float(abs(evaluate(peak))**2)
    residual = lambda x: float(abs(evaluate(x))**2-threshold)
    below = points[points < peak][::-1]
    above = points[points > peak]
    brackets = []
    for side in (below, above):
        previous = peak
        for point in side:
            if residual(float(point)) >= 0:
                brackets.append(sorted((previous, float(point))))
                break
            previous = float(point)
        else:
            brackets.append(None)
    base = dict(resonance_frequency_hz=float(peak), peak_current_per_volt_A_V=float(1/abs(evaluate(peak))),
                Q=None, bandwidth_hz=None, half_power_frequencies_hz=None)
    if any(pair is None for pair in brackets):
        return dict(base, status='half_power_outside_sweep'), points
    crossings = [float(brentq(residual, *pair, xtol=max(target*1e-13, 1e-10), rtol=1e-14))
                 for pair in brackets]
    bandwidth = crossings[1]-crossings[0]
    return dict(base, status='resolved', Q=float(peak/bandwidth), bandwidth_hz=float(bandwidth),
                half_power_frequencies_hz=crossings), np.unique(np.r_[points, peak, crossings])


def evaluate_circuit(frequencies_hz, impedances_ohm, design, *, target_frequency_hz=None,
                     parasitic_capacitance_F=0., dielectric_loss_tangent=0.,
                     dielectric_temperature_K=None, evaluate_impedance=None,
                     capacitances_F=None, evaluate_capacitance=None,
                     interpolation_relative_tolerance=.005, max_refinement_evaluations=12):
    """Evaluate a passive winding sweep without extrapolating its FEM data.

    ``evaluate_impedance(frequency_hz)`` may supply additional solved complex Z.
    ``capacitances_F`` supplies extracted Cp at the same input frequencies;
    ``evaluate_capacitance(f)`` reads Cp from the same newly solved state after
    each impedance callback, without requiring an additional FEM solve. Both
    interpolation errors are checked. Omitted Cp samples mean an explicitly
    frequency-independent lumped capacitor, not a verified extracted Cp(f).
    If omitted, a precisely resolved circuit response remains an *unverified
    interpolation* of its supplied winding samples, explicitly recorded below.
    Field B1/I must be multiplied by ``target.coil_current_per_terminal_current``
    before combining with the returned terminal-referred additional losses.
    """
    input_frequencies = np.asarray(frequencies_hz, dtype=float)
    frequencies, impedances = _validated_samples(frequencies_hz, impedances_ohm)
    if not isinstance(design, dict):
        raise ValueError('RF design must be a mapping')
    circuit, receiver = design.get('circuit', {}), design.get('receiver', {})
    target = _positive(target_frequency_hz if target_frequency_hz is not None else
                       design.get('numerics', {}).get('frequency_hz') or np.median(frequencies), 'target frequency')
    if not frequencies[0] <= target <= frequencies[-1]:
        raise ValueError('Target frequency must be inside the solved frequency range')
    cp = _positive(parasitic_capacitance_F, 'parasitic capacitance', zero=True)
    frequency_dependent_cp = capacitances_F is not None
    if frequency_dependent_cp:
        capacitances = np.asarray(capacitances_F, dtype=float)
        if capacitances.shape != input_frequencies.shape or not np.isfinite(capacitances).all() or np.any(capacitances < 0):
            raise ValueError('Capacitance samples must match the input frequencies and be finite nonnegative values')
        capacitances = capacitances[np.argsort(input_frequencies)]
    else:
        capacitances = np.full(len(frequencies), cp)
        if evaluate_capacitance is not None:
            raise ValueError('A capacitance refinement callback requires capacitances_F samples')
    tangent = _positive(dielectric_loss_tangent, 'dielectric loss tangent', zero=True)
    if tangent and not np.any(capacitances > 0):
        raise ValueError('Dielectric loss needs a nonzero extracted parasitic capacitance')
    interpolation_relative_tolerance = _positive(interpolation_relative_tolerance, 'interpolation tolerance')
    if (isinstance(max_refinement_evaluations, bool) or not 0 <= max_refinement_evaluations <= 100
            or int(max_refinement_evaluations) != max_refinement_evaluations):
        raise ValueError('Refinement budget must be an integer from 0 to 100')
    max_refinement_evaluations = int(max_refinement_evaluations)
    assumptions, warnings = [], []
    if not frequency_dependent_cp:
        assumptions.append('Parasitic capacitance is a frequency-independent lumped input; Cp(f) is not independently verified')
    esr, esl = circuit.get('capacitor_esr_ohm'), circuit.get('capacitor_esl_H')
    for name, value in (('capacitor_esr_ohm', esr), ('capacitor_esl_H', esl)):
        if value is None:
            assumptions.append(name+' was unspecified; ideal zero used')
    esr = _positive(esr or 0., 'capacitor ESR', zero=True)
    esl = _positive(esl or 0., 'capacitor ESL', zero=True)
    lead_r = _positive(circuit.get('lead_resistance_ohm', 0.), 'lead resistance', zero=True)
    lead_l = _positive(circuit.get('lead_inductance_H', 0.), 'lead inductance', zero=True)
    temperature = _positive(receiver.get('coil_temperature_K', 298.15), 'coil temperature')
    cap_temperature = _positive(circuit.get('capacitor_temperature_K', temperature), 'capacitor temperature')
    dielectric_temperature = _positive(temperature if dielectric_temperature_K is None else dielectric_temperature_K,
                                       'dielectric temperature')
    beta = circuit.get('external_coupling_beta')
    coupling = circuit.get('external_coupling', 'unspecified')
    if beta is not None:
        beta = _positive(beta, 'external coupling beta', zero=True)
    elif coupling == 'critical':
        beta = 1.
    elif coupling not in ('weak', 'unspecified'):
        raise ValueError('Unknown external coupling; specify beta or critical/weak/unspecified')
    if beta is None:
        warnings.append('External coupling has no quantitative value: Qloaded is undetermined')
    if circuit.get('matching', 'ideal') != 'ideal':
        raise ValueError('A specified matching network requires its actual circuit; ideal matching cannot substitute')
    supplied_c = circuit.get('tuning_capacitance_F')
    if supplied_c is not None:
        supplied_c = _positive(supplied_c, 'tuning capacitance')
    count, errors, capacitance_errors, impedance_errors, convergence = 0, [], [], [], False
    winding_verified, capacitance_verified = False, False
    final_error = None

    def build():
        winding, method = _interpolator(frequencies, impedances)
        capacitance_at = PchipInterpolator(frequencies, capacitances, extrapolate=False)
        def parallel(f):
            w = 2*math.pi*np.asarray(f)
            z = winding(f)
            cp_at = capacitance_at(f)
            return z/(1+(w*cp_at*tangent+1j*w*cp_at)*z)
        available_x = float(parallel(target).imag)+2*math.pi*target*(esl+lead_l)
        capacitance = supplied_c
        if capacitance is None:
            if available_x <= 0:
                raise ValueError('Winding is not inductive at target; positive series tuning C cannot tune it')
            capacitance = 1/(2*math.pi*target*available_x)
        def internal(f):
            w = 2*math.pi*np.asarray(f)
            return parallel(f)+lead_r+esr+1j*(w*(lead_l+esl)-1/(w*capacitance))
        external_r = float(internal(target).real)*beta if beta is not None else None
        loaded = (lambda f: internal(f)+external_r) if external_r is not None else None
        return winding, parallel, internal, loaded, capacitance, external_r, method, capacitance_at

    while True:
        winding, parallel, internal, loaded, capacitance, external_r, method, capacitance_at = build()
        internal_response, display_points = _response(internal, frequencies[0], frequencies[-1], target)
        loaded_response, loaded_points = (_response(loaded, frequencies[0], frequencies[-1], target)
                                         if loaded else (dict(status='coupling_unspecified', Q=None,
                                         bandwidth_hz=None, resonance_frequency_hz=None,
                                         half_power_frequencies_hz=None), np.array([])))
        display_points = np.unique(np.r_[display_points, loaded_points])
        if evaluate_impedance is None or count >= max_refinement_evaluations:
            break
        candidates = [target]
        for response in (internal_response, loaded_response):
            candidates += [response.get('resonance_frequency_hz')]
            candidates += response.get('half_power_frequencies_hz') or []
        candidates = sorted(set(float(x) for x in candidates if x is not None and
                                all(abs(x-f) > max(target*1e-10, 1e-8) for f in frequencies)))
        if not candidates:
            break
        new_f, new_z, new_c, local_errors, local_z_errors, local_c_errors = [], [], [], [], [], []
        for frequency in candidates[:max_refinement_evaluations-count]:
            estimate = complex(winding(frequency))
            solved = complex(evaluate_impedance(frequency))
            if not math.isfinite(solved.real) or not math.isfinite(solved.imag) or solved.real <= 0:
                raise ValueError('Refined impedance is nonfinite or nonpassive')
            # R error is checked separately: a large inductive X must not hide
            # an inaccurate small resistance (which controls Q and thermal noise).
            error = max(abs(solved.real-estimate.real)/solved.real,
                        abs(solved.imag-estimate.imag)/max(abs(solved.imag), solved.real))
            estimate_cp = float(capacitance_at(frequency))
            solved_cp = (_positive(evaluate_capacitance(frequency), 'refined capacitance', zero=True)
                         if frequency_dependent_cp and evaluate_capacitance is not None else estimate_cp)
            cp_error = abs(solved_cp-estimate_cp)/max(abs(solved_cp), 1e-30)
            local_errors.append(float(max(error, cp_error)))
            local_z_errors.append(float(error)); local_c_errors.append(float(cp_error))
            new_f.append(frequency); new_z.append(solved); new_c.append(solved_cp)
        count += len(new_f); errors.extend(local_errors)
        impedance_errors.extend(local_z_errors)
        if frequency_dependent_cp and evaluate_capacitance is not None:
            capacitance_errors.extend(local_c_errors)
        new_order = np.argsort(np.r_[frequencies, new_f])
        capacitances = np.r_[capacitances, new_c][new_order]
        frequencies, impedances = _validated_samples(np.r_[frequencies, new_f], np.r_[impedances, new_z])
        final_error = max(local_errors) if local_errors else None
        # A budget-truncated round must not certify unchecked peak/half-power
        # candidates merely because its first solved point happened to agree.
        if (local_errors and len(new_f) == len(candidates)
                and max(local_errors) <= interpolation_relative_tolerance):
            winding_verified = True
            capacitance_verified = frequency_dependent_cp and evaluate_capacitance is not None
            convergence = winding_verified and (capacitance_verified or not frequency_dependent_cp)
            # Rebuild once with actual solved points before returning.
            evaluate_impedance = None
    w = 2*math.pi*target
    cp = float(capacitance_at(target))
    zcoil, zp, zint = complex(winding(target)), complex(parallel(target)), complex(internal(target))
    transfer = 1/(1+(w*cp*tangent+1j*w*cp)*zcoil)
    scale = abs(transfer)**2
    dielectric_r = w*cp*tangent*abs(zp)**2
    extra_losses = [dict(id=name, resistance_ohm=float(resistance), temperature_K=float(temp))
                    for name, resistance, temp in [('parasitic_dielectric', dielectric_r, dielectric_temperature),
                                                  ('tuning_capacitor_esr', esr, cap_temperature),
                                                  ('lead_resistance', lead_r, temperature)] if resistance > 0]
    # Search for an actual sign crossing; a lumped 1/sqrt(LC) estimate is not a
    # measured/self-consistent self-resonance and is not labelled as one.
    parallel_x = np.imag(parallel(display_points))
    self_roots = [float(brentq(lambda f: float(parallel(f).imag), float(a), float(b)))
                  for a, b, xa, xb in zip(display_points[:-1], display_points[1:], parallel_x[:-1], parallel_x[1:])
                  if xa > 0 and xb <= 0]
    qcoil = float(zcoil.imag/zcoil.real) if zcoil.imag > 0 else None
    if not convergence:
        warnings.append('Source frequency interpolation (winding Z and supplied Cp samples) has not met independent refinement checks')
    if internal_response['status'] != 'resolved':
        warnings.append('Internal half-power bandwidth is not resolved within the solved sweep')
    display_z = internal(display_points)
    result = dict(format=FORMAT, model_version=MODEL_VERSION, phasor_convention='RMS exp(+j omega t)',
                topology='series_tuned__winding_parallel_lossy_C__series_ESR_ESL_leads',
                target_frequency_hz=float(target), tuning_capacitance_F=float(capacitance),
                tuning_mode='automatic_at_target' if supplied_c is None else 'specified',
                Qcoil=qcoil, Qinternal=internal_response['Q'], Qloaded=loaded_response['Q'],
                internal=internal_response, loaded=loaded_response, coupling_beta=beta,
                external_resistance_ohm=external_r,
                self_resonance_frequency_hz=self_roots[0] if self_roots else None,
                self_resonance_status='crossing_in_sweep' if self_roots else 'not_bracketed_in_sweep',
                target=dict(winding_impedance_ohm=_complex_pair(zcoil),
                            internal_impedance_ohm=_complex_pair(zint),
                            loaded_impedance_ohm=_complex_pair(loaded(target)) if loaded else None,
                            winding_resistance_ohm=float(zcoil.real), inductance_H=float(zcoil.imag/w),
                            internal_resistance_ohm=float(zint.real),
                            coil_current_per_terminal_current=_complex_pair(transfer),
                            loss_resistance_scale=float(scale), additional_loss_terms_per_A2=extra_losses,
                            loss_balance_relative=float(abs(zint.real-(zcoil.real*scale+dielectric_r+esr+lead_r))/zint.real)),
                interpolation=dict(method=method, sample_count=len(frequencies), refinement_evaluations=count,
                                   verified=convergence, tolerance=interpolation_relative_tolerance,
                                   maximum_observed_relative_error=max(errors) if errors else None,
                                   final_refinement_relative_error=final_error,
                                   winding_verified=winding_verified,
                                   capacitance_verified=capacitance_verified if frequency_dependent_cp else None,
                                   maximum_impedance_relative_error=max(impedance_errors) if impedance_errors else None,
                                   maximum_capacitance_relative_error=max(capacitance_errors) if capacitance_errors else None,
                                   extrapolation=False),
                parasitic=dict(model='extracted_frequency_samples' if frequency_dependent_cp else 'constant_lumped_assumption',
                               target_capacitance_F=cp, dielectric_loss_tangent=tangent,
                               relative_variation=(float(np.ptp(capacitances)/cp) if cp > 0 else None)),
                samples=dict(frequencies_hz=frequencies.tolist(), winding_impedance_ohm=[_complex_pair(z) for z in impedances],
                             parasitic_capacitances_F=capacitances.tolist()),
                response=dict(frequencies_hz=display_points.tolist(), internal_impedance_ohm=[_complex_pair(z) for z in display_z],
                              internal_current_per_volt_A_V=(1/np.abs(display_z)).tolist()),
                definitions=dict(Qcoil='untuned inductive winding X/R at target; not resonator Q',
                                 Qinternal='current-response peak frequency / internal half-power bandwidth',
                                 Qloaded='current-response peak frequency / bandwidth including referred external R',
                                 external_coupling='constant referred series R = beta * internal R at target',
                                 additional_loss_terms_per_A2='W per A_rms squared = ohm, referred to resonator terminal'),
                assumptions=assumptions, warnings=warnings)
    json.dumps(result, allow_nan=False)
    return result
