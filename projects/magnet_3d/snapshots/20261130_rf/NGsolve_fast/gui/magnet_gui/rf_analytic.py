"""Independent closed-form/reference quadratures for RF verification.

All phasors use exp(+j omega t); terminal amplitudes are RMS. These helpers
are reference models, not predictions for a PCB or a litz bundle near steel.
"""
from __future__ import annotations
import math
import numpy as np
from scipy.special import ive, j1, ellipk, ellipe
from scipy.integrate import quad

MU0 = 4e-7*math.pi
SOURCES = {
    'diffusion': 'https://web.mit.edu/6.013_book/www/chapter10/10.7.html',
    'round_wire': 'https://arxiv.org/abs/1303.5452',
    'plate': 'https://doi.org/10.1063/1.1656680',
    'getdp': 'https://getdp.info/doc/texinfo/getdp.html',
    'gmsh': 'https://gmsh.info/doc/texinfo/gmsh.html',
    'coil_mutual': 'https://dlmf.nist.gov/19.34',
}


def rectangular_coil_inductance(r_inner_m, r_outer_m, thickness_m, quadrature_order=80, radial_current='uniform'):
    """Uniform-current rectangular annulus self-L via Maxwell mutual integral.

    Integrate mutual inductance of coaxial filament pairs over both cross
    sections. Translation in z reduces the double z integral to a triangular
    weight. Gauss points avoid the integrable logarithmic self singularity;
    callers must compare orders to quantify this reference's quadrature error.
    """
    ri=_positive(r_inner_m,'inner radius'); ro=_positive(r_outer_m,'outer radius')
    t=_positive(thickness_m,'thickness')
    if ro<=ri: raise ValueError('outer radius must exceed inner radius')
    x,w=np.polynomial.legendre.leggauss(int(quadrature_order))
    rr=(ri+ro)/2+(ro-ri)/2*x
    dz=t*(x+1)/2
    r1=rr[:,None,None]; r2=rr[None,:,None]; d=dz[None,None,:]
    k2=4*r1*r2/((r1+r2)**2+d*d); k=np.sqrt(k2)
    mutual=MU0*np.sqrt(r1*r2)*((2/k-k)*ellipk(k2)-2/k*ellipe(k2))
    radial_weights=w/2
    if radial_current == 'inverse_radius': radial_weights=(w/rr)/np.sum(w/rr)
    elif radial_current != 'uniform': raise ValueError('Unknown radial current law')
    weights=radial_weights[:,None,None]*radial_weights[None,:,None]*w[None,None,:]*(1-d/t)
    return float(np.sum(mutual*weights))

def _positive(value, name, zero=False):
    if isinstance(value, bool) or not np.isfinite(value) or value < 0 or (value == 0 and not zero):
        raise ValueError(name+' must be finite and '+('nonnegative' if zero else 'positive'))
    return float(value)

def skin_depth(frequency_hz, sigma_S_m, mu_r=1.):
    f = _positive(frequency_hz, 'frequency')
    return math.sqrt(1/(math.pi*f*_positive(sigma_S_m,'conductivity')*MU0*_positive(mu_r,'mu_r')))

def round_wire_impedance(radius_m, frequency_hz, sigma_S_m=58e6, mu_r=1., length_m=1., outer_radius_m=None):
    """Exact internal impedance; optional ideal coax return external flux.

    q=sqrt(j omega mu sigma), E_z(r)=C I0(qr). Integrating sigma E over
    the circle gives Zint/l=q I0(qa)/(2 pi a sigma I1(qa)). The optional
    outer boundary is a lossless, perfectly conducting coax return at b;
    it adds j omega mu0/(2 pi) log(b/a), not its own conductor loss.
    """
    a=_positive(radius_m,'radius'); f=_positive(frequency_hz,'frequency',True)
    sigma=_positive(sigma_S_m,'conductivity'); mu=MU0*_positive(mu_r,'mu_r')
    length=_positive(length_m,'length'); w=2*math.pi*f
    if f == 0:
        z=complex(1/(math.pi*a*a*sigma))
    else:
        qa=np.sqrt(1j*w*mu*sigma)*a
        # The same exponential scaling cancels between I0 and I1.
        z=qa*ive(0,qa)/ive(1,qa)/(2*math.pi*a*a*sigma)
    if outer_radius_m is not None:
        b=_positive(outer_radius_m,'outer radius')
        if b <= a: raise ValueError('outer radius must exceed conductor radius')
        z += 1j*w*MU0/(2*math.pi)*math.log(b/a)
    return complex(z*length)

def loop_axis_field(radius_m, z_m, current_rms_A=1.):
    """Vacuum filament loop, exact on-axis Biot-Savart field [T]."""
    a=_positive(radius_m,'radius'); z=np.asarray(z_m,dtype=float)
    if not np.isfinite(z).all(): raise ValueError('Nonfinite axis coordinate')
    return MU0*current_rms_A*a*a/(2*(a*a+z*z)**1.5)

def rectangular_coil_axis_field(r_inner_m, r_outer_m, z_bottom_m, z_top_m, z_m=0., current_rms_A=1., radial_current='uniform'):
    """Uniform azimuthal current over a rectangular toroidal cross section."""
    ri=_positive(r_inner_m,'inner radius'); ro=_positive(r_outer_m,'outer radius')
    if ro<=ri or z_top_m<=z_bottom_m: raise ValueError('Invalid coil cross section')
    gauss,weights=np.polynomial.legendre.leggauss(64)
    r=ri+(gauss+1)*(ro-ri)/2; z=z_bottom_m+(gauss+1)*(z_top_m-z_bottom_m)/2
    field=MU0*current_rms_A*r[:,None]**2/(2*(r[:,None]**2+(float(z_m)-z[None,:])**2)**1.5)
    radial_weights=weights/2
    if radial_current == 'inverse_radius': radial_weights=(weights/r)/np.sum(weights/r)
    elif radial_current != 'uniform': raise ValueError('Unknown radial current law')
    return float(np.einsum('i,ij,j',radial_weights,field,weights)/2)

