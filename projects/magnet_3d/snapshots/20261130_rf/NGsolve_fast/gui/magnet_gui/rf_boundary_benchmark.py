"""Independent axisymmetric coil / finite sphere volume-versus-IBC benchmark.

The azimuthal scalar a=j*omega*A_phi has curl components
(-d_z a, d_r a+a/r). Integration uses the cylindrical Jacobian 2*pi*r.
No scalar electric potential is needed for this divergence-free azimuthal
problem. The finite conducting sphere is resolved in volume in one model and
removed behind a one-sided surface impedance in the other. Thus comparison
tests global field reaction, not just the common discrete power identity.

This is a benchmark, not a replacement for requested practical coil routing.
It does not validate non-axisymmetric surface charge, contacts or sharp edges.
"""
from __future__ import annotations

import math
import time
import numpy as np

MU0 = 4e-7*math.pi
SOURCES = [
    'https://docs.software.vt.edu/abaqusv2026/English/SIMACAEANLRefMap/simaanl-c-eddycurrent.htm',
    'https://ousar.lib.okayama-u.ac.jp/files/public/3/30283/20160528022218498161/fulltext.pdf',
    'https://ansyshelp.ansys.com/public/Views/Secured/Electronics/v251/en/Subsystems/Maxwell/2DImpedanceBoundary.htm',
    'https://re.public.polimi.it/handle/11311/1151353',
]


def _positive(value,name,zero=False):
    if isinstance(value,bool):
        raise ValueError(name+' must be a finite number')
    value=float(value)
    if not np.isfinite(value) or value<0 or (not zero and value==0):
        raise ValueError(name+' must be positive')
    return value


