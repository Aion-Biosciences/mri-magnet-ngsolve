"""Litz local models with explicit transposition and field assumptions.

The analytical homogenization is a reduced Maxwell-Garnett cylinder model,
not a product-specific prediction. The companion complex FEM resolves all
insulated strands in a straight cross section and can impose either ideal
equal currents or a common longitudinal voltage. Neither verifies unknown
three-dimensional twist/termination geometry.
"""
from __future__ import annotations

import math
import numpy as np
from scipy.special import ive
from .rf_analytic import MU0, round_wire_impedance

MODEL = 'litz_local_cylinder/1.0'
SOURCES = [
    'https://ryz.ece.illinois.edu/pdf/compel2014.pdf',
    'https://www.research-collection.ethz.ch/items/c4cc7c7b-d88e-4216-944a-a9f3b385d32d',
    'https://eprints.lib.hokudai.ac.jp/repo/huscap/all/68966/manuscript.pdf',
]


def _positive(value, name, zero=False):
    try:
        number = float(value)
    except (TypeError,ValueError):
        raise ValueError(name+' must be a known finite number') from None
    if isinstance(value, bool) or not np.isfinite(number) or number < 0 or (not zero and number == 0):
        raise ValueError(name+' must be finite and '+('nonnegative' if zero else 'positive'))
    return number


def litz_constitutive(frequency_hz, bare_diameter_m=40e-6, strands=60,
                      bundle_diameter_m=.00045, sigma_S_m=58e6,
                      insulated_diameter_m=None, twist_pitch_m=None):
    """Reduced axial complex conductivity and transverse permeability.

    The exact isolated-strand m=0 diffusion gives axial skin resistance and
    internal inductance. Exact m=1 diffusion gives the cylinder dipole for a
    transverse field. The 2-D Maxwell-Garnett relation mixes that dipole with
    air; it is NOT an exact finite-bundle proximity solution. Complex sigma
    and mu use exp(+j omega t); both dissipate positive power. Do not also add
    a separate Bessel skin/proximity resistance to these constitutive terms.
    """
    f = _positive(frequency_hz, 'frequency_hz')
    diameter = _positive(bare_diameter_m, 'bare_diameter_m')
    bundle = _positive(bundle_diameter_m, 'bundle_diameter_m')
    sigma = _positive(sigma_S_m, 'sigma_S_m')
    if isinstance(strands, bool) or int(strands) != strands or not 1 <= strands <= 1000:
        raise ValueError('strands must be an integer in [1,1000]')
    n = int(strands); radius = diameter/2; area = math.pi*(bundle/2)**2
    fill = n*(diameter/bundle)**2
    if fill >= math.pi/(2*math.sqrt(3)) or fill <= 0:
        raise ValueError('Copper fill exceeds close-packed round-wire limit')
    if insulated_diameter_m is not None:
        insulated = _positive(insulated_diameter_m, 'insulated_diameter_m')
        if insulated < diameter or n*(insulated/bundle)**2 >= math.pi/(2*math.sqrt(3)):
            raise ValueError('Insulated strands do not fit the specified bundle')
    omega = 2*math.pi*f; qa = np.sqrt(1j*omega*MU0*sigma)*radius
    dipole = 2*ive(1, qa)/(qa*ive(0, qa))-1
    mu_eff = complex((1+fill*dipole)/(1-fill*dipole))
    zstrand = round_wire_impedance(radius, f, sigma_S_m=sigma)
    zparallel = zstrand/n
    # Unknown twist is not silently interpreted as a verified transposition.
    length_factor = 1.
    if twist_pitch_m is not None:
        pitch = _positive(twist_pitch_m, 'twist_pitch_m')
        # Uniform cross-section radial second-moment approximation only.
        length_factor = float(math.sqrt(1+(2*math.pi/pitch)**2*(bundle/2)**2/2))
        zparallel *= length_factor
    proximity = float(-2*math.pi*omega*radius**2/MU0*dipole.imag)
    return dict(model=MODEL, phasor='RMS_exp(+j*omega*t)', frequency_hz=f,
                longitudinal_impedance_ohm_m=complex(zparallel),
                sigma_parallel_complex_S_m=complex(1/(area*zparallel)),
                transverse_relative_mu=mu_eff, copper_fill=fill,
                isolated_strand_proximity_W_m_T2=max(0., proximity),
                independent_strands_proximity_W_m_T2=max(0., n*proximity),
                strand_internal_impedance_ohm_m=zstrand,
                assumed_twist_length_factor=length_factor,
                assumed_current_distribution='equal longitudinal strand currents',
                transverse_mixing='2D Maxwell-Garnett isolated cylinder dipoles',
                optimization_eligible=False,
                limitations=['Finite-bundle interactions require cross-section FEM verification.',
                             'Unknown twist and termination imbalance are not verified.',
                             'Twist length factor is a radial-average approximation, not a helical field solve.',
                             'No transverse conduction between insulated strands.'])