def slab_surface_impedance(thickness_m, frequency_hz, sigma_S_m=58e6, mu_r=1.):
    """H(0)=1, H(t)=0 finite slab, E_y(0)/H_z(0) [ohm]."""
    t=_positive(thickness_m,'thickness'); f=_positive(frequency_hz,'frequency',True)
    sigma=_positive(sigma_S_m,'conductivity'); mu=MU0*_positive(mu_r,'mu_r')
    if f == 0: return complex(1/(sigma*t))
    q=np.sqrt(1j*2*math.pi*f*mu*sigma)
    return complex(q/(sigma*np.tanh(q*t)))

def multilayer_slab_reference(layers, frequency_hz, positions_m=None):
    """Exact layer transfer, continuity of tangential H and E, H(t)=0.

    Layers are (thickness_m, sigma_S_m, mu_r). This is a finite slab
    diffusion benchmark, not a replacement for a coil above a finite plate.
    """
    f=_positive(frequency_hz,'frequency'); w=2*math.pi*f
    matrices=[]; total=np.eye(2,dtype=complex); offsets=[0.]
    for t,sigma,mur in layers:
        t=_positive(t,'thickness'); sigma=_positive(sigma,'sigma'); mu=MU0*_positive(mur,'mur')
        q=np.sqrt(1j*w*mu*sigma); c=np.cosh(q*t); s=np.sinh(q*t)
        matrix=np.array([[c,-sigma*s/q],[-q*s/sigma,c]])
        matrices.append((t,sigma,q,matrix)); total=matrix@total; offsets.append(offsets[-1]+t)
    if not matrices: raise ValueError('At least one layer is required')
    z=-total[0,0]/total[0,1]; state=np.array([1,z]); states=[]
    for t,sigma,q,matrix in matrices:
        states.append(state.copy()); state=matrix@state
    result={'surface_impedance_ohm':complex(z),'back_H_A_m':complex(state[0]),'thickness_m':offsets[-1]}
    if positions_m is not None:
        values=[]
        for x in positions_m:
            if x < 0 or x > offsets[-1]: raise ValueError('Position outside slab')
            i=min(np.searchsorted(offsets,x,side='right')-1,len(matrices)-1)
            t,sigma,q,_=matrices[i]; dx=x-offsets[i]; c=np.cosh(q*dx); s=np.sinh(q*dx)
            values.append(np.array([[c,-sigma*s/q],[-q*s/sigma,c]])@states[i])
        result['H_E']=np.asarray(values)
    return result

def coil_halfspace_delta_impedance(r_inner_m, r_outer_m, z_bottom_m, z_top_m, frequency_hz,
                                  sigma_S_m=58e6, mu_r=1., epsrel=2e-6, top_layer=None):
    """Dodd-Deeds reflected impedance of a uniform-current annular coil.

    Infinite, homogeneous halfspace occupies z<0; coil is in z>0. Finite
    radial/axial cross section, one turn, vacuum above. The Hankel reflection
    is (mu_r*k - sqrt(k²+jωmuσ))/(mu_r*k + sqrt(...)). This computes the
    change from the same coil in vacuum, removing its self-flux singularity.
    """
    ri=_positive(r_inner_m,'inner radius'); ro=_positive(r_outer_m,'outer radius')
    zb=_positive(z_bottom_m,'coil height'); zt=float(z_top_m)
    if ro<=ri or zt<=zb: raise ValueError('Invalid coil cross section')
    f=_positive(frequency_hz,'frequency'); sigma=_positive(sigma_S_m,'sigma'); mur=_positive(mu_r,'mu_r')
    w=2*math.pi*f; gr,gw=np.polynomial.legendre.leggauss(32)
    radii=ri+(gr+1)*(ro-ri)/2; rw=gw*(ro-ri)/2
    # Dimensionless integration variable u=k*ro improves numerical tolerances.
    def integrand(u):
        if u==0: return 0j
        k=u/ro; q=np.sqrt(k*k+1j*w*MU0*mur*sigma)
        admittance=q/mur
        if top_layer is not None:
            thickness,layer_sigma,layer_mur=top_layer
            q1=np.sqrt(k*k+1j*w*MU0*layer_mur*layer_sigma)
            y1=q1/layer_mur; th=np.tanh(q1*thickness)
            admittance=y1*(admittance+y1*th)/(y1+admittance*th)
        refl=(k-admittance)/(k+admittance)
        radial=np.sum(rw*radii*j1(k*radii))
        axial=np.exp(-k*zb)*(-np.expm1(-k*(zt-zb)))/k
        return refl*radial**2*axial**2/ro
    cutoff=max(40.,20*ro/zb)
    real,er=quad(lambda x:integrand(x).real,0,cutoff,epsabs=1e-22,epsrel=epsrel,limit=600)
    imag,ei=quad(lambda x:integrand(x).imag,0,cutoff,epsabs=1e-22,epsrel=epsrel,limit=600)
    factor=1j*w*MU0*math.pi/((ro-ri)*(zt-zb))**2
    return {'delta_Z_ohm':complex(factor*(real+1j*imag)),
            'quadrature_error_ohm':float(abs(factor)*math.hypot(er,ei)),
            'cutoff_dimensionless':cutoff,'reference':'infinite_halfspace_uniform_current_coil'}
