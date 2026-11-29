"""CPU magnetoquasistatic complex A-v reference solver.

RMS phasors use exp(+j omega t).  The unknown a=j*omega*A is scaled like E,
and u=v/length_scale. Higher gradient basis functions are removed from HCurl
(a discrete gauge); its remaining P1 gradient kernel is constrained by a
P1 Coulomb multiplier. No artificial conductivity or mass is added to air.
This module validates small reference models, not arbitrary PCB/Litz designs.
"""
from __future__ import annotations

from dataclasses import dataclass
import base64
import hashlib
import json
import math
from pathlib import Path
import time
import numpy as np

MU0 = 4*math.pi*1e-7
MODEL_VERSION = 'rf-complex-av/1.0'


def _save_mesh_archive(mesh, path):
    """Store native binary archives without an executable Python pickle.

    VOL's text curved-element archive rounds coefficients. Fixed, explicitly
    constructed native types preserve those coefficients bit for bit instead.
    These archives are intentionally tied to the installed NGSolve version.
    """
    import ngsolve as ng
    ns=mesh.__getstate__()[0]; ms=mesh.ngmesh.__getstate__()[0]
    gs=mesh.ngmesh.GetGeometry().__getstate__()[0]
    chunks={'occ_geometry':gs,'netgen_mesh':ms[1:],'ngsolve_mesh':ns[1:]}
    for name,values in chunks.items():
        if len(values)!=3 or any(not isinstance(value,bytes) for value in values):
            raise ValueError('Unsupported native RF mesh archive layout: '+name)
    record=dict(format='rf-mesh-binary-chunks/1.0',ngsolve_version=ng.__version__,
                **{name:[base64.b64encode(v).decode('ascii') for v in values] for name,values in chunks.items()})
    path.write_text(json.dumps(record,separators=(',',':')),encoding='ascii')


def _load_mesh_archive(path):
    import ngsolve as ng
    from netgen.meshing import Mesh as NetgenMesh
    from netgen.occ import OCCGeometry
    record=json.loads(path.read_text(encoding='ascii'))
    if set(record)!={'format','ngsolve_version','occ_geometry','netgen_mesh','ngsolve_mesh'} or record['format']!='rf-mesh-binary-chunks/1.0' or record['ngsolve_version']!=ng.__version__:
        raise ValueError('RF mesh archive requires its recorded NGSolve version')
    chunks={}
    for name in ('occ_geometry','netgen_mesh','ngsolve_mesh'):
        values=record[name]
        if not isinstance(values,list) or len(values)!=3 or any(not isinstance(v,str) for v in values):
            raise ValueError('Invalid native RF mesh archive layout')
        chunks[name]=[base64.b64decode(v,validate=True) for v in values]
    geometry=OCCGeometry.__new__(OCCGeometry)
    geometry.__setstate__((chunks['occ_geometry'],))
    native=NetgenMesh.__new__(NetgenMesh)
    native.__setstate__(([geometry,*chunks['netgen_mesh']],))
    mesh=ng.Mesh.__new__(ng.Mesh)
    mesh.__setstate__(([native,*chunks['ngsolve_mesh']],))
    return mesh


def _positive(value, name):
    if isinstance(value, bool) or not isinstance(value, (int,float)) or not math.isfinite(value) or value <= 0:
        raise ValueError(name+' must be a positive finite number')
    return float(value)


def _complex(value):
    return dict(real=float(complex(value).real), imag=float(complex(value).imag))


def _material(config):
    from .rf_material_law import evaluate_material
    material=dict(id='reference_conductor',status='assumed',source='explicit reference-model scalar inputs',
        conductivity_S_m=config['conductivity_S_m'],mu_r_real=config['mu_r_real'],mu_r_loss=config['mu_r_loss'],
        frequency_hz=config['frequency_hz'],bias_A_m=0.,temperature_K=298.15)
    return evaluate_material(material,config['frequency_hz'],magnetic_loss_model=config['magnetic_loss_model'],allow_assumed=True)


def _spaces(mesh, config):
    import ngsolve as ng
    boundary = config['magnetic_boundary']
    h = ng.HCurl(mesh, order=config['order'], complex=True, dirichlet=boundary, nograds=True)
    v = ng.H1(mesh, order=config['order']+1, complex=True,
              definedon=mesh.Materials('conductor'), dirichlet='port_high|port_low')
    gauge = ng.H1(mesh, order=1, complex=True, dirichlet=boundary)
    return h*v*gauge