def strand_centers(strands, insulated_diameter_m, bundle_diameter_m=None):
    """Deterministic close-spaced hexagonal local specimen, not product CAD."""
    if isinstance(strands, bool) or int(strands) != strands or not 1 <= strands <= 1000:
        raise ValueError('Invalid strand count')
    n = int(strands); spacing = _positive(insulated_diameter_m, 'insulated_diameter_m')
    extent = int(math.ceil(math.sqrt(n)))+1
    candidates = [(spacing*(i+j/2), spacing*math.sqrt(3)*j/2)
                  for i in range(-extent, extent+1) for j in range(-extent, extent+1)]
    candidates.sort(key=lambda p: (round((p[0]**2+p[1]**2)/spacing**2, 10), math.atan2(p[1],p[0])))
    centers = np.array(candidates[:n], dtype=float)
    centers -= centers.mean(axis=0)
    envelope = 2*(float(np.linalg.norm(centers, axis=1).max())+spacing/2)
    if bundle_diameter_m is not None and envelope > float(bundle_diameter_m)*(1+1e-12):
        raise ValueError(f'Explicit hexagonal strand specimen needs diameter >= {envelope:g} m')
    return centers


def solve_bundle_cross_section(frequency_hz, strands=20, bare_diameter_m=40e-6,
                               insulated_diameter_m=46e-6, bundle_diameter_m=None,
                               sigma_S_m=58e6, current_rms_A=1.,
                               incident_B_rms_T=(0., 0.), current_constraint='equal',
                               mesh_size_strand_radius=.65, outer_radius_factor=4.,
                               order=2, relative_tolerance=1e-8, rotation_deg=0.,
                               extrude_length_m=None, strand_currents_rms_A=None):
    """Resolve all round strands with 2-D complex scalar diffusion FEM.

    A_z is represented as a=j*omega*A_z. Each equal-current strand has a
    longitudinal drive e_i, with J_i=sigma*(e_i-a). The alternative common
    drive imposes equal voltage and allows unequal complex strand currents.
    Outer A prescribes uniform incident B plus an ideal remote coaxial return
    for the net current; external inductance depends on this return radius.
    Reported Joule power is gauge independent; no separate skin term is added.
    """
    f = _positive(frequency_hz, 'frequency_hz')
    diameter = _positive(bare_diameter_m, 'bare_diameter_m')
    insulated = _positive(insulated_diameter_m, 'insulated_diameter_m')
    if insulated <= diameter:
        raise ValueError('Insulation must separate the conductive strands')
    sigma = _positive(sigma_S_m, 'sigma_S_m')
    hfactor = _positive(mesh_size_strand_radius, 'mesh_size_strand_radius')
    outer_factor = _positive(outer_radius_factor, 'outer_radius_factor')
    if outer_factor < 2 or current_constraint not in ('equal', 'common_voltage'):
        raise ValueError('Invalid outer radius or current constraint')
    if isinstance(order, bool) or int(order) != order or not 1 <= order <= 5:
        raise ValueError('Invalid finite-element order')
    current = complex(current_rms_A); incident = np.asarray(incident_B_rms_T, dtype=complex)
    if not np.isfinite(current) or incident.shape != (2,) or not np.isfinite(incident).all():
        raise ValueError('Nonfinite current or incident transverse field')
    centers = strand_centers(strands, insulated, bundle_diameter_m)
    angle = math.radians(float(rotation_deg))
    centers = centers @ np.array([[math.cos(angle),math.sin(angle)],[-math.sin(angle),math.cos(angle)]])
    n = len(centers); scale = diameter/2; omega = 2*math.pi*f
    prescribed = None
    if strand_currents_rms_A is not None:
        prescribed = np.asarray(strand_currents_rms_A,dtype=complex)
        if current_constraint != 'equal' or prescribed.shape != (n,) or not np.isfinite(prescribed).all():
            raise ValueError('Per-strand currents require equal/independent constraints and N finite values')
        current = complex(prescribed.sum())
    specimen_radius = float(np.linalg.norm(centers, axis=1).max())+insulated/2
    outer_radius = max(2*scale, specimen_radius)*outer_factor
    import ngsolve as ng
    ng.SetNumThreads(1)
    if extrude_length_m is None:
        from netgen.geom2d import SplineGeometry
        geometry = SplineGeometry()
        geometry.AddCircle((0,0), outer_radius/scale, leftdomain=1, rightdomain=0, bc='outer')
        geometry.SetMaterial(1,'air'); geometry.SetDomainMaxH(1, max(1., outer_radius/scale/9))
        for i, center in enumerate(centers):
            geometry.AddCircle(tuple(center/scale), 1., leftdomain=i+2, rightdomain=1, bc=f'strand_{i}')
            geometry.SetMaterial(i+2,f'cu_{i}'); geometry.SetDomainMaxH(i+2,hfactor)
        mesh = ng.Mesh(geometry.GenerateMesh(maxh=max(1.,outer_radius/scale/9)))
        normalized_extrusion = 1.
    else:
        from netgen.occ import Cylinder,Pnt,Z,Glue,OCCGeometry
        length = _positive(extrude_length_m,'extrude_length_m')
        normalized_extrusion = length/scale
        outer = Cylinder(Pnt(0,0,0),Z,outer_radius/scale,normalized_extrusion)
        outer.faces.name='outer';outer.faces.Min(Z).name='end';outer.faces.Max(Z).name='end'
        strands_cad=[]
        for i,center in enumerate(centers):
            cylinder=Cylinder(Pnt(center[0]/scale,center[1]/scale,0),Z,1.,normalized_extrusion)
            cylinder.mat(f'cu_{i}');cylinder.maxh=hfactor;cylinder.faces.name=f'strand_{i}'
            strands_cad.append(cylinder)
        metal=Glue(strands_cad)
        air=outer-metal;air.mat('air')
        geometry=OCCGeometry(Glue([air]+strands_cad))
        mesh=ng.Mesh(geometry.GenerateMesh(maxh=max(1.,outer_radius/scale/9)))
    mesh.Curve(max(3,int(order)))
    a_space = ng.H1(mesh, order=int(order), complex=True, dirichlet='outer')
    drive_count = n if current_constraint == 'equal' else 1
    space = ng.FESpace([a_space]+[ng.NumberSpace(mesh,complex=True) for _ in range(drive_count)])
    trial, test = space.TnT(); a, va = trial[0], test[0]
    form = ng.BilinearForm(space, symmetric=True)
    form += ng.grad(a)*ng.grad(va)/(1j*omega*MU0*normalized_extrusion)*ng.dx(bonus_intorder=8)
    load = ng.LinearForm(space)
    # Constraint rows are weighted only once; sum for common voltage gives I.
    for i in range(n):
        drive_i = i+1 if current_constraint == 'equal' else 1
        e, ve = trial[drive_i], test[drive_i]
        form += sigma*scale**2/normalized_extrusion*(a-e)*(va-ve)*ng.dx(definedon=mesh.Materials(f'cu_{i}'),bonus_intorder=8)
    mesh_area = float(ng.Integrate(1, mesh, order=2*int(order)+4))
    for i in range(drive_count):
        # NumberSpace basis is constant 1. Normalize by total mesh area.
        target = current/drive_count if prescribed is None else prescribed[i]
        load += target/mesh_area*test[i+1]*ng.dx(bonus_intorder=8)
    form.Assemble(); load.Assemble()
    field = ng.GridFunction(space)
    boundary = 1j*omega*scale*(incident[0]*ng.y-incident[1]*ng.x)
    field.components[0].Set(boundary, definedon=mesh.Boundaries('outer'))
    rhs = load.vec.CreateVector(); rhs.data = load.vec-form.mat*field.vec
    field.vec.data += form.mat.Inverse(space.FreeDofs(), inverse='umfpack')*rhs
    residual = load.vec.CreateVector(); residual.data = form.mat*field.vec-load.vec
    free = np.array(list(space.FreeDofs()),dtype=bool)
    relative = float(np.linalg.norm(residual.FV().NumPy()[free])/max(np.linalg.norm(rhs.FV().NumPy()[free]),1e-300))
    a_field = field.components[0]
    branch_currents = []; branch_drives = []; losses = []; losses_fields = []
    for i in range(n):
        drive_i = i+1 if current_constraint == 'equal' else 1
        e_field = field.components[drive_i]
        j_field = sigma*(e_field-a_field)
        region = mesh.Materials(f'cu_{i}')
        branch_currents.append(complex(ng.Integrate(j_field,mesh,definedon=region,order=2*int(order)+4)*scale**2/normalized_extrusion))
        branch_drives.append(complex(e_field.vec.FV().NumPy()[0]))
        losses.append(float(ng.Integrate(ng.Conj(j_field)*j_field/sigma,mesh,definedon=region,order=2*int(order)+4).real*scale**2/normalized_extrusion))
        losses_fields.append(j_field)
    # Boundary reaction contains power supplied by the prescribed external B.
    solution = field.vec.FV().NumPy(); residual_values = residual.FV().NumPy()
    boundary_power = float(np.vdot(solution[~free],residual_values[~free]).real)
    drive_power = float(sum((e*i.conjugate()).real for e,i in zip(branch_drives,branch_currents)))
    total_loss = sum(losses)
    power_relative = abs(drive_power+boundary_power-total_loss)/max(total_loss,abs(drive_power),abs(boundary_power),1e-300)
    current_error = abs(sum(branch_currents)-current)/max(abs(current),1.)
    accepted = relative <= relative_tolerance and power_relative <= 1e-7 and current_error <= 1e-6
    if not accepted:
        raise ArithmeticError(f'Litz local solve not accepted: residual={relative:g}, power={power_relative:g}, current={current_error:g}')
    z = None
    if current != 0 and np.all(incident == 0):
        z = sum(e*i.conjugate() for e,i in zip(branch_drives,branch_currents))/abs(current)**2
    return dict(model='explicit_strand_Az_2d/1.0' if extrude_length_m is None else 'explicit_strand_Az_extruded3d/1.0',
                dimension=mesh.dim, extrude_length_m=extrude_length_m,
                accepted=accepted, phasor='RMS_exp(+j*omega*t)',
                frequency_hz=f, strands=n, ndof=space.ndof, elements=mesh.ne,
                current_constraint=current_constraint, branch_current_rms_A=branch_currents,
                branch_longitudinal_voltage_V_m=branch_drives, strand_loss_W_m=losses,
                loss_W_m=total_loss, equivalent_impedance_ohm_m=z,
                drive_power_W_m=drive_power, boundary_power_W_m=boundary_power,
                relative_residual=relative, power_balance_relative=power_relative,
                current_constraint_error_A=float(current_error),
                centers_m=centers.tolist(), outer_radius_m=outer_radius,
                mesh_size_strand_radius=hfactor, order=int(order),
                optimization_eligible=False,
                limitations=['Straight local specimen; no helical/end-terminal field validation.',
                             'Extruded 3D verification uses invariant Az, not full helical vector A-v.',
                             'External reactance includes the specified ideal remote return.',
                             'Equal-current mode represents ideal transposition only.'])


