"""Small independent reductions used to test the complex RF operators.

These are explicitly labelled validation fixtures, not the GUI coil solver.
The annular fixture has an imposed uniform current, matching Dodd-Deeds.
"""
from __future__ import annotations
import math
from pathlib import Path
import time
import numpy as np

MU0=4e-7*math.pi

def _solve(fes,a,f,initial=None):
    import ngsolve as ng
    a.Assemble(); f.Assemble(); u=ng.GridFunction(fes)
    if initial is not None: u.vec.data=initial.vec
    rhs=f.vec.CreateVector(); rhs.data=f.vec-a.mat*u.vec
    u.vec.data+=a.mat.Inverse(freedofs=fes.FreeDofs(),inverse='umfpack')*rhs
    residual=rhs.CreateVector(); residual.data=f.vec-a.mat*u.vec
    indices=np.flatnonzero(np.array(list(fes.FreeDofs()),dtype=bool))
    rn=np.asarray(residual.FV().NumPy())[indices]
    fn=np.asarray(rhs.FV().NumPy())[indices]
    rel=float(np.linalg.norm(rn)/max(np.linalg.norm(fn),1e-300))
    if not np.isfinite(rel) or rel>1e-8: raise ValueError(f'Validation solve unconverged: {rel}')
    return u,rel

def solve_axisymmetric_coil_plate(*,r_inner_m=.0045,r_outer_m=.0055,z_bottom_m=.002,z_top_m=.003,
                                 frequency_hz=1e4,sigma_S_m=5.8e7,with_plate=True,
                                 outer_radius_m=.03,air_height_m=.03,plate_depth_m=.015,
                                 maxh_m=.002,coil_h_m=.0004,plate_h_m=.0006,order=2,output_dir=None,top_layer=None):
    """Axisymmetric complex A_phi FEM; prescribed 1 A RMS coil current."""
    import ngsolve as ng
    from netgen.occ import WorkPlane,OCCGeometry,Glue
    ng.SetNumThreads(1); start=time.monotonic(); w=2*math.pi*frequency_hz
    def rect(x,y,width,height): return WorkPlane().MoveTo(x,y).Rectangle(width,height).Face()
    frame=rect(0,-plate_depth_m,outer_radius_m,air_height_m+plate_depth_m)
    frame.edges.name='outer'
    coil=rect(r_inner_m,z_bottom_m,r_outer_m-r_inner_m,z_top_m-z_bottom_m)
    coil.faces.name='coil'; coil.faces.maxh=coil_h_m
    if with_plate:
        plate=rect(0,-plate_depth_m,outer_radius_m,plate_depth_m)
        air=frame-plate-coil; air.faces.name='air'
        if top_layer is not None:
            layer_t,layer_sigma,layer_mu=top_layer
            if layer_mu != 1: raise ValueError('This validation fixture currently requires nonmagnetic layers')
            layer=rect(0,-layer_t,outer_radius_m,layer_t);layer.faces.name='layer';layer.faces.maxh=layer_t/2
            plate=plate-layer
            plate.faces.name='plate';plate.faces.maxh=plate_h_m
            geo=OCCGeometry(Glue([air,coil,plate,layer]),dim=2)
        else:
            plate.faces.name='plate'; plate.faces.maxh=plate_h_m
            geo=OCCGeometry(Glue([air,coil,plate]),dim=2)
    else:
        air=frame-coil; air.faces.name='air'; geo=OCCGeometry(Glue([air,coil]),dim=2)
    mesh=ng.Mesh(geo.GenerateMesh(maxh=maxh_m))
    fes=ng.H1(mesh,order=order,complex=True,dirichlet='outer')
    a,v=fes.TnT(); r=ng.x; da=ng.grad(a); dv=ng.grad(v)
    weight=2*math.pi*r
    sigma=mesh.MaterialCF({'plate':sigma_S_m,'layer':top_layer[1] if top_layer else sigma_S_m},default=0.)
    # Unknown Aphi/mu0 keeps stiffness and source at a useful numerical scale.
    form=ng.BilinearForm(fes,symmetric=True)
    form+=( (da[0]+a/r)*(dv[0]+v/r)+da[1]*dv[1]+1j*w*MU0*sigma*a*v)*weight*ng.dx
    source=ng.LinearForm(fes)
    area=(r_outer_m-r_inner_m)*(z_top_m-z_bottom_m)
    source+=v/area*weight*ng.dx('coil')
    sol,res=_solve(fes,form,source); A=MU0*sol
    Z=1j*w*ng.Integrate(A/area*weight*ng.dx('coil'),mesh)
    loss=float((w*w*ng.Integrate(sigma*A*ng.Conj(A)*weight,mesh)).real)
    power=float(Z.real); balance=abs(power-loss)/max(abs(power),abs(loss),1e-30)
    # Both sides vanish in vacuum; absolute tolerance avoids dividing by roundoff.
    if not with_plate and abs(power)<1e-12 and abs(loss)<1e-12: balance=0.
    # Axis Bz is obtained from Aphi/r as r -> 0; use a small positive radius.
    axis_radius=min(r_inner_m*.0001,1e-6)
    point=mesh(axis_radius,0.)
    Bz=(MU0*(ng.grad(sol)[0]+sol/r))(point)
    report=dict(model='axisymmetric_uniform_current_annular_coil'+('_halfspace_truncated' if with_plate else '_vacuum'),
        frequency_hz=frequency_hz,impedance_ohm={'real':float(Z.real),'imag':float(Z.imag)},
        inductance_H=float(Z.imag/w),losses_W={'conductor':loss},input_power_W=power,
        power_balance_relative=float(balance),true_relative_residual=res,ndof=fes.ndof,elements=mesh.ne,
        axis_Bz_T={'real':float(Bz.real),'imag':float(Bz.imag)},axis_sample_radius_m=axis_radius,
        outer_radius_m=outer_radius_m,air_height_m=air_height_m,plate_depth_m=plate_depth_m,
        maxh_m=maxh_m,coil_h_m=coil_h_m,plate_h_m=plate_h_m,order=order,elapsed_s=time.monotonic()-start,
        phasor='exp(+j omega t); RMS',current_A=1.,new_FEM_solves=1)
    if with_plate and (power<0 or balance>1e-6): raise ValueError(f'Invalid power balance: {report}')
    if output_dir:
        from .jobs import write
        out=Path(output_dir); out.mkdir(parents=True,exist_ok=True)
        mesh.ngmesh.Save(str(out/'axisymmetric_mesh.vol')); sol.Save(str(out/'axisymmetric_A_over_mu0.sol'))
        write(out/'axisymmetric_report.json',report)
    return report