def _fields(mesh, solution, config):
    import ngsolve as ng
    a, u = solution.components[:2]
    omega = 2*math.pi*config['frequency_hz']
    source = ng.CF((0.,0.,0.))
    if config['kind']=='circular_loop':
        source = config['voltage_rms_V']*ng.CF((-ng.y,ng.x,0))/(2*math.pi*(ng.x**2+ng.y**2))
    E = source-a-config['scale_m']*ng.grad(u)
    B = ng.curl(a)/(1j*omega)
    return B, E, config['conductivity_S_m']*E


@dataclass
class RFState:
    mesh: object
    solution: object
    config: dict
    report: dict

    def sample(self, points_m):
        """B anywhere inside mesh; E/J only in conductor, otherwise complex NaN.

        The MQS conductor-only scalar potential does not define dielectric E.
        No interpolation outside the saved FEM mesh is performed.
        """
        points = np.asarray(points_m,dtype=float)
        if points.ndim!=2 or points.shape[1]!=3 or not np.isfinite(points).all() or len(points)>1000000:
            raise ValueError('points_m must be a finite N x 3 array, N <= 1e6')
        B,E,J = _fields(self.mesh,self.solution,self.config)
        bv=np.empty((len(points),3),dtype=complex)
        ev=np.full_like(bv,complex(float('nan'),float('nan')))
        jv=ev.copy(); valid=np.zeros(len(points),dtype=bool)
        conductor=self.mesh.MaterialCF({'conductor':1},default=0)
        for i,p in enumerate(points):
            mp=self.mesh(*p)
            bv[i]=B(mp)
            if conductor(mp)>.5:
                valid[i]=True;ev[i]=E(mp);jv[i]=J(mp)
        return dict(B_T=bv,E_V_m=ev,J_A_m2=jv,conductor_mask=valid)

    def save(self, directory):
        """Save complex native field, mesh and self-describing checksummed metadata."""
        if not self.report.get('accepted'):
            raise ValueError('An unverified RF solution cannot be saved as accepted')
        directory=Path(directory)
        directory.mkdir(parents=True,exist_ok=False)
        _save_mesh_archive(self.mesh,directory/'mesh.native.json')
        self.solution.Save(str(directory/'solution.sol'))
        record=dict(format='magnet-rf-native/1.1',model_version=MODEL_VERSION,
                    config=self.config,report=self.report,files={})
        for name in ('mesh.native.json','solution.sol'):
            p=directory/name
            record['files'][name]=dict(bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest())
        (directory/'metadata.json').write_text(json.dumps(record,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
        return directory


def load_rf_state(directory):
    import ngsolve as ng
    directory=Path(directory).resolve()
    metadata=directory/'metadata.json'
    if metadata.is_symlink() or metadata.stat().st_size>1024**2:
        raise ValueError('RF metadata exceeds the reference-model read limit')
    record=json.loads(metadata.read_text(encoding='utf-8'),
        parse_constant=lambda x:(_ for _ in ()).throw(ValueError('Nonfinite RF metadata')))
    if record.get('format')!='magnet-rf-native/1.1' or record.get('model_version')!=MODEL_VERSION or not record.get('report',{}).get('accepted'):
        raise ValueError('Unsupported or unverified RF native state')
    if set(record.get('files',{}))!={'mesh.native.json','solution.sol'}:
        raise ValueError('Incomplete RF native file manifest')
    config=record.get('config',{})
    if config.get('kind') not in ('round_wire','circular_loop') or config.get('order') not in (1,2,3):
        raise ValueError('Unsupported RF native model or polynomial order')
    for name in ('scale_m','frequency_hz','conductivity_S_m','voltage_rms_V'):
        _positive(config.get(name),name)
    _material(config)
    ndof=record['report'].get('complex_dofs')
    if isinstance(ndof,bool) or not isinstance(ndof,int) or not 1<=ndof<=250000:
        raise ValueError('RF native DOF count exceeds the reference-model read limit')
    for name,expected in record['files'].items():
        p=directory/name
        if p.is_symlink() or not p.is_file() or p.stat().st_size>64*1024**2 or p.stat().st_size!=expected['bytes'] or hashlib.sha256(p.read_bytes()).hexdigest()!=expected['sha256']:
            raise ValueError('RF native field hash mismatch: '+name)
    mesh=_load_mesh_archive(directory/'mesh.native.json')
    space=_spaces(mesh,record['config']); solution=ng.GridFunction(space)
    if space.ndof!=record['report']['complex_dofs']:
        raise ValueError('RF native field space does not match the recorded DOF count')
    solution.Load(str(directory/'solution.sol'))
    return RFState(mesh,solution,record['config'],record['report'])


def _solve(mesh, config, *, residual_tolerance=1e-8, power_tolerance=1e-4, max_dofs=80000, check_stop=None, progress=None):
    import ngsolve as ng
    ng.SetNumThreads(1)
    started=time.perf_counter()
    _positive(residual_tolerance,'residual_tolerance');_positive(power_tolerance,'power_tolerance')
    if isinstance(max_dofs,bool) or not isinstance(max_dofs,int) or not 1<=max_dofs<=250000:
        raise ValueError('max_dofs must be an integer in 1..250000')
    if check_stop:check_stop()
    F=_spaces(mesh,config)
    if F.ndof>max_dofs:
        raise ValueError(f'RF reference model has {F.ndof} DOF, over the explicit limit {max_dofs}')
    if progress:progress(dict(stage='assemble',complex_dofs=F.ndof,elements=mesh.ne))
    trial,test=F.TnT();a,u,p=trial[:3];t,q,s=test[:3]
    sigma=config['conductivity_S_m'];omega=2*math.pi*config['frequency_hz'];L0=config['scale_m']
    material=_material(config);mur=material['mu_r']
    mu=mesh.MaterialCF({'conductor':MU0*mur,'air':MU0})
    form=ng.BilinearForm(F,symmetric=True)
    dx=ng.dx(bonus_intorder=4)
    dc=ng.dx('conductor',bonus_intorder=4)
    form+=ng.curl(a)*ng.curl(t)/(1j*omega*mu)*dx
    form+=sigma*(a+L0*ng.grad(u))*(t+L0*ng.grad(q))*dc
    form+=sigma*L0*(a*ng.grad(s)+t*ng.grad(p))*dx
    rhsform=ng.LinearForm(F)
    if config['kind']=='circular_loop':
        # The 1/(2*pi*r) field has exactly one volt circulation. It is a
        # distributed electromotive force, not an unmodelled physical feed gap.
        e_unit=ng.CF((-ng.y,ng.x,0))/(2*math.pi*(ng.x**2+ng.y**2))
        rhsform+=sigma*config['voltage_rms_V']*e_unit*(t+L0*ng.grad(q))*dc
    rhsform.Assemble();form.Assemble()
    solution=ng.GridFunction(F)
    if config['kind']=='round_wire':
        solution.components[1].Set(config['voltage_rms_V']/L0,definedon=mesh.Boundaries('port_high'))
    rhs=rhsform.vec.CreateVector();rhs.data=rhsform.vec-form.mat*solution.vec
    if check_stop:check_stop()
    if progress:progress(dict(stage='solve',complex_dofs=F.ndof,elements=mesh.ne))
    solved=time.perf_counter()
    free_dofs=ng.BitArray(F.FreeDofs())
    if config['kind']=='circular_loop':
        # One vertex fixes only the irrelevant constant of the conductor scalar
        # potential. A global NumberSpace mean constraint causes dense LU fill.
        offset=F.components[0].ndof
        anchor=next(i for i,free in enumerate(F.components[1].FreeDofs()) if free)
        free_dofs[offset+anchor]=False
    solution.vec.data+=form.mat.Inverse(free_dofs,inverse='umfpack')*rhs
    solve_seconds=time.perf_counter()-solved
    if check_stop:check_stop()
    residual=rhs.CreateVector();residual.data=form.mat*solution.vec-rhsform.vec
    free=np.array(list(free_dofs),dtype=bool)
    residual_norm=float(np.linalg.norm(residual.FV().NumPy()[free]))
    rhs_norm=float(np.linalg.norm(rhs.FV().NumPy()[free]))
    relative=residual_norm/max(rhs_norm,np.finfo(float).tiny)
    B,E,J=_fields(mesh,solution,config)
    integration_order=2*config['order']+8
    integ=lambda cf,domain:ng.Integrate(cf,mesh,definedon=mesh.Materials(domain),order=integration_order)
    norm2=lambda cf:ng.InnerProduct(cf,cf).real
    p_ohmic=float(integ(sigma*norm2(E),'conductor'))
    p_magnetic=float(integ(omega*MU0*config['mu_r_loss']*norm2(B/(MU0*mur)),'conductor'))
    if config['kind']=='round_wire':
        lift=ng.GridFunction(F);lift.components[1].Set(1/L0,definedon=mesh.Boundaries('port_high'))
        current=complex(np.dot(lift.vec.FV().NumPy(),residual.FV().NumPy()))
        lift.vec[:]=0
        lift.components[1].Set(1/L0,definedon=mesh.Boundaries('port_low'))
        low_current=complex(np.dot(lift.vec.FV().NumPy(),residual.FV().NumPy()))
        continuity=abs(current+low_current)/max(abs(current),np.finfo(float).tiny)
    else:
        current=complex(integ(J*e_unit,'conductor'));low_current=-current;continuity=None
    source_voltage=config['voltage_rms_V']
    input_power=source_voltage*current.conjugate()
    Z=source_voltage/current
    dissipated=p_ohmic+p_magnetic
    balance=abs(input_power.real-dissipated)/max(abs(input_power.real),abs(dissipated),np.finfo(float).tiny)
    accepted=bool(math.isfinite(relative) and relative<=residual_tolerance and balance<=power_tolerance
                  and Z.real>0 and dissipated>=0 and (continuity is None or continuity<=residual_tolerance))
    report=dict(model_version=MODEL_VERSION,kind=config['kind'],accepted=accepted,
        phasor='RMS exp(+j omega t)',formulation='HCurl(a=jwA) x H1(v/L) x P1-gauge',
        gauge='removed high-order gradients plus weak P1 Coulomb constraint',
        solver='CPU complex UMFPACK',worker_threads=1,BLAS_threads=1,
        complex_dofs=F.ndof,elements=mesh.ne,order=config['order'],frequency_hz=config['frequency_hz'],
        true_relative_residual=relative,residual_absolute=residual_norm,residual_tolerance=residual_tolerance,
        power_balance_relative=balance,power_tolerance=power_tolerance,terminal_current_balance_relative=continuity,
        impedance_ohm=_complex(Z),resistance_ohm=Z.real,inductance_H=Z.imag/omega,
        q_coil=Z.imag/Z.real if Z.imag>0 else None,
        port_voltage_V=_complex(source_voltage),port_current_A=_complex(current),return_current_A=_complex(low_current),
        input_complex_power_VA=_complex(input_power),losses_W=dict(conductor=p_ohmic,magnetic=p_magnetic,total=dissipated),
        dielectric_loss_model='not solved (magnetoquasistatic conductor model)',
        excitation='boundary voltage terminals' if config['kind']=='round_wire' else 'distributed 1-V azimuthal electromotive force',
        field_scope='B over full mesh; E/J in conductor only',
        material_assumption='explicit scalar reference-model coefficients, not measured device properties',
        magnetic_loss_model=config['magnetic_loss_model'],material_warnings=material['warnings'],
        solve_seconds=solve_seconds,total_seconds=time.perf_counter()-started,
        numerical_verification='algebraic_residual_and_power' if accepted else 'failed',measurement_verification='not_verified')
    if not accepted:
        raise ValueError(f'RF solution rejected: residual={relative:g}, power balance={balance:g}, continuity={continuity}')
    return RFState(mesh,solution,config,report)


def solve_round_wire(*, radius_m=.0001,length_m=.0004,outer_radius_m=.0004,
                     frequency_hz=2e6,sigma_S_m=5.8e7,maxh_m=.00012,order=2,
                     voltage_rms_V=1.,mu_r_real=1.,mu_r_loss=0.,magnetic_loss_model='unspecified',output_dir=None,**solver_options):
    """3D uniform round wire with cylindrical magnetic return boundary.

    The straight conductor crosses both external end faces. These end boundary
    conditions deliberately reproduce translation invariance. Its impedance is
    wire internal impedance plus j*w*mu0*length/(2*pi)*log(outer_radius/radius).
    It is not a finite isolated wire with unspecified current return geometry.
    """
    import ngsolve as ng
    from netgen.occ import Cylinder,Pnt,Vec,Glue,OCCGeometry,Z
    values=locals()
    for name in ('radius_m','length_m','outer_radius_m','frequency_hz','sigma_S_m','maxh_m','voltage_rms_V','mu_r_real'):
        _positive(values[name],name)
    if outer_radius_m<=radius_m or order not in (1,2,3) or isinstance(order,bool) or isinstance(mu_r_loss,bool) or not math.isfinite(mu_r_loss) or mu_r_loss<0:
        raise ValueError('Invalid round-wire extent, order, or passive permeability')
    if magnetic_loss_model not in ('unspecified','intrinsic','effective') or (mu_r_loss>0 and magnetic_loss_model!='intrinsic'):
        raise ValueError('Conductive magnetic loss requires an explicitly intrinsic loss model, excluding resolved eddy currents')
    ng.SetNumThreads(1)
    wire=Cylinder(Pnt(0,0,0),Vec(0,0,1),radius_m,length_m).mat('conductor')
    wire.faces.name='interface';wire.faces.Min(Z).name='port_high';wire.faces.Max(Z).name='port_low'
    outer=Cylinder(Pnt(0,0,0),Vec(0,0,1),outer_radius_m,length_m);outer.faces.name='outer'
    air=(outer-wire).mat('air');wire.maxh=min(maxh_m/2,radius_m)
    mesh=ng.Mesh(OCCGeometry(Glue([wire,air])).GenerateMesh(maxh=maxh_m));mesh.Curve(max(3,order+1))
    config=dict(kind='round_wire',radius_m=radius_m,length_m=length_m,outer_radius_m=outer_radius_m,
        frequency_hz=frequency_hz,conductivity_S_m=sigma_S_m,maxh_m=maxh_m,order=order,
        voltage_rms_V=voltage_rms_V,scale_m=radius_m,mu_r_real=mu_r_real,mu_r_loss=mu_r_loss,
        magnetic_loss_model=magnetic_loss_model,
        magnetic_boundary='outer|port_high|port_low')
    state=_solve(mesh,config,**solver_options)
    if output_dir:state.save(output_dir)
    return state


def solve_circular_loop(*, radius_m=.001,radial_width_m=.0002,thickness_m=.0002,
                        outer_radius_m=.004,frequency_hz=1e4,sigma_S_m=5.8e7,
                        maxh_m=.0007,order=1,voltage_rms_V=1.,observation_maxh_m=None,
                        conductor_maxh_m=None,output_dir=None,**solver_options):
    """Closed finite-section ring driven by a distributed azimuthal EMF.

    A reference of inductance/field and skin-current loss, not a model of the
    eventual PCB connection leads, dielectric stack, tuning circuit or Litz.
    """
    import ngsolve as ng
    from netgen.occ import Cylinder,Sphere,Pnt,Vec,Glue,OCCGeometry
    from netgen.meshing import MeshingParameters
    values=locals()
    for name in ('radius_m','radial_width_m','thickness_m','outer_radius_m','frequency_hz','sigma_S_m','maxh_m','voltage_rms_V'):
        _positive(values[name],name)
    if radial_width_m>=2*radius_m or outer_radius_m<=radius_m+radial_width_m or order not in (1,2,3) or isinstance(order,bool):
        raise ValueError('Invalid circular-loop extent or order')
    if observation_maxh_m is not None:_positive(observation_maxh_m,'observation_maxh_m')
    if conductor_maxh_m is not None:_positive(conductor_maxh_m,'conductor_maxh_m')
    ng.SetNumThreads(1)
    center=Pnt(0,0,-thickness_m/2);axis=Vec(0,0,1)
    ring=(Cylinder(center,axis,radius_m+radial_width_m/2,thickness_m)-
          Cylinder(center,axis,radius_m-radial_width_m/2,thickness_m)).mat('conductor')
    ring.faces.name='interface';ring.maxh=conductor_maxh_m or min(radial_width_m,thickness_m,maxh_m)/2
    outer=Sphere(Pnt(0,0,0),outer_radius_m);outer.faces.name='outer'
    air=(outer-ring).mat('air')
    parameters=MeshingParameters(maxh=maxh_m)
    if observation_maxh_m is not None:parameters.RestrictH(0,0,0,observation_maxh_m)
    mesh=ng.Mesh(OCCGeometry(Glue([ring,air])).GenerateMesh(parameters));mesh.Curve(max(3,order+1))
    config=dict(kind='circular_loop',radius_m=radius_m,radial_width_m=radial_width_m,thickness_m=thickness_m,
        outer_radius_m=outer_radius_m,frequency_hz=frequency_hz,conductivity_S_m=sigma_S_m,maxh_m=maxh_m,
        order=order,voltage_rms_V=voltage_rms_V,scale_m=radius_m,mu_r_real=1.,mu_r_loss=0.,magnetic_boundary='outer')
    config.update(observation_maxh_m=observation_maxh_m,conductor_maxh_m=conductor_maxh_m)
    config['magnetic_loss_model']='unspecified'
    state=_solve(mesh,config,**solver_options)
    if output_dir:state.save(output_dir)
    return state
