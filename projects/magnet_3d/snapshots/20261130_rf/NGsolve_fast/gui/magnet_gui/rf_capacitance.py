"""Dielectric-domain EQS extraction from actual conductor potentials.

This is a sequential conduction/displacement solve. A-v conductor potentials
and, optionally, its inductive electric field are prescribed inputs. Near
self resonance the electromagnetic/circuit system must be coupled again;
energy-derived capacitance is not an independent fitted self-resonance model.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import time
import numpy as np
from .rf_linear_backend import factorize_matrix

EPS0 = 8.8541878128e-12
MODEL = 'complex_dielectric_eqs/1.0'


def _positive(value, name, zero=False):
    try:
        number = float(value)
    except (TypeError,ValueError):
        raise ValueError(name+' must be a known finite number') from None
    if isinstance(value, bool) or not np.isfinite(number) or number < 0 or (not zero and number == 0):
        raise ValueError(name+' must be finite and '+('nonnegative' if zero else 'positive'))
    return number


@dataclass
class EQSState:
    mesh: object
    potential: object
    electric_field: object
    loss_density: object
    report: dict
    scale_m: float
    dielectric_regions: str

    def sample(self, points_m):
        """Sample complex physical E and nonnegative RMS loss density."""
        points = np.asarray(points_m,dtype=float)
        if points.ndim != 2 or points.shape[1] != self.mesh.dim or not np.isfinite(points).all():
            raise ValueError('Expected finite coordinates with mesh dimension')
        electric = np.full((len(points),self.mesh.dim), np.nan+1j*np.nan)
        loss = np.full(len(points),np.nan); valid = np.zeros(len(points),dtype=bool)
        allowed = self.mesh.MaterialCF({name:1. for name in self.dielectric_regions.split('|')},default=0.)
        for i, point in enumerate(points/self.scale_m):
            try:
                location = self.mesh(*point)
                if allowed(location) < .5:
                    continue
                electric[i] = self.electric_field(location)
                loss[i] = float(self.loss_density(location).real)
                valid[i] = True
            except (RuntimeError,ValueError,IndexError):
                continue
        return dict(E_V_m=electric, loss_W_m3=loss, valid=valid)


class _QuadratureRefinementNeeded(ArithmeticError):
    """Only the independent quadrature check failed; algebraic gates passed."""
    def __init__(self, diagnostic):
        self.diagnostic=diagnostic
        super().__init__('EQS quadrature accuracy requires a higher shared integration rule')


def solve_electroquasistatic(mesh, frequency_hz, boundary_potentials, materials,
                            dielectric_regions='air|FR4|water', scale_m=1., order=2,
                            outer_boundary='outer', inductive_electric_field=None,
                            terminal_voltage_rms_V=1., relative_tolerance=1e-8,
                            floating_groups=None, *, max_quadrature_refinements=2,
                            check_stop=None, progress=None, initial_integration_order=None):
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
    base_order=2*int(order)+10
    if initial_integration_order is None:
        initial_integration_order=base_order
    if (isinstance(initial_integration_order,bool) or not isinstance(initial_integration_order,int) or
            initial_integration_order<base_order or (initial_integration_order-base_order)%4 or
            initial_integration_order>base_order+4*max_quadrature_refinements):
        raise ValueError('EQS initial integration order must lie on the bounded refinement sequence')
    start=(initial_integration_order-base_order)//4
    history=[]
    for attempt in range(start,max_quadrature_refinements+1):
        if check_stop:check_stop()
        integration_order=2*int(order)+10+4*attempt
        if progress:
            progress(dict(stage='dielectric_quadrature',integration_order=integration_order,
                quadrature_attempt=len(history)+1,message='Solving EQS with an independently checked shared integration rule'))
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
            history[-1].update(accepted=True,stop_reason='quadrature_target_met',phase_seconds=report.get('phase_seconds',{}))
            all_phases={key:sum(row.get('phase_seconds',{}).get(key,0.) for row in history)
                        for key in set().union(*(row.get('phase_seconds',{}) for row in history))}
            report.update(quadrature_attempts=history,quadrature_refinements=len(history)-1,
                quadrature_stop_reason='quadrature_target_met',assembly_count=len(history),
                linear_solve_count=len(history)*(1+len(floating_groups or [])),
                initial_integration_order=initial_integration_order,
                skipped_lower_integration_rules=list(range(base_order,initial_integration_order,4)),
                total_phase_seconds=all_phases)
            return state
        # Failed-trial tracebacks must not retain a large LU factorization
        # while the next trial is assembled.
        import gc
        gc.collect()
    raise AssertionError('Unreachable EQS refinement state')


def _solve_electroquasistatic_order(mesh, frequency_hz, boundary_potentials, materials,
                            dielectric_regions='air|FR4|water', scale_m=1., order=2,
                            outer_boundary='outer', inductive_electric_field=None,
                            terminal_voltage_rms_V=1., relative_tolerance=1e-8,
                            floating_groups=None, *, integration_order=None, check_stop=None):
    """Solve div[(sigma+j omega epsilon)(Eind-grad(v))]=0.

    ``boundary_potentials`` maps exact mesh boundary names to complex volts
    or NGSolve coefficient functions in volts; hence actual layer/turn/via
    voltage differences can be imposed instead of assuming R/n or C/n.
    ``materials`` maps dielectric mesh material names to epsilon_r,
    loss_tangent and conductivity_S_m. Air defaults to vacuum. All others
    must be explicitly specified. ``inductive_electric_field`` is physical
    -j*omega*A [V/m] on this mesh, not A or j*omega*A.
    ``floating_groups`` lists boundary-name lists sharing one unknown additive
    potential. Each group has zero net complex current/charge; offsets are
    solved by a Schur complement, never fixed to an arbitrary magnetic gauge.
    """
    import ngsolve as ng
    started=time.perf_counter();phases={}
    f = _positive(frequency_hz,'frequency_hz'); omega = 2*math.pi*f
    scale = _positive(scale_m,'scale_m')
    voltage = complex(terminal_voltage_rms_V)
    if not np.isfinite(voltage) or voltage == 0:
        raise ValueError('Nonzero finite terminal reference voltage required')
    if isinstance(order,bool) or int(order) != order or not 1 <= order <= 6:
        raise ValueError('Invalid EQS order')
    if not boundary_potentials:
        raise ValueError('Actual conductor boundary potentials are required')
    present = set(mesh.GetMaterials())
    regions = [name for name in dielectric_regions.split('|') if name in present]
    if not regions:
        raise ValueError('No dielectric regions in mesh')
    boundaries = set(mesh.GetBoundaries())
    if set(boundary_potentials)-boundaries:
        raise ValueError('Unknown conductor-potential boundary')
    values = dict(boundary_potentials)
    if outer_boundary is not None:
        if outer_boundary not in boundaries:
            raise ValueError('Outer dielectric boundary not found')
        values[outer_boundary] = 0.
    groups = [list(group) for group in (floating_groups or [])]
    grouped = [boundary for group in groups for boundary in group]
    if any(not group for group in groups) or len(grouped) != len(set(grouped)):
        raise ValueError('Floating groups must be nonempty and disjoint')
    if set(grouped)-set(boundary_potentials) or outer_boundary in grouped:
        raise ValueError('Floating groups must contain prescribed conductor boundaries only')
    if groups and outer_boundary is None and set(grouped) == set(values):
        raise ValueError('Fully floating EQS needs an explicit remote reference boundary')
    epsilon = {}; tangent = {}; conductivity = {}
    for name in regions:
        record = materials.get(name, {'epsilon_r':1.,'loss_tangent':0.,'conductivity_S_m':0.} if name.lower() == 'air' else None)
        if record is None:
            raise ValueError('Missing dielectric properties: '+name)
        epsilon[name] = EPS0*_positive(record.get('epsilon_r'),'epsilon_r')
        tangent[name] = _positive(record.get('loss_tangent',0.),'loss_tangent',True)
        conductivity[name] = _positive(record.get('conductivity_S_m',0.),'conductivity_S_m',True)
    admittance = {name:conductivity[name]+omega*epsilon[name]*tangent[name]+1j*omega*epsilon[name] for name in regions}
    region_pattern = '|'.join(regions); region = mesh.Materials(region_pattern)
    kappa = mesh.MaterialCF(admittance,default=0.)
    space = ng.H1(mesh,order=int(order),complex=True,definedon=region,dirichlet='|'.join(values))
    u,v = space.TnT(); d = mesh.dim
    eind = inductive_electric_field
    if eind is None:
        eind = ng.CF(tuple(0. for _ in range(d)))
    # Curved meshes need one explicitly shared rule, not independently chosen
    # defaults for stiffness, impressed field and power. A higher-order energy
    # integral below checks accuracy separately from the discrete identity.
    integrate_order = int(integration_order if integration_order is not None else 2*int(order)+10)
    element_types = (ng.ET.TET,ng.ET.PRISM,ng.ET.PYRAMID,ng.ET.HEX) if d==3 else (ng.ET.TRIG,ng.ET.QUAD)
    rules={kind:ng.IntegrationRule(kind,integrate_order) for kind in element_types}
    finer_rules={kind:ng.IntegrationRule(kind,integrate_order+4) for kind in element_types}
    measure=ng.dx(definedon=region,intrules=rules)
    form = ng.BilinearForm(space,symmetric=True)
    form += kappa*(ng.grad(u)*ng.grad(v))*scale**(d-2)*measure
    load = ng.LinearForm(space)
    load += kappa*(eind*ng.grad(v))*scale**(d-1)*measure
    phases['setup_forms']=time.perf_counter()-started
    if check_stop:check_stop()
    step=time.perf_counter()
    form.Assemble()
    phases['stiffness_assembly']=time.perf_counter()-step
    if check_stop:check_stop()
    step=time.perf_counter()
    load.Assemble()
    phases['load_assembly']=time.perf_counter()-step
    if check_stop:check_stop()
    step=time.perf_counter()
    potential = ng.GridFunction(space)
    potential.Set(mesh.BoundaryCF(values,default=0),definedon=mesh.Boundaries('|'.join(values)))
    rhs = load.vec.CreateVector(); rhs.data = load.vec-form.mat*potential.vec
    phases['boundary_lift']=time.perf_counter()-step
    if check_stop:check_stop()
    inverse = factorize_matrix(form.mat,space.FreeDofs(),stage='eqs_rule_'+str(integrate_order))
    phases['factorization']=inverse.metadata['factorization_seconds']
    if check_stop:check_stop()
    potential.vec.data += inverse.solve(rhs)
    # Prescribed tangential potential variations are unchanged. Only one
    # constant per electrically connected floating group is solved here.
    floating_lifts = []; floating_shapes = []; offsets = np.zeros(len(groups),dtype=complex)
    step=time.perf_counter()
    if groups:
        baseline = load.vec.CreateVector(); baseline.data = form.mat*potential.vec-load.vec
        baseline_charges = np.zeros(len(groups),dtype=complex)
        schur = np.zeros((len(groups),len(groups)),dtype=complex)
        for group in groups:
            if check_stop:check_stop()
            lift = ng.GridFunction(space)
            lift.Set(mesh.BoundaryCF({name:float(name in group) for name in values},default=0),
                     definedon=mesh.Boundaries('|'.join(values)))
            shape = ng.GridFunction(space);shape.vec.data = lift.vec
            correction = load.vec.CreateVector();correction.data = -form.mat*lift.vec
            shape.vec.data += inverse.solve(correction)
            floating_lifts.append(lift);floating_shapes.append(shape)
        for i,lift in enumerate(floating_lifts):
            if check_stop:check_stop()
            baseline_charges[i] = np.vdot(lift.vec.FV().NumPy(),baseline.FV().NumPy())
            for j,shape in enumerate(floating_shapes):
                applied = load.vec.CreateVector();applied.data = form.mat*shape.vec
                schur[i,j] = np.vdot(lift.vec.FV().NumPy(),applied.FV().NumPy())
        if np.linalg.cond(schur) > 1e13:
            raise ArithmeticError('Floating EQS potential system is singular or poorly conditioned')
        offsets = np.linalg.solve(schur,-baseline_charges)
        for offset,shape in zip(offsets,floating_shapes):
            potential.vec.data += offset*shape.vec
    phases['floating_constraints_including_rhs']=time.perf_counter()-step
    phases['rhs_solves']=inverse.metadata['rhs_solve_seconds']
    inverse.close()
    step=time.perf_counter()
    residual = load.vec.CreateVector(); residual.data = form.mat*potential.vec-load.vec
    free = np.array(list(space.FreeDofs()),dtype=bool)
    # GridFunction.Set may itself extend the lifting into free interior DOFs.
    # Normalize by the actual reduced-system RHS after floating offsets, not
    # the correction RHS of that arbitrary (possibly already harmonic) lift.
    boundary_lift = load.vec.CreateVector();boundary_lift.data = potential.vec
    boundary_lift.FV().NumPy()[free] = 0.
    algebraic_rhs = load.vec.CreateVector();algebraic_rhs.data = load.vec-form.mat*boundary_lift
    rhs_norm = float(np.linalg.norm(algebraic_rhs.FV().NumPy()[free]))
    residual_absolute = float(np.linalg.norm(residual.FV().NumPy()[free]))
    relative = residual_absolute/max(rhs_norm,1e-300)
    phases['residual']=time.perf_counter()-step
    step=time.perf_counter()
    efield = eind-ng.grad(potential)/scale
    e2 = (efield*ng.Conj(efield)).real
    rows = [];quadrature_errors=[]
    for name in regions:
        if check_stop:check_stop()
        e_integral = float(ng.Integrate(e2*ng.dx(definedon=mesh.Materials(name),intrules=rules),mesh)*scale**d)
        if check_stop:check_stop()
        finer_integral = float(ng.Integrate(e2*ng.dx(definedon=mesh.Materials(name),intrules=finer_rules),mesh)*scale**d)
        quadrature_error=abs(finer_integral-e_integral)/max(abs(finer_integral),1e-300)
        quadrature_errors.append(quadrature_error)
        rows.append(dict(material=name, electric_field_integral_V2_m=e_integral,
                         quadrature_refinement_relative=float(quadrature_error),
                         dielectric_loss_W=float(omega*epsilon[name]*tangent[name]*e_integral),
                         conductivity_loss_W=float(conductivity[name]*e_integral),
                         electric_energy_J=float(.5*epsilon[name]*e_integral)))
    total_power = sum(r['dielectric_loss_W']+r['conductivity_loss_W'] for r in rows)
    electric_energy = sum(r['electric_energy_J'] for r in rows)
    boundary_complex = complex(np.vdot(potential.vec.FV().NumPy()[~free],residual.FV().NumPy()[~free]))
    impressed_complex = complex(ng.Integrate(kappa*(efield*ng.Conj(eind))*measure,mesh)*scale**d)
    complex_power = complex(total_power,2*omega*electric_energy)
    balance = abs(boundary_complex+impressed_complex-complex_power)/max(abs(complex_power),1e-300)
    group_currents = [complex(np.vdot(lift.vec.FV().NumPy(),residual.FV().NumPy())) for lift in floating_lifts]
    charge_scale = max(abs(complex_power)/abs(voltage),
                       float(np.linalg.norm(baseline_charges)) if groups else 0.,1e-300)
    charge_balance = max([abs(value) for value in group_currents]+[0.])/charge_scale
    quadrature_error=max(quadrature_errors,default=0.)
    phases['energy_loss_charge_integrals']=time.perf_counter()-step
    phases['total']=time.perf_counter()-started
    numerical_ok = (np.isfinite([relative,balance,charge_balance,quadrature_error]).all() and
                    relative <= relative_tolerance and balance < 1e-6 and charge_balance < 1e-7)
    if not numerical_ok:
        raise ArithmeticError(f'EQS solution not accepted: residual={relative:g}, power={balance:g}, charge={charge_balance:g}, quadrature={quadrature_error:g}; absolute={residual_absolute:g}, rhs={rhs_norm:g}')
    if quadrature_error >= 1e-5:
        raise _QuadratureRefinementNeeded(dict(integration_order=integrate_order,
            refined_integration_order=integrate_order+4,relative_residual=float(relative),
            power_balance_relative=float(balance),floating_charge_balance_relative=float(charge_balance),
            quadrature_refinement_relative=float(quadrature_error),accepted=False,
            stop_reason='quadrature_accuracy_not_met',phase_seconds=phases))
    loss_cf = mesh.MaterialCF({name:conductivity[name]+omega*epsilon[name]*tangent[name] for name in regions},default=0)*e2
    report = dict(model=MODEL,accepted=True,frequency_hz=f,phasor='RMS_exp(+j*omega*t)',
                  ndof=space.ndof, relative_residual=relative,power_balance_relative=float(balance),phase_seconds=phases,
                  residual_absolute=residual_absolute,reduced_rhs_norm=rhs_norm,
                  integration_order=integrate_order,refined_integration_order=integrate_order+4,
                  quadrature_refinement_relative=float(quadrature_error),quadrature_tolerance=1e-5,
                  loss_by_material=rows,dielectric_and_conductive_loss_W=total_power,
                  electric_energy_J=electric_energy,
                  energy_equivalent_capacitance_F=2*electric_energy/abs(voltage)**2,
                  equivalent_parallel_conductance_S=total_power/abs(voltage)**2,
                  terminal_reference_voltage_rms_V=voltage,
                  inductive_electric_field_included=inductive_electric_field is not None,
                  boundary_complex_power_VA=boundary_complex,impressed_complex_power_VA=impressed_complex,
                  floating_groups=groups,floating_potential_offsets_V=offsets.tolist(),
                  floating_group_net_current_A=group_currents,floating_charge_balance_relative=float(charge_balance),
                  dimension=d, dimensional_power='W' if d == 3 else 'W/m',
                  approximation='Sequential field/circuit coupling; re-couple near self resonance.',
                  limitations=['Conductor potentials are prescribed by the magnetic/circuit solution.',
                               'Outer-domain and mesh convergence remain required.',
                               'Energy-equivalent C is not an independently verified resonant frequency.'])
    return EQSState(mesh,potential,efield,loss_cf,report,scale,region_pattern)


def reduce_capacitance_matrix(capacitance_F, node_voltage_ratios, dielectric_conductance_S=None):
    """Reduce an extracted Maxwell matrix using actual complex node voltages.

    Matrix symmetry/passivity is checked; arbitrary independent layer-count
    scaling is deliberately absent. Matrix includes the chosen reference.
    """
    c = np.asarray(capacitance_F,dtype=float)
    v = np.asarray(node_voltage_ratios,dtype=complex)
    if c.ndim != 2 or c.shape[0] != c.shape[1] or v.shape != (len(c),) or not np.isfinite(c).all() or not np.isfinite(v).all():
        raise ValueError('Invalid capacitance matrix or node voltages')
    tolerance = max(np.linalg.norm(c),1e-300)*1e-10
    if not np.allclose(c,c.T,rtol=1e-10,atol=tolerance) or np.linalg.eigvalsh(c).min() < -tolerance:
        raise ValueError('Capacitance matrix must be symmetric positive semidefinite')
    capacitance = max(0.,float(np.vdot(v,c@v).real))
    result = dict(capacitance_F=capacitance, node_count=len(v), voltage_ratios=v.tolist())
    if dielectric_conductance_S is not None:
        g = np.asarray(dielectric_conductance_S,dtype=float)
        if g.shape != c.shape or not np.isfinite(g).all() or not np.allclose(g,g.T,rtol=1e-10,atol=1e-30) or np.linalg.eigvalsh(g).min() < -max(np.linalg.norm(g),1e-300)*1e-10:
            raise ValueError('Loss matrix must be symmetric positive semidefinite')
        result['conductance_S'] = max(0.,float(np.vdot(v,g@v).real))
    return result


def extract_capacitance_matrix(mesh, conductor_boundaries, materials,
                               dielectric_regions='air|FR4', scale_m=1., order=2,
                               outer_boundary='outer', frequency_hz=1e6):
    """Laplace basis extraction of a Maxwell C and perturbative loss G matrix.

    Each key identifies one independently equipotential conductor/net, and
    each value is a list of its exact boundary names. Joined vias/layers must
    belong to the SAME key. Voltage variations along a real winding instead
    require segmented nodes or the A-v boundary-potential EQS interface above.
    Loss conductance is an energy perturbation of the lossless Laplace field;
    use the complex EQS solve for strongly conductive or dissimilar-loss media.
    """
    import ngsolve as ng
    names = list(conductor_boundaries)
    if not names:
        raise ValueError('No conductor nets')
    assigned = [boundary for name in names for boundary in conductor_boundaries[name]]
    if len(assigned) != len(set(assigned)):
        raise ValueError('A boundary cannot belong to different conductor nets')
    lossless = {name:dict(record,conductivity_S_m=0.,loss_tangent=0.) for name,record in materials.items()}
    states = []
    for target in names:
        potentials = {boundary:float(name == target) for name in names for boundary in conductor_boundaries[name]}
        states.append(solve_electroquasistatic(mesh,frequency_hz,potentials,lossless,
                       dielectric_regions,scale_m,order,outer_boundary))
    c = np.zeros((len(names),len(names))); g = c.copy(); omega = 2*math.pi*frequency_hz
    region_names = states[0].dielectric_regions.split('|')
    region_c = {}; region_g = {}
    for region in region_names:
        material = materials.get(region, {'epsilon_r':1.,'loss_tangent':0.,'conductivity_S_m':0.})
        epsilon = EPS0*_positive(material['epsilon_r'],'epsilon_r')
        loss = _positive(material.get('conductivity_S_m',0.),'conductivity_S_m',True)+omega*epsilon*_positive(material.get('loss_tangent',0.),'loss_tangent',True)
        rc = np.zeros_like(c); rg = np.zeros_like(g)
        for i in range(len(names)):
            for j in range(i,len(names)):
                integral = float(ng.Integrate((states[i].electric_field*ng.Conj(states[j].electric_field)).real,
                                 mesh,definedon=mesh.Materials(region),order=2*int(order)+4)*scale_m**mesh.dim)
                rc[i,j] = rc[j,i] = epsilon*integral
                rg[i,j] = rg[j,i] = loss*integral
        c += rc; g += rg; region_c[region] = rc; region_g[region] = rg
    return dict(model='Laplace_Maxwell_C_matrix/1.0',node_names=names,capacitance_F=c,
                dielectric_conductance_S=g,capacitance_by_material_F=region_c,
                conductance_by_material_S=region_g,frequency_hz=frequency_hz,
                loss_model='Perturbative loss on lossless Laplace basis',
                states=states)
