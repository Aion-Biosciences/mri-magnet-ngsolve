"""Practical CPU RF device model: finite PCB / stranded litz and metal reaction.

RMS phasors use exp(+j omega t). PCB current is a volume A-v solution. Litz
uses a conserved DC current template on its actual routed bundle, a coupled
circuit current and a transverse diffusion permeability; it is not solid wire.
Finite plated bodies use a coupled, layered surface-impedance condition with
an independent surface scalar potential, so surface charge conservation is
enforced. This is a reduced MQS model, with explicitly bounded sequential EQS.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import time
import numpy as np
from .rf_linear_backend import with_rf_execution, factorize_matrix, execution_report

MU0 = 4e-7*math.pi
EPS0 = 8.8541878128e-12
MODEL_VERSION = 'rf-device-coupled-mqs/1.0'


def _pair(value):
    return dict(real=float(complex(value).real), imag=float(complex(value).imag))


def _c(value):
    return complex(value['real'], value['imag']) if isinstance(value, dict) else complex(value)


def _voltage(config):
    return _c(config.get('actual_source_voltage_V',config['voltage_rms_V']))


def _json_safe(value):
    if isinstance(value, complex):
        return _pair(value)
    if isinstance(value, np.ndarray):
        return _json_safe(value.tolist())
    if isinstance(value, np.generic):
        return _json_safe(value.item())
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_safe(v) for v in value]
    return value


def _evaluated(design, material_id, frequency, bias=0., required=None, temperature_K=None):
    from .rf_material_law import evaluate_material
    material = design['materials'][material_id]
    temperature = (design['receiver']['temperature_K'] if material_id == 'water' else
                   material.get('temperature_K') or design['receiver']['coil_temperature_K'])
    options = dict(bias_A_m=bias, temperature_K=temperature if temperature_K is None else temperature_K,
                   allow_assumed=design['numerics']['allow_assumed_materials'],
                   magnetic_loss_model=material.get('magnetic_loss_model', 'unspecified'),
                   dielectric_loss_model=material.get('dielectric_loss_model', 'unspecified'))
    if required is not None:
        options['required'] = required
    return evaluate_material(material, frequency, **options)


def _body_impedances(design, records, frequency, bias_reader=None):
    from .rf_coatings import layered_surface_response
    result = []
    if records['bodies'] and design['coatings']['contact'] != 'conductive':
        raise ValueError('Coupled exterior RF model currently requires explicitly conductive body contacts')
    if records['bodies'] and design['coatings']['contact_resistance_ohm'] != 0:
        raise ValueError('Explicit zero body contact resistance is required; unknown/finite contacts need a resolved model')
    for body in records['bodies']:
        bias = 0.
        bias_data = None
        bias_position = body['center_m']
        bias_material = None
        if bias_reader is not None:
            bounds=np.asarray(body['bounds_m'])
            offsets=np.array([(x,y,z) for x in (.5,.25,.75,.1,.9) for y in (.5,.25,.75,.1,.9) for z in (.5,.25,.75,.1,.9)])
            candidates=bounds[0]+offsets*(bounds[1]-bounds[0])
            bias_data=bias_reader.evaluate(candidates*1000)
            matches=[i for i,name in enumerate(bias_data['material'])
                     if name==('steel' if body['role']=='yoke' else body['id'])]
            if not matches:
                raise ValueError('No saved-DC interior bias sample matches body material: '+body['id'])
            selected=matches[0]
            bias=float(bias_data['bias_norm_A_m'][selected]);bias_position=candidates[selected].tolist()
            bias_material=bias_data['material'][selected]
        substrate_id = 'SS400' if body['role'] == 'yoke' else 'NdFeB'
        substrate = _evaluated(design, substrate_id, frequency, bias)
        loss_prefix=body['id']+':'+body['boundary']
        substrate.update(id=loss_prefix+':substrate', material_id=substrate_id)
        stack = design['coatings']['yoke_layers' if body['role'] == 'yoke' else 'magnet_layers']
        layers = []
        # GUI records deposition from substrate outwards; impedance uses exposed
        # surface inwards. The existing finished dimensions are not enlarged.
        for index, layer in enumerate(reversed(stack)):
            thickness = layer.get('thickness_m')
            if thickness is None:
                raise ValueError('Unknown existing plating thickness: '+body['id'])
            material = _evaluated(design, layer['material_id'], frequency, bias)
            material.update(thickness_m=thickness, id=loss_prefix+':layer_'+str(index), material_id=layer['material_id'])
            layers.append(material)
        if body['additional_cu_m']:
            extra = _evaluated(design, 'Cu', frequency, bias)
            extra.update(id=loss_prefix+':additional_Cu', material_id='Cu', thickness_m=body['additional_cu_m'])
            layers.insert(0, extra)
        response = layered_surface_response(frequency, layers, substrate)
        q = np.sqrt(1j*2*math.pi*frequency*MU0*_c(substrate['mu_r'])*substrate['conductivity_S_m'])
        penetration = 1/float(q.real)
        ratio = body['minimum_extent_m']/penetration
        if ratio < 8:
            raise ValueError(f"IBC substrate is not thick: {body['id']} extent/penetration={ratio:.3g} < 8")
        result.append(dict(**body, response=_json_safe(response), bias_A_m=bias,
                           bias_source='saved DC material-verified interior sample' if bias_data is not None else 'explicit material scenario at zero bias',
                           bias_position_m=bias_position,bias_material=bias_material,
                           substrate_material_id=substrate_id, penetration_m=penetration,
                           thickness_to_penetration=ratio, layers=_json_safe(layers), substrate=_json_safe(substrate)))
    return result


def _spaces(mesh, config):
    import ngsolve as ng
    order = config['order']
    parts = [ng.HCurl(mesh, order=order, complex=True, dirichlet='outer', nograds=True)]
    ids = dict(a=0)
    volume = ('coil|sourcefeed' if config['kind'] == 'pcb' else '')
    if config['include_sample'] and config['water_sigma_S_m'] > 0:
        volume += ('|' if volume else '')+'sample'
    if volume:
        ids['v'] = len(parts)
        parts.append(ng.Compress(ng.H1(mesh, order=order+1, complex=True, definedon=mesh.Materials(volume))))
    ids['gauge'] = len(parts)
    parts.append(ng.H1(mesh, order=1, complex=True, dirichlet='outer'))
    if config['bodies']:
        ids['surface'] = len(parts)
        parts.append(ng.Compress(ng.H1(mesh, order=order+1, complex=True,
                                      definedon=mesh.Boundaries('metal_.*'))))
    return ng.FESpace(parts), ids, volume


def _pin_components(space, mesh, vb, pattern=None):
    """One harmless scalar-potential reference per connected FE component."""
    parent = {}
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]];i = parent[i]
        return i
    import re
    for element in mesh.Elements(vb):
        if pattern is not None and re.fullmatch(pattern, element.mat) is None:
            continue
        dofs = [d for d in space.GetDofNrs(element) if d >= 0]
        if not dofs:
            continue
        for d in dofs:
            parent.setdefault(d, d)
        root = find(dofs[0])
        for d in dofs[1:]:
            parent[find(d)] = root
    groups = {}
    for d in parent:
        groups.setdefault(find(d), []).append(d)
    # Constants live in vertex coefficients, not edge/interior bubbles. H1's
    # compressed numbering keeps vertices first; an arbitrary union-find root
    # can be a bubble and would then fail to fix the constant nullspace.
    return sorted(min(group) for group in groups.values())


def _template(mesh, config):
    """Conserved unit-current template; separate from numerical RF progress."""
    import ngsolve as ng
    space = ng.Compress(ng.H1(mesh, order=config['order']+1, complex=False,
                              definedon=mesh.Materials('coil|sourcefeed')))
    u, v = space.TnT()
    source = mesh.MaterialCF({'sourcefeed': ng.CF(tuple(config['source_direction']))/config['source_gap_m']},
                             default=ng.CF((0, 0, 0)))
    form = ng.BilinearForm(space, symmetric=True)
    form += ng.grad(u)*ng.grad(v)*ng.dx('coil|sourcefeed')
    rhs = ng.LinearForm(space);rhs += source*ng.grad(v)*ng.dx('coil|sourcefeed')
    form.Assemble();rhs.Assemble()
    if not np.isfinite(form.mat.AsVector().FV().NumPy()).all() or not np.isfinite(rhs.vec.FV().NumPy()).all():
        raise ValueError('Current-template assembly contains nonfinite values')
    free = ng.BitArray(space.FreeDofs())
    for d in _pin_components(space, mesh, ng.VOL, 'coil|sourcefeed'):
        free[d] = False
    solution = ng.GridFunction(space)
    inverse = factorize_matrix(form.mat, free, stage='litz_template')
    solution.vec.data = inverse.solve(rhs.vec)
    inverse.close()
    residual = rhs.vec.CreateVector();residual.data = form.mat*solution.vec-rhs.vec
    mask = np.asarray(list(free), dtype=bool)
    rel = float(np.linalg.norm(residual.FV().NumPy()[mask])/max(np.linalg.norm(rhs.vec.FV().NumPy()[mask]), 1e-300))
    flux = source-ng.grad(solution)
    current = float(ng.Integrate(flux*source, mesh, definedon=mesh.Materials('coil|sourcefeed'), order=2*config['order']+6))
    if not np.isfinite(rel) or rel > 1e-9 or current <= 0:
        raise ValueError('Conserved stranded-coil template failed its true residual gate')
    config['template_current_A'] = current
    config['template_residual'] = rel
    config['template_norm2_integral_m_inv'] = float(ng.Integrate((flux*flux)/current**2,mesh,
        definedon=mesh.Materials('coil|sourcefeed'),order=2*config['order']+8))
    return solution


def _coefficients(mesh, config, template=None):
    import ngsolve as ng
    omega = 2*math.pi*config['frequency_hz']
    one = ng.Id(3)
    source = mesh.MaterialCF({'sourcefeed': ng.CF(tuple(config['source_direction']))/config['source_gap_m']},
                             default=ng.CF((0, 0, 0)))
    sigma_map = {}
    if config['kind'] == 'pcb':
        sigma_map.update(coil=config['copper_sigma_S_m'], sourcefeed=config['copper_sigma_S_m'])
    if config['include_sample']:
        # Local MQS sample currents. Sequential EQS later replaces this loss.
        sigma_map['sample'] = config['water_sigma_S_m']
    sigma = mesh.MaterialCF(sigma_map, default=0)
    weight = None
    mu = mesh.MaterialCF({}, default=one*MU0)
    nu = mesh.MaterialCF({}, default=one/MU0)
    if template is not None:
        mask = mesh.MaterialCF({'coil': 1, 'sourcefeed': 1}, default=0)
        weight = mask*(source-ng.grad(template))/config['template_current_A']
        tangent = weight/ng.sqrt(weight*weight+1e-60)
        transverse = one-ng.OuterProduct(tangent, tangent)
        mur = _c(config['litz']['transverse_relative_mu'])
        mt = MU0*(one+(mur-1)*transverse)
        nt = (one+(1/mur-1)*transverse)/MU0
        mu = mesh.MaterialCF({'coil': mt, 'sourcefeed': mt}, default=one*MU0)
        nu = mesh.MaterialCF({'coil': nt, 'sourcefeed': nt}, default=one/MU0)
    return source, sigma, mu, nu, weight


@dataclass
class DeviceState:
    mesh: object
    solution: object
    config: dict
    report: dict
    template: object = None
    eqs_state: object = None
    recovered_potential: object = None

    def _fields(self):
        import ngsolve as ng
        _, ids, _ = _spaces(self.mesh, self.config)
        source, sigma, mu, nu, weight = _coefficients(self.mesh, self.config, self.template)
        a = self.solution.components[ids['a']]
        E = _voltage(self.config)*source-a
        if 'v' in ids:
            E -= self.config['scale_m']*ng.grad(self.solution.components[ids['v']])
        if self.config['kind'] == 'litz' and self.recovered_potential is not None:
            # Recovered bundle scalar potential is already in physical volts.
            E -= self.mesh.MaterialCF({'coil':ng.grad(self.recovered_potential),
                                      'sourcefeed':ng.grad(self.recovered_potential)},default=ng.CF((0,0,0)))
        B = ng.curl(a)/(1j*2*math.pi*self.config['frequency_hz'])
        J = sigma*E
        if self.config['kind'] == 'litz':
            J += _c(self.report['terminal_current_A'])*weight
        return B, E, J

    def sample(self, points_m):
        """Complex B/E/J per 1 A RMS terminal current, on the saved mesh only."""
        points = np.asarray(points_m, dtype=float)
        if points.ndim != 2 or points.shape[1] != 3 or len(points) > 1000000 or not np.isfinite(points).all():
            raise ValueError('Expected finite Nx3 SI sample positions, N <= 1e6')
        if not len(points):
            return dict(B_T=np.empty((0, 3), complex), E_V_m=np.empty((0, 3), complex),
                        J_A_m2=np.empty((0, 3), complex), conductor_mask=np.empty(0, bool),
                        field_normalization='1 A rms terminal current')
        mapped = self.mesh(points[:, 0], points[:, 1], points[:, 2])
        if np.any(mapped['nr'] < 0):
            raise ValueError('Sample point is outside the RF mesh or inside an excluded IBC body')
        B, E, J = self._fields()
        current = _c(self.report['terminal_current_A'])
        b = np.asarray(B(mapped)).reshape((-1, 3))/current
        import ngsolve as ng
        maskcf = self.mesh.MaterialCF({'coil': 1, 'sourcefeed': 1, 'sample': 1}, default=0)
        mask = np.asarray(maskcf(mapped)).reshape(-1) > .5
        e = np.full_like(b, complex(np.nan, np.nan));j = e.copy()
        if np.any(mask):
            e[mask] = np.asarray(E(mapped[mask])).reshape((-1, 3))/current
            j[mask] = np.asarray(J(mapped[mask])).reshape((-1, 3))/current
        dielectric_mask = np.zeros(len(points), dtype=bool)
        if self.eqs_state is not None:
            dielectric_cf = self.mesh.MaterialCF({name:1 for name in self.eqs_state.dielectric_regions.split('|')},default=0)
            dielectric_mask = np.asarray(dielectric_cf(mapped)).reshape(-1) > .5
            if np.any(dielectric_mask):
                ed = np.asarray(self.eqs_state.electric_field(mapped[dielectric_mask])).reshape((-1,3))/current
                e[dielectric_mask] = ed
                conductivity = self.mesh.MaterialCF(self.config['eqs']['conductivities_S_m'],default=0)
                j[dielectric_mask] = ed*np.asarray(conductivity(mapped[dielectric_mask])).reshape((-1,1))
        loss_cf = self._loss_density()
        density = np.asarray(loss_cf(mapped)).reshape(-1).real/abs(current)**2
        return dict(B_T=b, E_V_m=e, J_A_m2=j, conductor_mask=mask,
                    electric_mask=mask|dielectric_mask, loss_density_W_m3_per_A2=np.maximum(0.,density),
                    field_normalization='1 A rms terminal current')

    def _loss_density(self):
        import ngsolve as ng
        B,E,J=self._fields()
        _,_,_,nu,weight=_coefficients(self.mesh,self.config,self.template)
        if self.config['kind']=='pcb':
            sigma=self.mesh.MaterialCF({'coil':self.config['copper_sigma_S_m'],'sourcefeed':self.config['copper_sigma_S_m']},default=0)
            loss=sigma*ng.InnerProduct(E,E).real
        else:
            # Distribute the exactly reported longitudinal branch loss using
            # the conserved template's squared-current weighting.
            norm=ng.InnerProduct(weight,weight).real
            denominator=self.config.get('template_norm2_integral_m_inv')
            if denominator is None:
                denominator=float(ng.Integrate(norm,self.mesh,definedon=self.mesh.Materials('coil|sourcefeed'),order=2*self.config['order']+8))
            current=_c(self.report['terminal_current_A'])
            loss=_c(self.config['litz_series_impedance_ohm']).real*abs(current)**2*norm/denominator
            mask=self.mesh.MaterialCF({'coil':1,'sourcefeed':1},default=0)
            loss+=-2*math.pi*self.config['frequency_hz']*mask*(ng.InnerProduct(B,nu*B)).imag
        if self.eqs_state is not None:
            loss+=self.eqs_state.loss_density
        elif self.config['include_sample']:
            sigma=self.mesh.MaterialCF({'sample':self.config['water_sigma_S_m']},default=0)
            loss+=sigma*ng.InnerProduct(E,E).real
        return loss

    def save(self, directory):
        from .rf_solver import _save_mesh_archive
        if not self.report.get('accepted'):
            raise ValueError('Rejected RF fields cannot be persisted as accepted')
        path = Path(directory);path.mkdir(parents=True, exist_ok=False)
        _save_mesh_archive(self.mesh, path/'mesh.native.json')
        self.solution.Save(str(path/'solution.sol'))
        names = ['mesh.native.json', 'solution.sol']
        if self.template is not None:
            self.template.Save(str(path/'template.sol'));names.append('template.sol')
        if self.recovered_potential is not None:
            self.recovered_potential.Save(str(path/'recovered_potential.sol'));names.append('recovered_potential.sol')
        if self.eqs_state is not None:
            self.eqs_state.potential.Save(str(path/'eqs_potential.sol'));names.append('eqs_potential.sol')
        record = dict(format='magnet-rf-device-native/1.0', model_version=MODEL_VERSION,
                      config=self.config, report=self.report,
                      files={name: dict(bytes=(path/name).stat().st_size,
                                       sha256=hashlib.sha256((path/name).read_bytes()).hexdigest()) for name in names})
        (path/'metadata.json').write_text(json.dumps(_json_safe(record), ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
        return path


def load_device_state(directory):
    import ngsolve as ng
    from .rf_solver import _load_mesh_archive
    path = Path(directory).resolve()
    metadata = path/'metadata.json'
    if metadata.is_symlink() or metadata.stat().st_size > 32*1024**2:
        raise ValueError('RF device metadata exceeds the read limit')
    record = json.loads(metadata.read_text(encoding='utf-8'),
                        parse_constant=lambda v: (_ for _ in ()).throw(ValueError('Nonfinite metadata')))
    if record.get('format') != 'magnet-rf-device-native/1.0' or record.get('model_version') != MODEL_VERSION or not record.get('report', {}).get('accepted'):
        raise ValueError('Unsupported or unverified RF device state')
    config = record['config']
    expected = {'mesh.native.json', 'solution.sol'} | ({'template.sol'} if config['kind'] == 'litz' else set())
    if config.get('eqs'):
        expected.add('eqs_potential.sol')
        if config['kind']=='litz':expected.add('recovered_potential.sol')
    if set(record['files']) != expected or config['order'] not in (1, 2, 3) or config['kind'] not in ('pcb', 'litz'):
        raise ValueError('Invalid RF native space manifest')
    for name, item in record['files'].items():
        p = path/name
        if p.is_symlink() or not p.is_file() or p.stat().st_size != item['bytes'] or p.stat().st_size > 1024**3 or hashlib.sha256(p.read_bytes()).hexdigest() != item['sha256']:
            raise ValueError('RF native hash mismatch: '+name)
    mesh = _load_mesh_archive(path/'mesh.native.json')
    space, _, _ = _spaces(mesh, config)
    if space.ndof != record['report']['complex_dofs'] or space.ndof > 500000:
        raise ValueError('RF native space does not match the recorded bounded DOF count')
    solution = ng.GridFunction(space);solution.Load(str(path/'solution.sol'))
    template = None
    if config['kind'] == 'litz':
        s = ng.Compress(ng.H1(mesh, order=config['order']+1, complex=False, definedon=mesh.Materials('coil|sourcefeed')))
        template = ng.GridFunction(s);template.Load(str(path/'template.sol'))
    state=DeviceState(mesh, solution, config, record['report'], template)
    if config.get('eqs'):
        if config['kind']=='litz':
            space=ng.Compress(ng.H1(mesh,order=config['order']+1,complex=True,definedon=mesh.Materials('coil|sourcefeed')))
            state.recovered_potential=ng.GridFunction(space)
            state.recovered_potential.Load(str(path/'recovered_potential.sol'))
        from .rf_capacitance import EQSState
        eqs=config['eqs']
        space=ng.H1(mesh,order=eqs['order'],complex=True,definedon=mesh.Materials(eqs['regions']),dirichlet='|'.join(eqs['boundaries']))
        potential=ng.GridFunction(space);potential.Load(str(path/'eqs_potential.sol'))
        _,ids,_=_spaces(mesh,config)
        field=-solution.components[ids['a']]-ng.grad(potential)
        loss=mesh.MaterialCF(eqs['loss_admittance_S_m'],default=0)*ng.InnerProduct(field,field).real
        state.eqs_state=EQSState(mesh,potential,field,loss,record['report']['dielectric'],1.,eqs['regions'])
    return state


@with_rf_execution
def solve_device(project, design, frequency_hz, *, output_dir=None, bias_reader=None,
                 check_stop=None, progress=None, max_dofs=160000, maxh_m=None,
                 conductor_maxh_m=None, body_maxh_m=None, domain_padding_m=None,observation_maxh_m=None,
                 order=None, voltage_rms_V=1., residual_tolerance=None,
                 power_tolerance=1e-4, include_sample=True, solve_dielectric=True,
                 prepared_mesh=None, prepared_context=None, linear_backend=None,
                 worker_threads=None, fallback_backend=None, linear_ordering=None):
    """Return accepted report and native state; never accepts unconverged fields.

    ``prepared_mesh=(mesh, geometry_records)`` may reuse identical geometry in a
    frequency sweep. Mesh/domain convergence remain separate verification work.
    """
    import ngsolve as ng
    from .rf_schema import normalize_design
    from .rf_device_geometry import build_device_mesh,geometry_signature
    from .rf_preflight import require_nonmagnetic_volume
    started = time.perf_counter()
    phases = {}
    design = normalize_design(design)
    frequency_hz = float(frequency_hz)
    if not math.isfinite(frequency_hz) or frequency_hz <= 0 or voltage_rms_V <= 0:
        raise ValueError('Positive finite frequency and source voltage required')
    order = int(order or design['numerics']['order'])
    tolerance = float(residual_tolerance or design['numerics']['relative_tolerance'])
    if tolerance > 1e-8:
        raise ValueError('Device RF acceptance requires true residual tolerance <= 1e-8')
    if not isinstance(max_dofs, int) or not 1 <= max_dofs <= 500000:
        raise ValueError('Explicit RF DOF limit must be in 1..500000')
    materials_started = time.perf_counter()
    copper = _evaluated(design, 'Cu', frequency_hz, temperature_K=design['receiver']['coil_temperature_K'])
    water = _evaluated(design, 'water', frequency_hz,
                       required=('conductivity_S_m', 'mu_r_real', 'mu_r_loss', 'epsilon_r')) if include_sample else None
    require_nonmagnetic_volume('Cu',copper)
    if water is not None:
        require_nonmagnetic_volume('water',water)
    if design['coil']['kind']=='pcb':
        require_nonmagnetic_volume('FR4',_evaluated(design,'FR4',frequency_hz,required=('mu_r_real','mu_r_loss')))
    phases['material_properties'] = time.perf_counter()-materials_started
    mesh_started = time.perf_counter()
    if prepared_mesh is None:
        mesh, geometry = build_device_mesh(project, design, maxh_m=maxh_m, conductor_maxh_m=conductor_maxh_m,
                    body_maxh_m=body_maxh_m, domain_padding_m=domain_padding_m, order=order,
                    observation_maxh_m=observation_maxh_m,
                    include_sample=include_sample, check_stop=check_stop, progress=progress)
    else:
        mesh, geometry = prepared_mesh
        if geometry.get('geometry_signature')!=geometry_signature(project,design) or geometry.get('include_sample')!=include_sample:
            raise ValueError('Prepared RF mesh does not match the requested geometry/sample conditions')
        for key,value in [('maxh_m',maxh_m),('conductor_maxh_m',conductor_maxh_m),('body_maxh_m',body_maxh_m),
                          ('domain_padding_m',domain_padding_m),('observation_maxh_m',observation_maxh_m)]:
            if value is not None and not math.isclose(float(value),geometry[key],rel_tol=1e-12,abs_tol=1e-15):
                raise ValueError('Prepared RF mesh does not match numerical mesh control: '+key)
    phases['geometry_mesh'] = time.perf_counter()-mesh_started
    context = None
    if prepared_context is not None:
        if not isinstance(prepared_context, dict):
            raise ValueError('RF prepared context must be a process-local dictionary')
        # Object identity is deliberately included: data from a nominally equal
        # remesh must never be reused as FE coefficients on another mesh.
        key = (id(mesh), geometry['geometry_signature'], order, include_sample)
        if prepared_context.get('mesh_key') != key:
            prepared_context.clear()
            prepared_context['mesh_key'] = key
        context = prepared_context
    bias_started = time.perf_counter()
    bodies = _body_impedances(design, geometry, frequency_hz, bias_reader)
    phases['body_materials_dc_bias'] = time.perf_counter()-bias_started
    config = dict(kind=design['coil']['kind'], order=order, frequency_hz=frequency_hz,
                  voltage_rms_V=float(voltage_rms_V), scale_m=geometry['scale_m'],
                  source_direction=geometry['source_bridge']['source_direction'],
                  source_gap_m=geometry['source_bridge']['source_gap_m'],
                  copper_sigma_S_m=copper['conductivity_S_m'], include_sample=include_sample,
                  water_sigma_S_m=water['conductivity_S_m'] if water else 0.,
                  bodies=bodies, geometry=geometry, design=design,
                  magnetic_boundary='outer', field_normalization='1 A rms terminal current')
    # Check the requested field size before the auxiliary litz template solve.
    spaces_started = time.perf_counter()
    F, ids, volume_pattern = _spaces(mesh, config)
    if F.ndof > max_dofs:
        raise ValueError(f'RF device has {F.ndof} complex DOF; explicit limit is {max_dofs}')
    phases['spaces'] = time.perf_counter()-spaces_started
    template = None
    new_fem_solves = 1
    template_reused = False
    template_started = time.perf_counter()
    if config['kind'] == 'litz':
        from .rf_litz import litz_constitutive
        wire = design['litz']
        constitutive = litz_constitutive(frequency_hz, bare_diameter_m=wire['bare_diameter_m'],
                            strands=wire['strands'], bundle_diameter_m=wire['bundle_diameter_m'],
                            sigma_S_m=copper['conductivity_S_m'], insulated_diameter_m=wire['insulated_diameter_m'],
                            twist_pitch_m=wire['twist_pitch_m'])
        config['litz'] = _json_safe(constitutive)
        config['litz_series_impedance_ohm'] = _pair(constitutive['longitudinal_impedance_ohm_m']*geometry['geometry']['summary']['total_conductor_length_m'])
        if progress:
            progress(dict(stage='template', message='Solving conserved unit-current template in the routed litz bundle'))
        if context is not None and context.get('litz_template') is not None:
            template = context['litz_template']
            config.update(context['litz_template_metrics'])
            template_reused = True
        else:
            template = _template(mesh, config);new_fem_solves += 1
            if context is not None:
                context['litz_template'] = template
                context['litz_template_metrics'] = {name:config[name] for name in
                    ('template_current_A', 'template_residual', 'template_norm2_integral_m_inv')}
    phases['litz_template_constitutive'] = time.perf_counter()-template_started
    if check_stop:
        check_stop()
    if progress:
        progress(dict(stage='assemble', complex_dofs=F.ndof, elements=mesh.ne))
    definition_started = time.perf_counter()
    trial, test = F.TnT()
    a, t = trial[ids['a']], test[ids['a']]
    p, s = trial[ids['gauge']], test[ids['gauge']]
    source, sigma, mu, nu, weight = _coefficients(mesh, config, template)
    omega, scale = 2*math.pi*frequency_hz, config['scale_m']
    dx = ng.dx(bonus_intorder=4)
    form = ng.BilinearForm(F, symmetric=True)
    form += ((nu*ng.curl(a))*ng.curl(t))/(1j*omega)*dx
    form += config['copper_sigma_S_m']*scale*(a*ng.grad(s)+t*ng.grad(p))*dx
    rhs = ng.LinearForm(F)
    if 'v' in ids:
        v, q = trial[ids['v']], test[ids['v']]
        av, tq = a+scale*ng.grad(v), t+scale*ng.grad(q)
        form += sigma*av*tq*ng.dx(volume_pattern, bonus_intorder=4)
        if config['kind'] == 'pcb':
            rhs += sigma*voltage_rms_V*source*tq*ng.dx('sourcefeed', bonus_intorder=4)
    if bodies:
        u, v = trial[ids['surface']], test[ids['surface']]
        surface_a = a.Trace()+scale*ng.grad(u).Trace()
        surface_t = t.Trace()+scale*ng.grad(v).Trace()
        for body in bodies:
            admittance = 1/_c(body['response']['surface_impedance_ohm'])
            form += admittance*surface_a*surface_t*ng.ds(body['boundary'], bonus_intorder=4)
    if config['kind'] == 'litz':
        # There is one series winding mode. Drive it at exactly 1 A and recover
        # its voltage from reaction flux. This is algebraically equivalent to
        # a coupled scalar circuit current, without a dense global LU column.
        rhs += (weight*t)*ng.dx('coil|sourcefeed',bonus_intorder=4)
    phases['mqs_form_definition'] = time.perf_counter()-definition_started
    assembly_started = time.perf_counter()
    form.Assemble();rhs.Assemble()
    phases['mqs_assembly'] = time.perf_counter()-assembly_started
    if not np.isfinite(form.mat.AsVector().FV().NumPy()).all() or not np.isfinite(rhs.vec.FV().NumPy()).all():
        rows,cols,data=form.mat.COO()
        bad=~np.isfinite(data)
        off=np.cumsum([0,*[s.ndof for s in F.components]])
        names={v:k for k,v in ids.items()}
        pairs=sorted(set((names[int(np.searchsorted(off,int(r),side='right')-1)],names[int(np.searchsorted(off,int(c),side='right')-1)]) for r,c in zip(np.asarray(rows)[bad],np.asarray(cols)[bad])))
        bad_rhs=np.flatnonzero(~np.isfinite(rhs.vec.FV().NumPy()))
        raise ValueError('RF assembly nonfinite blocks '+str(pairs)+'; RHS indices '+str(bad_rhs[:30].tolist()))
    pins_started = time.perf_counter()
    free = ng.BitArray(F.FreeDofs())
    offsets = np.cumsum([0, *[part.ndof for part in F.components]])
    for name, vb in (('v', ng.VOL), ('surface', ng.BND)):
        if name in ids:
            for d in _pin_components(F.components[ids[name]], mesh, vb, volume_pattern if name == 'v' else 'metal_.*'):
                free[int(offsets[ids[name]])+d] = False
    if progress:
        progress(dict(stage='linear_system', component_dofs={k:F.components[v].ndof for k,v in ids.items()},
                      free_dofs=int(sum(free)), boundaries=list(mesh.GetBoundaries()),
                      scalar_pins={name:_pin_components(F.components[ids[name]],mesh,vb,volume_pattern if name == 'v' else 'metal_.*') for name,vb in [('v',ng.VOL),('surface',ng.BND)] if name in ids}))
    phases['mqs_pins'] = time.perf_counter()-pins_started
    solution = ng.GridFunction(F)
    if progress:
        progress(dict(stage='solve', complex_dofs=F.ndof, elements=mesh.ne))
    solving = time.perf_counter()
    inverse = factorize_matrix(form.mat, free, stage='mqs')
    solution.vec.data = inverse.solve(rhs.vec)
    solve_seconds = time.perf_counter()-solving
    phases['mqs_factorization'] = inverse.metadata['factorization_seconds']
    phases['mqs_rhs'] = inverse.metadata['rhs_solve_seconds']
    inverse.close()
    if check_stop:
        check_stop()
    validation_started = time.perf_counter()
    residual = rhs.vec.CreateVector();residual.data = form.mat*solution.vec-rhs.vec
    mask = np.asarray(list(free), dtype=bool)
    true_relative = float(np.linalg.norm(residual.FV().NumPy()[mask])/max(np.linalg.norm(rhs.vec.FV().NumPy()[mask]), 1e-300))
    if not np.isfinite(solution.vec.FV().NumPy()).all():
        rows, cols, data = form.mat.COO()
        active_rows = np.bincount(np.asarray(rows)[np.asarray(data) != 0], minlength=F.ndof)
        raise ValueError('Nonfinite RF factorization: structural zero free rows='+str(np.flatnonzero((active_rows == 0) & mask)[:30].tolist()))
    integration_order = 2*order+8
    integ = lambda cf, region: ng.Integrate(cf, mesh, definedon=mesh.Materials(region), order=integration_order)
    norm2 = lambda cf: ng.InnerProduct(cf, cf).real
    a_gf = solution.components[ids['a']]
    E = voltage_rms_V*source-a_gf
    if 'v' in ids:
        E -= scale*ng.grad(solution.components[ids['v']])
    B = ng.curl(a_gf)/(1j*omega)
    H = nu*B
    losses = []
    def loss(name, material, watts, temperature=None):
        watts = float(watts)
        if not np.isfinite(watts) or watts < -1e-12:
            raise ValueError('RF passive loss is invalid: '+name)
        losses.append(dict(id=name, material_id=material, power_W=max(0., watts),
                           temperature_K=float(temperature or design['materials'][material].get('temperature_K') or design['receiver']['coil_temperature_K'])))
    if config['kind'] == 'pcb':
        terminal_current = complex(integ(sigma*E*source, 'sourcefeed'))
        loss('pcb_copper', 'Cu', integ(sigma*norm2(E), 'coil'), design['receiver']['coil_temperature_K'])
        loss('source_bridge_copper', 'Cu', integ(sigma*norm2(E), 'sourcefeed'), design['receiver']['coil_temperature_K'])
    else:
        terminal_current = 1.+0j
        source_voltage = _c(config['litz_series_impedance_ohm'])+complex(integ(weight*a_gf,'coil|sourcefeed'))
        config['actual_source_voltage_V'] = _pair(source_voltage)
        loss('litz_strand_longitudinal', 'Cu', _c(config['litz_series_impedance_ohm']).real*abs(terminal_current)**2, design['receiver']['coil_temperature_K'])
        # For passive mu=mu'-jmu'', Im(H* dot B) is negative.
        magnetic = -omega*(ng.InnerProduct(B, H)).imag
        loss('litz_transverse_proximity', 'Cu', integ(magnetic, 'coil|sourcefeed'), design['receiver']['coil_temperature_K'])
    if include_sample:
        loss('sample_mqs', 'water', integ(config['water_sigma_S_m']*norm2(E), 'sample'), design['receiver']['temperature_K'])
    for body in bodies:
        sf = solution.components[ids['surface']]
        se = -a_gf.Trace()-scale*ng.grad(sf).Trace()
        zs = _c(body['response']['surface_impedance_ohm'])
        h2_surface = float(ng.Integrate(norm2(se)/abs(zs)**2, mesh,
                             definedon=mesh.Boundaries(body['boundary']), order=integration_order))
        layer_materials = {x['id']:x['material_id'] for x in [*body['layers'],body['substrate']]}
        for layer in body['response']['layers']:
            loss(layer['id'], layer_materials[layer['id']], layer['loss_ohm']*h2_surface)
        body['surface_H2_integral_A2'] = h2_surface
    source_voltage = _voltage(config)
    input_power = source_voltage*terminal_current.conjugate()
    dissipated = sum(x['power_W'] for x in losses)
    balance = abs(input_power.real-dissipated)/max(abs(input_power.real), dissipated, 1e-300)
    impedance = source_voltage/terminal_current
    if not np.isfinite(true_relative) or true_relative > tolerance or balance > power_tolerance or impedance.real <= 0:
        raise ValueError(f'RF device rejected: true residual={true_relative:.4g}, power balance={balance:.4g}, ReZ={impedance.real:.4g}')
    phases['mqs_residual_losses'] = time.perf_counter()-validation_started
    report = dict(model_version=MODEL_VERSION, kind=config['kind'], accepted=True,
                  numerical_verification='true algebraic residual and separate dissipated/source power',
                  mesh_convergence='not established by a single solve', measurement_verification='not_verified',
                  phasor='RMS exp(+j omega t)', field_normalization='1 A rms terminal current',
                  complex_dofs=F.ndof, elements=mesh.ne, order=order, frequency_hz=frequency_hz,
                  true_relative_residual=true_relative, residual_tolerance=tolerance,
                  power_balance_relative=balance, power_tolerance=power_tolerance,
                  impedance_ohm=_pair(impedance), terminal_current_A=_pair(terminal_current),
                  input_complex_power_VA=_pair(input_power), port_voltage_V=_pair(source_voltage),
                  losses_W=losses, losses_per_A2=[dict(id=l['id'], material_id=l['material_id'],
                        resistance_ohm=l['power_W']/abs(terminal_current)**2, temperature_K=l['temperature_K']) for l in losses],
                  resistance_ohm=impedance.real, inductance_H=impedance.imag/omega,
                  q_coil=impedance.imag/impedance.real if impedance.imag > 0 else None,
                  geometry=geometry['geometry'], body_models=bodies,
                  mesh_controls={key:geometry[key] for key in ('maxh_m','conductor_maxh_m','body_maxh_m','observation_maxh_m','domain_padding_m')},
                  limitations=['Locally planar layered IBC; sharp-edge skin structure is unresolved.',
                               'Cu, water and FR4 volume domains require explicit relative permeability 1 and zero magnetic loss.',
                               'RF permeability is an explicit scalar material model, not the saved static differential permeability.',
                               'Finite magnetic domain requires independent padding convergence.',
                               'Perfect conductive body contacts; finite contact resistance and insulating seams are not resolved.'],
                  new_FEM_solves=new_fem_solves, solve_seconds=solve_seconds,
                  total_seconds=time.perf_counter()-started, worker_threads=ng.GetNumThreads(), BLAS_threads=1,
                  prepared_reuse=dict(mesh=prepared_mesh is not None,litz_template=template_reused),
                  phase_seconds=phases)
    if config['kind'] == 'litz':
        report['limitations'].append('Litz uses a conserved bundle template and local strand homogenization; individual global strand trajectories and terminations are not resolved.')
        report['litz'] = config['litz']
    state = DeviceState(mesh, solution, config, report, template)
    if solve_dielectric:
        dielectric_started = time.perf_counter()
        _add_dielectric(state, design, ids, check_stop=check_stop, progress=progress, prepared_context=context)
        phases['dielectric_total'] = time.perf_counter()-dielectric_started
    report['linear_solver'] = execution_report()
    report['total_seconds'] = time.perf_counter()-started
    if output_dir:
        saving_started = time.perf_counter()
        state.save(output_dir)
        phases['native_save'] = time.perf_counter()-saving_started
        report['total_including_requested_native_save_seconds'] = time.perf_counter()-started
    return report, state


def _add_dielectric(state, design, ids, *, check_stop=None, progress=None, prepared_context=None):
    """Sequential EQS, explicitly refused outside weak capacitive loading."""
    import ngsolve as ng
    from .rf_capacitance import solve_electroquasistatic
    mesh,config,report=state.mesh,state.config,state.report
    frequency=config['frequency_hz'];omega=2*math.pi*frequency
    if check_stop:check_stop()
    a=state.solution.components[ids['a']]
    if config['kind']=='pcb':
        winding_potential=config['scale_m']*state.solution.components[ids['v']]
    else:
        source,_,_,_,weight=_coefficients(mesh,config,state.template)
        space=ng.Compress(ng.H1(mesh,order=config['order']+1,complex=True,definedon=mesh.Materials('coil|sourcefeed')))
        u,v=space.TnT()
        form=ng.BilinearForm(space,symmetric=True);form+=ng.grad(u)*ng.grad(v)*ng.dx('coil|sourcefeed',bonus_intorder=4)
        field=_voltage(config)*source-a-_c(report['terminal_current_A'])*weight/_c(config['litz']['sigma_parallel_complex_S_m'])
        load=ng.LinearForm(space);load+=field*ng.grad(v)*ng.dx('coil|sourcefeed',bonus_intorder=4)
        form.Assemble();load.Assemble()
        free=ng.BitArray(space.FreeDofs())
        for d in _pin_components(space,mesh,ng.VOL,'coil|sourcefeed'):free[d]=False
        inverse=factorize_matrix(form.mat,free,stage='litz_potential_recovery')
        potential=ng.GridFunction(space);potential.vec.data=inverse.solve(load.vec)
        inverse.close()
        residual=load.vec.CreateVector();residual.data=form.mat*potential.vec-load.vec
        mask=np.asarray(list(free),bool)
        rel=float(np.linalg.norm(residual.FV().NumPy()[mask])/max(np.linalg.norm(load.vec.FV().NumPy()[mask]),1e-300))
        if not np.isfinite(rel) or rel>1e-8:raise ValueError('Litz scalar-potential recovery did not converge')
        projection_error=float(ng.Integrate(ng.InnerProduct(field-ng.grad(potential),field-ng.grad(potential)).real,mesh,definedon=mesh.Materials('coil|sourcefeed')))
        projection_norm=float(ng.Integrate(ng.InnerProduct(field,field).real,mesh,definedon=mesh.Materials('coil|sourcefeed')))
        report['litz_potential_recovery']=dict(relative_residual=rel,relative_L2_projection_defect=math.sqrt(projection_error/max(projection_norm,1e-300)),
            model='Effective equipotential bundle envelope, not individual insulated-strand potentials')
        report['limitations'].append('Litz capacitance uses the effective bundle surface potential; product twist/insulation capacitance is not identified.')
        report['new_FEM_solves']+=1
        state.recovered_potential=potential;winding_potential=potential
    potentials={'coil_surface':winding_potential,'feed_surface':winding_potential}
    floating=[['coil_surface','feed_surface']]
    if config['bodies']:
        surface_potential=config['scale_m']*state.solution.components[ids['surface']]
        names=[b['boundary'] for b in config['bodies']]
        potentials.update({name:surface_potential for name in names})
        # Connected metal faces share the surface-potential space. Detect groups
        # by common mesh vertices, so a disjoint conductor receives its own
        # floating charge constraint, never a fictitious electrical connection.
        groups=[]
        for name in names:
            vertices={v.nr for e in mesh.Elements(ng.BND) if e.mat==name for v in e.vertices}
            if not vertices:raise ValueError('A magnetic body lost all exterior boundary faces: '+name)
            hit=[g for g in groups if g[1]&vertices]
            group_names=[name]
            for group in hit:
                group_names+=group[0];vertices|=group[1];groups.remove(group)
            groups.append((group_names,vertices))
        floating.extend(g[0] for g in groups)
    materials={};regions=[]
    for name in mesh.GetMaterials():
        if name=='air':
            materials[name]=dict(epsilon_r=1.,loss_tangent=0.,conductivity_S_m=0.)
        elif name.startswith('FR4_'):
            materials[name]=_evaluated(design,'FR4',frequency,required=('conductivity_S_m','epsilon_r','loss_tangent'))
        elif name=='sample':
            materials[name]=_evaluated(design,'water',frequency,required=('conductivity_S_m','epsilon_r','loss_tangent'))
        else:continue
        regions.append(name)
    if progress:progress(dict(stage='dielectric',message='Solving dielectric E with floating conductor charge conservation'))
    eqs=solve_electroquasistatic(mesh,frequency,potentials,materials,
             dielectric_regions='|'.join(regions),scale_m=1.,order=config['order']+1,
             inductive_electric_field=-a,terminal_voltage_rms_V=_voltage(config),
             floating_groups=floating,check_stop=check_stop,progress=progress,
             initial_integration_order=prepared_context.get('accepted_eqs_integration_order') if prepared_context is not None else None)
    if check_stop:check_stop()
    current2=abs(_c(report['terminal_current_A']))**2
    old_sample=sum(row['power_W'] for row in report['losses_W'] if row['id']=='sample_mqs')
    new_power=eqs.report['dielectric_and_conductive_loss_W']
    z=_c(report['impedance_ohm'])
    correction=(new_power-old_sample)/current2
    capacitance=eqs.report['energy_equivalent_capacitance_F']
    electric_loading=omega*capacitance*abs(z)
    dissipative_loading=abs(correction)/z.real
    if electric_loading>.1 or dissipative_loading>.1:
        raise ValueError(f'Sequential RF/EQS approximation outside weak loading: capacitive={electric_loading:.4g}, loss correction={dissipative_loading:.4g}; a fully coupled solve is required')
    if prepared_context is not None:
        prepared_context['accepted_eqs_integration_order']=eqs.report['integration_order']
    rows=[row for row in report['losses_W'] if row['id']!='sample_mqs']
    for item in eqs.report['loss_by_material']:
        if item['material']=='air':continue
        material='water' if item['material']=='sample' else 'FR4'
        temperature=design['receiver']['temperature_K'] if material=='water' else design['materials']['FR4'].get('temperature_K') or design['receiver']['coil_temperature_K']
        rows.append(dict(id='eqs_'+item['material'],material_id=material,power_W=item['dielectric_loss_W']+item['conductivity_loss_W'],temperature_K=temperature))
    z+=correction
    report['magnetic_impedance_ohm']=report['impedance_ohm']
    report['magnetic_input_complex_power_VA']=report.pop('input_complex_power_VA')
    report['magnetic_port_voltage_V']=report.pop('port_voltage_V')
    report['magnetic_power_balance_relative']=report['power_balance_relative']
    report['power_balance_scope']='Magnetic FEM and dielectric EQS have separate power gates. Their first-order impedance correction is not a fully coupled terminal-power verification.'
    report['combined_full_power_balance_relative']=None
    report['terminal_voltage_from_approximate_impedance_V']=_pair(z*_c(report['terminal_current_A']))
    report['impedance_ohm']=_pair(z);report['resistance_ohm']=z.real
    report['q_coil']=z.imag/z.real if z.imag>0 else None
    report['losses_W']=rows
    report['losses_per_A2']=[dict(id=row['id'],material_id=row['material_id'],resistance_ohm=row['power_W']/current2,temperature_K=row['temperature_K']) for row in rows]
    report['parasitic']=dict(capacitance_F=capacitance,loss_tangent=0.,temperature_K=design['receiver']['coil_temperature_K'],
        model='sequential MQS/EQS energy-equivalent capacitance',not_exact_srf=True,loss_in_impedance=True,
        capacitive_loading_ratio=electric_loading,relative_resistance_correction=dissipative_loading)
    report['dielectric']=_json_safe(eqs.report)
    report['new_FEM_solves']+=eqs.report['linear_solve_count']
    report['limitations'].append('EQS loss replaces local sample loss as a bounded first-order correction; dielectric feedback into B is neglected. The energy-equivalent C gives only an approximate self-resonance estimate.')
    config['eqs']=dict(order=config['order']+1,regions='|'.join(regions),boundaries=[*potentials,'outer'],
                       conductivities_S_m={name:item['conductivity_S_m'] for name,item in materials.items()},
                       loss_admittance_S_m={name:item['conductivity_S_m']+omega*EPS0*item['epsilon_r']*item['loss_tangent'] for name,item in materials.items()})
    state.eqs_state=eqs
