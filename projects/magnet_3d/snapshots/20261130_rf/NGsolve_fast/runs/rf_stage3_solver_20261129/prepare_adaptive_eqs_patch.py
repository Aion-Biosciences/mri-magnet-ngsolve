"""Prepare a review copy only. Does not write shared solver source."""
from pathlib import Path
root=Path(__file__).resolve().parents[2]
source=(root/'gui/magnet_gui/rf_capacitance.py').read_text(encoding='utf-8')
start=source.index('def solve_electroquasistatic(')
private=source[start:].replace('def solve_electroquasistatic(', 'def _solve_electroquasistatic_order(',1)
private=private.replace('floating_groups=None):','floating_groups=None, *, integration_order=None, check_stop=None):',1)
private=private.replace('integrate_order = 2*int(order)+10','integrate_order = int(integration_order if integration_order is not None else 2*int(order)+10)',1)
old="""    accepted = relative <= relative_tolerance and balance < 1e-6 and charge_balance < 1e-7 and quadrature_error < 1e-5
    if not accepted:
        raise ArithmeticError(f'EQS solution not accepted: residual={relative:g}, power={balance:g}, charge={charge_balance:g}, quadrature={quadrature_error:g}; absolute={residual_absolute:g}, rhs={rhs_norm:g}')
"""
new="""    numerical_ok = (np.isfinite([relative,balance,charge_balance,quadrature_error]).all() and
                    relative <= relative_tolerance and balance < 1e-6 and charge_balance < 1e-7)
    if not numerical_ok:
        raise ArithmeticError(f'EQS solution not accepted: residual={relative:g}, power={balance:g}, charge={charge_balance:g}, quadrature={quadrature_error:g}; absolute={residual_absolute:g}, rhs={rhs_norm:g}')
    if quadrature_error >= 1e-5:
        raise _QuadratureRefinementNeeded(dict(integration_order=integrate_order,
            refined_integration_order=integrate_order+4,relative_residual=float(relative),
            power_balance_relative=float(balance),floating_charge_balance_relative=float(charge_balance),
            quadrature_refinement_relative=float(quadrature_error),accepted=False,
            stop_reason='quadrature_accuracy_not_met'))
"""
if old not in private:raise AssertionError('Source changed before preparation')
private=private.replace(old,new,1)
private=private.replace('    form.Assemble(); load.Assemble()',
    '    if check_stop:check_stop()\n    form.Assemble()\n    if check_stop:check_stop()\n    load.Assemble()\n    if check_stop:check_stop()',1)
private=private.replace("    inverse = form.mat.Inverse(space.FreeDofs(),inverse='umfpack')",
    "    if check_stop:check_stop()\n    inverse = form.mat.Inverse(space.FreeDofs(),inverse='umfpack')\n    if check_stop:check_stop()",1)
private=private.replace('        for group in groups:\n            lift',
    '        for group in groups:\n            if check_stop:check_stop()\n            lift',1)
private=private.replace('        for i,lift in enumerate(floating_lifts):\n            baseline_charges',
    '        for i,lift in enumerate(floating_lifts):\n            if check_stop:check_stop()\n            baseline_charges',1)
private=private.replace('    for name in regions:\n        e_integral',
    '    for name in regions:\n        if check_stop:check_stop()\n        e_integral',1)
private=private.replace('        finer_integral = float(ng.Integrate(e2',
    '        if check_stop:check_stop()\n        finer_integral = float(ng.Integrate(e2',1)
wrapper='''class _QuadratureRefinementNeeded(ArithmeticError):
    """Only the independent quadrature check failed; algebraic gates passed."""
    def __init__(self, diagnostic):
        self.diagnostic=diagnostic
        super().__init__('EQS quadrature accuracy requires a higher shared integration rule')


def solve_electroquasistatic(mesh, frequency_hz, boundary_potentials, materials,
                            dielectric_regions='air|FR4|water', scale_m=1., order=2,
                            outer_boundary='outer', inductive_electric_field=None,
                            terminal_voltage_rms_V=1., relative_tolerance=1e-8,
                            floating_groups=None, *, max_quadrature_refinements=2,
                            check_stop=None, progress=None):
    """Solve EQS with bounded, independently checked integration refinement.

    Each retry reassembles stiffness, impressed load and power with the same
    higher rule, then compares energy with another four-degree-higher rule.
    Only quadrature-only rejection can trigger a retry. Residual, power or
    floating-charge failure is never hidden by this mechanism. See the fixed
    integration solver below for boundary-potential and field conventions.
    """
    if isinstance(order,bool) or int(order)!=order or not 1<=order<=6:
        raise ValueError('Invalid EQS order')
    if (isinstance(max_quadrature_refinements,bool) or
            not isinstance(max_quadrature_refinements,int) or not 0<=max_quadrature_refinements<=3):
        raise ValueError('EQS quadrature refinements must be an integer in 0..3')
    history=[]
    for attempt in range(max_quadrature_refinements+1):
        if check_stop:check_stop()
        integration_order=2*int(order)+10+4*attempt
        if progress:
            progress(dict(stage='dielectric_quadrature',integration_order=integration_order,
                quadrature_attempt=attempt+1,message='Solving EQS with an independently checked shared integration rule'))
        try:
            state=_solve_electroquasistatic_order(mesh,frequency_hz,boundary_potentials,materials,
                dielectric_regions,scale_m,order,outer_boundary,inductive_electric_field,
                terminal_voltage_rms_V,relative_tolerance,floating_groups,
                integration_order=integration_order,check_stop=check_stop)
        except _QuadratureRefinementNeeded as error:
            history.append(dict(error.diagnostic))
            if attempt==max_quadrature_refinements:
                raise ArithmeticError('EQS quadrature refinement limit reached; no field accepted: '+str(history)) from None
        else:
            if check_stop:check_stop()
            report=state.report
            history.append({key:report[key] for key in ('integration_order','refined_integration_order',
                'relative_residual','power_balance_relative','floating_charge_balance_relative','quadrature_refinement_relative')})
            history[-1].update(accepted=True,stop_reason='quadrature_target_met')
            report.update(quadrature_attempts=history,quadrature_refinements=attempt,
                quadrature_stop_reason='quadrature_target_met',assembly_count=attempt+1,
                linear_solve_count=(attempt+1)*(1+len(floating_groups or [])))
            return state
        # Failed-trial tracebacks must not retain a large LU factorization
        # while the next trial is assembled.
        import gc
        gc.collect()
    raise AssertionError('Unreachable EQS refinement state')


'''
out=Path(__file__).with_name('rf_capacitance_adaptive_draft.py')
out.write_text(source[:start]+wrapper+private,encoding='utf-8')
compile(out.read_text(encoding='utf-8'),str(out),'exec')
print(out)