def extract_bundle_impedance_matrix(frequency_hz, strands=20, max_strands=20, **kwargs):
    """Extract a straight-segment strand circuit from N independent FEM drives.

    Cost is explicit: N full solves in this reference implementation. Default
    guard keeps this suitable for small validation specimens. Z maps strand
    currents [A] to longitudinal voltages [V/m], including the specified ideal
    return's flux. The same return must be used in every circuit slice.
    """
    if strands > max_strands:
        raise ValueError('Matrix extraction exceeds the explicit strand-count solve budget')
    kwargs = dict(kwargs)
    for forbidden in ('current_constraint','strand_currents_rms_A','current_rms_A','incident_B_rms_T'):
        if forbidden in kwargs:
            raise ValueError('Matrix extraction controls '+forbidden)
    columns = []; reports = []
    for i in range(strands):
        currents = np.zeros(strands); currents[i] = 1.
        result = solve_bundle_cross_section(frequency_hz,strands=strands,
                        strand_currents_rms_A=currents,current_constraint='equal',**kwargs)
        columns.append(result['branch_longitudinal_voltage_V_m']); reports.append(result)
    impedance = np.asarray(columns,dtype=complex).T
    asymmetry = float(np.linalg.norm(impedance-impedance.T)/max(np.linalg.norm(impedance),1e-300))
    if asymmetry > 1e-6:
        raise ArithmeticError('Extracted strand circuit violates reciprocity')
    return dict(model='FEM_strand_impedance_matrix/1.0',frequency_hz=frequency_hz,
                impedance_ohm_m=impedance,reciprocity_relative=asymmetry,solves=reports,
                optimization_eligible=False)


