"""Smooth, conservative clearance parameterization. No physical field clipping."""
import numpy as np
from case_spec import read_case

def lower_height(theta):
    c=read_case();s=np.asarray(c['geometry_mm']['inner_sizes_mm']);d=c['design'];delta=d['smooth_abs_delta'];eta=d['smooth_max_eta_mm']
    t=np.asarray(theta);co=np.cos(t);si=np.sin(t);ac=np.sqrt(co*co+delta*delta);asi=np.sqrt(si*si+delta*delta)
    h=.5*s*(ac+asi);dh=.5*s*(-co*si/ac+si*co/asi)
    b=h+d['yoke_clearance_mm'];gap=b-3.;root=np.sqrt(gap*gap+eta*eta)
    ell=.5*(3.+b+root);derivative=.5*(1+gap/root)*dh
    return ell,derivative

def to_physical(y):
    c=read_case();scale=c['design']['angle_scale_rad'];y=np.asarray(y,dtype=float)
    if y.shape!=(8,) or not np.all(np.isfinite(y)):raise ValueError('Eight finite scaled variables required')
    if np.min(y[4:]) < -1e-12 or np.max(y[4:]) > 1+1e-12:raise ValueError('Height u outside [0,1]')
    t=y[:4]*scale;ell,_=lower_height(t);z=ell+(7-ell)*y[4:]
    return np.r_[t,z*.001]

def from_physical(p):
    p=np.asarray(p);ell,_=lower_height(p[:4]);u=(p[4:]*1000-ell)/(7-ell)
    if np.min(u)<-1e-10 or np.max(u)>1+1e-10:raise ValueError('Infeasible physical design')
    return np.r_[p[:4]/read_case()['design']['angle_scale_rad'],np.clip(u,0,1)]

def chain_gradient(y,g):
    c=read_case();scale=c['design']['angle_scale_rad'];t=np.asarray(y[:4])*scale;ell,de=lower_height(t);g=np.asarray(g)
    return np.r_[scale*(g[:4]+g[4:]*(1-np.asarray(y[4:]))*de*.001),g[4:]*(7-ell)*.001]

def physical_initial():
    c=read_case();return np.r_[np.deg2rad(c['angles']['initial_deg_left_to_right']),np.asarray(c['geometry_mm']['initial_centers_z_mm'])*.001]

def certified_local_box(ev,y):
    """A conservative bound on ||F-I||_2 for EVERY trial inside this box.

    It limits only one reference mesh epoch and is removed by remeshing.
    Singular values are in [1-bound,1+bound]. No geometry domain is removed.
    """
    cfg=read_case();scale=cfg['design']['angle_scale_rad'];sizes=np.asarray(cfg['geometry_mm']['inner_sizes_mm']);ell,_=lower_height(ev.base[:4])
    alpha=np.full(4,np.deg2rad(4.));beta=.25/(7-ell);target=.4
    for attempt in range(100):
        lo=np.maximum(0,y[4:]-beta);hi=np.minimum(1,y[4:]+beta)
        emin=np.maximum(3.,ell-sizes/np.sqrt(2)*alpha);emax=np.minimum(sizes/np.sqrt(2)+cfg['design']['yoke_clearance_mm']+1e-5,ell+sizes/np.sqrt(2)*alpha)
        emax=np.maximum(emax,3.+1e-5)
        zmin=emin+(7-emin)*lo;zmax=emax+(7-emax)*hi
        dz=np.maximum(abs(zmin-ev.base[4:]*1000),abs(zmax-ev.base[4:]*1000))*.001
        ga,gc,ge=ev.map_norms;bound=float(np.max(np.sum((1-np.cos(alpha))[:,None]*ga+np.sin(alpha)[:,None]*gc+dz[:,None]*ge,axis=0)))
        if bound<=target:break
        alpha*=.8;beta*=.8
    else:raise RuntimeError('Unable to certify local mesh box')
    bounds=[(float(a-b/scale),float(a+b/scale)) for a,b in zip(y[:4],alpha)]+list(zip(lo.tolist(),hi.tolist()))
    return bounds,dict(F_minus_I_norm_upper_bound=bound,guaranteed_min_det=(1-bound)**2,guaranteed_max_relative_condition=(1+bound)/(1-bound),max_angle_step_deg=np.rad2deg(alpha).tolist(),height_u_radius=beta.tolist(),physical_height_change_upper_mm=(dz*1000).tolist(),only_local_mesh_box=True)