def solve_coil_sphere(*, mode='volume', frequency_hz=1e6, sphere_radius_m=.002,
                       conductivity_S_m=58e6, mu_r_real=1., mu_r_loss=0.,
                       coil_radius_m=.003, coil_z_m=.003, coil_width_m=.0004,
                       coil_height_m=.0004, domain_extent_m=.015,
                       mesh_skin_fraction=.6, exterior_maxh_m=.0007,
                       order=2, max_dofs=200000, observation_points_m=None):
    """Solve one RMS 1-A annular impressed-current coil above a finite sphere.

    mode is volume, ibc, or vacuum. Sphere dimensions and coil source are
    identical across modes. Mesh skin fraction controls the explicit curved
    conductor surface; the volume has graded elements into the bulk.
    """
    started=time.perf_counter()
    if mode not in ('volume','ibc','vacuum'):
        raise ValueError('Unknown benchmark mode')
    f=_positive(frequency_hz,'frequency');radius=_positive(sphere_radius_m,'sphere radius')
    sigma=_positive(conductivity_S_m,'conductivity')
    mur=_positive(mu_r_real,'mu real');muloss=_positive(mu_r_loss,'mu loss',True)
    rc=_positive(coil_radius_m,'coil radius');zc=float(coil_z_m)
    width=_positive(coil_width_m,'coil width');height=_positive(coil_height_m,'coil height')
    extent=_positive(domain_extent_m,'domain extent')
    fraction=_positive(mesh_skin_fraction,'mesh skin fraction')
    maxh=_positive(exterior_maxh_m,'exterior maxh')
    if int(order)!=order or isinstance(order,bool) or not 1<=order<=5:
        raise ValueError('Invalid element order')
    if rc-width/2<=0 or math.hypot(max(rc-width/2,0),max(abs(zc)-height/2,0))<=radius:
        raise ValueError('Source coil must remain outside the sphere')
    if max(rc+width/2,abs(zc)+height/2,radius)>=extent:
        raise ValueError('Exterior boundary intersects geometry')
    omega=2*math.pi*f;mu=MU0*complex(mur,-muloss)
    decay=np.sqrt(1j*omega*mu*sigma);delta=1/decay.real
    surface_impedance=complex(decay/sigma)
    import ngsolve as ng
    from netgen.geom2d import SplineGeometry
    ng.SetNumThreads(1)
    scale=radius;R=1.;D=extent/scale
    geometry=SplineGeometry()
    point=lambda r,z:geometry.AppendPoint(r,z)
    a=point(0,-D);b=point(D,-D);c=point(D,D);d=point(0,D)
    bottom=point(0,-R);upper=point(0,R)
    for start,end in ((a,b),(b,c),(c,d)):
        geometry.Append(['line',start,end],leftdomain=1,rightdomain=0,bc='outer')
    geometry.Append(['line',d,upper],leftdomain=1,rightdomain=0,bc='axis')
    geometry.Append(['line',bottom,a],leftdomain=1,rightdomain=0,bc='axis')
    surface_h=min(radius/10,delta*fraction)/scale
    if mode=='vacuum':
        geometry.Append(['line',upper,bottom],leftdomain=1,rightdomain=0,bc='axis')
    else:
        p1=point(R,-R);p2=point(R,0);p3=point(R,R)
        inside=2 if mode=='volume' else 0
        for triple in ((bottom,p1,p2),(p2,p3,upper)):
            geometry.Append(['spline3',*triple],leftdomain=inside,rightdomain=1,
                            bc='sphere',maxh=surface_h)
        if mode=='volume':
            geometry.Append(['line',upper,bottom],leftdomain=2,rightdomain=0,bc='axis')
            geometry.SetMaterial(2,'metal');geometry.SetDomainMaxH(2,min(.2,maxh/scale))
    geometry.AddRectangle(((rc-width/2)/scale,(zc-height/2)/scale),
                          ((rc+width/2)/scale,(zc+height/2)/scale),
                          leftdomain=3,rightdomain=1,bc='source')
    geometry.SetMaterial(1,'air');geometry.SetMaterial(3,'source')
    geometry.SetDomainMaxH(3,min(width,height)/(scale*2))
    mesh=ng.Mesh(geometry.GenerateMesh(maxh=maxh/scale,grading=.18))
    mesh.Curve(max(3,int(order)+1))
    space=ng.H1(mesh,order=int(order),complex=True,dirichlet='outer|axis')
    if space.ndof>max_dofs:
        raise ValueError(f'Axisymmetric reference exceeds {max_dofs} DOF: {space.ndof}')
    a_trial,test=space.TnT()
    def curl_phi(value):
        return ng.CF((-ng.grad(value)[1],ng.grad(value)[0]+value/ng.x))
    nu=mesh.MaterialCF({'metal':1/mu},default=1/MU0)
    material_sigma=mesh.MaterialCF({'metal':sigma},default=0.)
    source_j=mesh.MaterialCF({'source':1/(width*height)},default=0.)
    form=ng.BilinearForm(space,symmetric=True)
    measure=ng.dx(bonus_intorder=8)
    form += scale/(1j*omega)*nu*(curl_phi(a_trial)*curl_phi(test))*ng.x*measure
    form += material_sigma*scale**3*a_trial*test*ng.x*measure
    if mode=='ibc':
        form += scale**2/surface_impedance*a_trial*test*ng.x*ng.ds('sphere',bonus_intorder=8)
    rhs=ng.LinearForm(space);rhs += source_j*scale**3*test*ng.x*measure
    form.Assemble();rhs.Assemble()
    field=ng.GridFunction(space)
    field.vec.data=form.mat.Inverse(space.FreeDofs(),inverse='umfpack')*rhs.vec
    residual=rhs.vec.CreateVector();residual.data=form.mat*field.vec-rhs.vec
    free=np.asarray(list(space.FreeDofs()),dtype=bool)
    relative=float(np.linalg.norm(residual.FV().NumPy()[free])/max(np.linalg.norm(rhs.vec.FV().NumPy()[free]),1e-300))
    quadrature_order=2*int(order)+10
    integrate=lambda value,region=None:ng.Integrate(value,mesh,definedon=mesh.Materials(region) if region else None,order=quadrature_order)
    impedance=complex(2*math.pi*scale**3*integrate(source_j*field*ng.x,'source'))
    magnetic=curl_phi(field)/(1j*omega*scale)
    loss_ohmic=loss_magnetic=0.
    if mode=='volume':
        loss_ohmic=float(2*math.pi*scale**3*integrate(sigma*(field*ng.Conj(field)).real*ng.x,'metal'))
        hfield=magnetic/mu
        loss_magnetic=float(2*math.pi*scale**3*integrate(omega*MU0*muloss*(hfield*ng.Conj(hfield)).real*ng.x,'metal'))
        power=loss_ohmic+loss_magnetic
    elif mode=='ibc':
        power=float(2*math.pi*scale**2*ng.Integrate((1/surface_impedance).real*(field*ng.Conj(field)).real*ng.x,
                      mesh,definedon=mesh.Boundaries('sphere'),order=quadrature_order))
    else:
        power=0.
    balance=abs(power-impedance.real)/max(abs(impedance),abs(power),1e-300)
    real_balance=abs(power-impedance.real)/max(abs(impedance.real),abs(power),1e-300) if mode!='vacuum' else balance
    if not np.isfinite(relative) or relative>1e-8 or real_balance>2e-5:
        raise ArithmeticError(f'Coil/sphere reference failed: residual={relative:g}, power={real_balance:g}')
    if observation_points_m is None:
        observation_points_m=[[1e-6,.004],[.001,.004],[.002,.004]]
    positions=np.asarray(observation_points_m,dtype=float)
    if positions.ndim!=2 or positions.shape[1]!=2 or not np.isfinite(positions).all():
        raise ValueError('Observations must be finite [r,z] positions')
    values=[]
    for pos in positions:
        if pos[0]<=0 or (mode=='ibc' and np.linalg.norm(pos)<=radius):
            raise ValueError('Observation inside excluded metal or on singular axis')
        values.append([complex(v) for v in magnetic(mesh(*(pos/scale)))])
    return dict(model='axisymmetric_coil_finite_sphere/1.0',mode=mode,accepted=True,
                phasor='RMS_exp(+j*omega*t)',frequency_hz=f,impedance_ohm=impedance,
                body_loss_W=power,volume_ohmic_loss_W=loss_ohmic,volume_magnetic_loss_W=loss_magnetic,
                power_balance_relative=real_balance,relative_residual=relative,
                surface_impedance_ohm=surface_impedance,penetration_m=delta,penetration_to_radius=delta/radius,
                sphere_radius_m=radius,coil_radius_m=rc,coil_z_m=zc,coil_width_m=width,coil_height_m=height,
                domain_extent_m=extent,mesh_skin_fraction=fraction,exterior_maxh_m=maxh,
                order=int(order),ndof=space.ndof,elements=mesh.ne,
                observation_points_m=positions.tolist(),B_rz_T=values,
                elapsed_seconds=time.perf_counter()-started,
                limitations=['Axisymmetric smooth sphere; no sharp-edge or contacting-body validation.',
                             'Impressed current coil has no conductor skin/proximity resistance.',
                             'Locally planar IBC omits curvature corrections of order penetration/radius.'])