def solve_slab(*,thickness_m=.0002,width_m=.0003,frequency_hz=2e6,sigma_S_m=58e6,
               maxh_m=.00005,order=2,output_dir=None):
    """3D volume diffusion slab with H_z(0)=1,H_z(t)=0 and natural sides."""
    import ngsolve as ng
    from netgen.occ import Box,Pnt,X,OCCGeometry
    ng.SetNumThreads(1); start=time.monotonic(); w=2*math.pi*frequency_hz
    box=Box(Pnt(0,0,0),Pnt(thickness_m,width_m,width_m));box.mat('conductor')
    box.faces.Min(X).name='drive';box.faces.Max(X).name='back'
    mesh=ng.Mesh(OCCGeometry(box).GenerateMesh(maxh=maxh_m))
    fes=ng.H1(mesh,order=order,complex=True,dirichlet='drive|back')
    h,v=fes.TnT();form=ng.BilinearForm(fes,symmetric=True)
    form+=(ng.grad(h)*ng.grad(v)/sigma_S_m+1j*w*MU0*h*v)*ng.dx
    rhs=ng.LinearForm(fes);initial=ng.GridFunction(fes);initial.Set(1-ng.x/thickness_m,definedon=mesh.Boundaries('drive|back'))
    sol,res=_solve(fes,form,rhs,initial)
    # Port work from the assembled residual is exact for the chosen FE trace.
    reaction=rhs.vec.CreateVector();reaction.data=form.mat*sol.vec
    trace=ng.GridFunction(fes);trace.Set(1,definedon=mesh.Boundaries('drive'))
    power=complex(np.vdot(trace.vec.FV().NumPy(),reaction.FV().NumPy()))
    loss=complex(ng.Integrate(ng.grad(sol)*ng.Conj(ng.grad(sol))/sigma_S_m,mesh)).real
    surface_z=power/(width_m*width_m)
    balance=abs(power.real-loss)/max(abs(power.real),abs(loss),1e-30)
    if not np.isfinite(balance) or power.real<=0 or loss<0 or balance>1e-6:
        raise ValueError('Slab solution rejected: passive power balance failed')
    report=dict(model='3D_finite_conducting_slab_H_diffusion',frequency_hz=frequency_hz,
        surface_impedance_ohm={'real':surface_z.real,'imag':surface_z.imag},input_power_W=power.real,
        losses_W={'conductor':loss},power_balance_relative=balance,true_relative_residual=res,
        ndof=fes.ndof,elements=mesh.ne,maxh_m=maxh_m,order=order,elapsed_s=time.monotonic()-start,new_FEM_solves=1)
    if output_dir:
        from .jobs import write
        out=Path(output_dir);out.mkdir(parents=True,exist_ok=True);write(out/'slab_report.json',report)
    return report