def solve_transposition_circuit(slices, current_rms_A=1., termination_resistance_ohm=None,
                                connected_strands=None):
    """Connect explicit local FEM circuits through strand permutations.

    Each slice has impedance_ohm_m, length_m and an optional permutation
    (position index for each persistent physical strand). Optional
    induced_voltage_V_m represents the open-circuit response to imposed field.
    A supplied permutation can represent imperfect/partial radial exchange;
    no permutation is inferred from an unknown pitch or product name.
    End resistance belongs to each persistent strand, zero for ideal contacts.
    """
    if not slices:
        raise ValueError('At least one FEM circuit slice is required')
    first = np.asarray(slices[0]['impedance_ohm_m'],dtype=complex)
    if first.ndim != 2 or first.shape[0] != first.shape[1]:
        raise ValueError('Square strand impedance matrix required')
    n = len(first); ztotal = np.zeros_like(first); induced = np.zeros(n,dtype=complex)
    reordered = []
    for record in slices:
        z = np.asarray(record['impedance_ohm_m'],dtype=complex)
        length = _positive(record['length_m'],'length_m')
        if z.shape != first.shape or not np.isfinite(z).all():
            raise ValueError('Inconsistent strand matrix')
        norm = max(np.linalg.norm(z),1e-300)
        if np.linalg.norm(z-z.T) > 1e-7*norm or np.linalg.eigvalsh((z+z.conjugate().T)/2).min() < -1e-9*norm:
            raise ValueError('Strand matrix must be reciprocal and passive')
        permutation = np.asarray(record.get('permutation',range(n)))
        if permutation.dtype.kind not in 'iu' or sorted(permutation.tolist()) != list(range(n)):
            raise ValueError('Each physical strand must occupy exactly one slice position')
        zr = z[np.ix_(permutation,permutation)]*length
        er = np.asarray(record.get('induced_voltage_V_m',np.zeros(n)),dtype=complex)
        if er.shape != (n,) or not np.isfinite(er).all():
            raise ValueError('Invalid induced strand voltages')
        er = er[permutation]*length
        ztotal += zr; induced += er; reordered.append((zr,er))
    resistances = np.zeros(n) if termination_resistance_ohm is None else np.asarray(termination_resistance_ohm,dtype=float)
    if resistances.shape != (n,) or not np.isfinite(resistances).all() or np.min(resistances) < 0:
        raise ValueError('Termination resistances must be N nonnegative finite values')
    ztotal += np.diag(resistances)
    connected = np.ones(n,dtype=bool) if connected_strands is None else np.asarray(connected_strands,dtype=bool)
    if connected.shape != (n,) or not connected.any():
        raise ValueError('At least one connected strand is required')
    current = complex(current_rms_A)
    if not np.isfinite(current):
        raise ValueError('Nonfinite current')
    active = np.flatnonzero(connected); m = len(active)
    system = np.zeros((m+1,m+1),dtype=complex)
    system[:m,:m] = ztotal[np.ix_(active,active)]
    system[:m,m] = -1;system[m,:m] = 1
    rhs = np.r_[-induced[active],current]
    solution = np.linalg.solve(system,rhs)
    currents = np.zeros(n,dtype=complex);currents[active] = solution[:m]
    voltage = complex(solution[-1])
    segment_loss = [float(np.vdot(currents,z@currents).real) for z,e in reordered]
    termination_loss = float(np.sum(resistances*abs(currents)**2))
    input_power = float((voltage*current.conjugate()).real)
    induced_power = float(np.vdot(currents,induced).real)
    total_loss = sum(segment_loss)+termination_loss
    power_error = abs(input_power-induced_power-total_loss)/max(abs(input_power),abs(induced_power),total_loss,1e-300)
    if power_error > 1e-8:
        raise ArithmeticError('Transposition circuit power balance failed')
    has_external_field = bool(np.any(induced != 0))
    return dict(model='explicit_slice_transposition_circuit/1.0',strand_current_rms_A=currents,
                terminal_voltage_rms_V=voltage,equivalent_impedance_ohm=voltage/current if current else None,
                slice_loss_W=segment_loss,termination_loss_W=termination_loss,
                loss_W=None if has_external_field else total_loss,
                current_driven_loss_W=total_loss,external_field_loss_complete=not has_external_field,
                input_power_W=input_power,induced_voltage_power_W=induced_power,power_balance_relative=power_error,
                optimization_eligible=False,
                limitations=['Supplied permutations and local impedances require product-specific validation.',
                             'Longitudinal/end-field corrections need separate 3D validation.',
                             'Imposed-field proximity offsets are not contained in the impedance-only loss matrix.'])


def transposed_slice_average(frequency_hz, angles_deg=(0., 60., 120.), **kwargs):
    """Explicit multi-slice local comparison, with no invented twist precision.

    Rotates the complete strand cross section in a fixed external field. This
    samples rotation, not strand radial transposition; series circuit coupling
    between slices and physical helical/end effects are not solved here.
    """
    angles = list(angles_deg)
    if not angles:
        raise ValueError('At least one cross section is required')
    results = [solve_bundle_cross_section(frequency_hz, rotation_deg=a, **kwargs) for a in angles]
    return dict(model='rotating_cross_section_average/1.0', slices=results,
                mean_loss_W_m=float(np.mean([r['loss_W_m'] for r in results])),
                optimization_eligible=False,
                limitations=['Rotation is not full radial transposition or a helical 3D solve.'])
