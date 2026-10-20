import json
import numpy as np
from numpy.polynomial.legendre import leggauss
from scipy.interpolate import BSpline
import ngsolve as ng
import axisym as a

def test_saved_sampling_and_objective():
    for name in ['D80_H40_flat','D50_H25_best']:
        case=a.BASE/'inputs'/name;ref=json.loads((case/'reference.json').read_text())
        for n in [24,96,192]:
            d=np.genfromtxt(case/f'femm_{n}.csv',names=True,delimiter=',');t,wt=leggauss(n);q,wq=leggauss(n);q=(q+1)/2;wq=wq/2
            tt,qq=np.meshgrid(t,q,indexing='ij');r=5*np.sqrt((1-tt**2)*qq);z=ref['H_mm']+1.5*tt;w=np.pi*25*1.5*(1-tt**2)*wt[:,None]*wq[None,:]
            np.testing.assert_allclose(d['r_mm'],r.ravel(),rtol=0,atol=2e-13);np.testing.assert_allclose(d['z_mm'],z.ravel(),rtol=0,atol=2e-13);np.testing.assert_allclose(d['weight_mm3'],w.ravel(),rtol=5e-12)
            assert abs(w.sum()-50*np.pi)<2e-11
            m,_=a.fit_metrics(d,d['Br_T'],d['Bz_T'],ref['center_Bmag_T'],ref['H_mm'])
            expected=ref['reference_metrics'][str(n)]
            assert abs(m['rms_ppm']-expected['after_linear_removal']['rms_ppm'])<1e-7
            assert abs(m['gradient_T_m']-expected['g_T_per_m'])<1e-11
            scaled,_=a.fit_metrics(d,1e-12*d['Br_T'],1e-12*d['Bz_T'],1e-12*ref['center_Bmag_T'],ref['H_mm'])
            assert abs(scaled['rms_ppm']-m['rms_ppm'])<1e-7

def test_femm_spline_and_consistent_tangent():
    bh,mur,hc=a.material_data(a.BASE/'inputs/D80_H40_flat/initial_model.fem');curve=a.make_curve(bh)
    # Independent translation of FEMM fkn/matprop.cpp GetSlopes tridiagonal system.
    b,H=bh.T;n=len(b);M=np.zeros((n,n));rhs=np.zeros(n)
    for i in [0,n-1]:
        j=1 if i==0 else n-2;d=abs(b[i]-b[j]);M[i,i]=4/d;M[i,j]=2/d;rhs[i]=6*abs(H[i]-H[j])/d**2
    for i in range(1,n-1):
        d1=b[i]-b[i-1];d2=b[i+1]-b[i];M[i,i-1]=2/d1;M[i,i]=4*(d1+d2)/(d1*d2);M[i,i+1]=2/d2;rhs[i]=6*(H[i]-H[i-1])/d1**2+6*(H[i+1]-H[i])/d2**2
    np.testing.assert_allclose(curve(b,1),np.linalg.solve(M,rhs),rtol=2e-13)
    s=BSpline.from_power_basis(curve,bc_type='natural');native=ng.BSpline(4,s.t.tolist(),s.c.tolist())
    for B in np.linspace(0,b[-1],101):assert abs(native(float(B))-curve(B))<1e-8
    assert mur==1.05 and hc==969969 and abs(a.MU0*mur*hc-1.279843943536132)<1e-14
    for B in [.01,.2,.8,1.5,1.9,2.2]:
        vec=np.array([.6,.8])*B;unit=vec/B;nu=float(curve(B)/B);tangent=nu*np.eye(2)+(curve(B,1)-nu)*np.outer(unit,unit)
        def Hvec(v):norm=np.linalg.norm(v);return curve(norm)*v/norm
        eps=1e-7;fd=np.column_stack([(Hvec(vec+eps*np.eye(2)[j])-Hvec(vec-eps*np.eye(2)[j]))/(2*eps) for j in range(2)])
        np.testing.assert_allclose(tangent,fd,rtol=3e-7)

def test_geometry_volumes_and_axis_regularity():
    mesh,_=a.geometry(a.BASE/'inputs/D80_H40_flat',.24,2)
    vols=list(ng.Integrate(2*np.pi*ng.x,mesh,region_wise=True))
    assert abs(vols[1]-np.pi*.04**2*.005)<1e-15;assert abs(vols[2]-np.pi*.04**2*.01)<1e-15
    u=ng.GridFunction(ng.H1(mesh,order=2));u.Set(ng.x**2+ng.y**2)
    for r,z in [(0,.04),(.003,.04),(.02,-.002)]:
        actual=a.B(u)(mesh(r,z));np.testing.assert_allclose(actual,[-2*r*z,4*r*r+2*z*z],atol=1e-12)

def test_assembled_nonlinear_jacobian():
    mesh,_=a.geometry(a.BASE/'inputs/D80_H40_flat',.24,3);fes=ng.H1(mesh,order=2,dirichlet='outer');u,v=fes.TnT();g=ng.GridFunction(fes)
    bh,mur,hc=a.material_data(a.BASE/'inputs/D80_H40_flat/initial_model.fem');s=BSpline.from_power_basis(a.make_curve(bh),bc_type='natural');s=ng.BSpline(4,s.t.tolist(),s.c.tolist())
    bu=a.B(u);mag=ng.sqrt(bu*bu+1e-24);nu=mesh.MaterialCF({'steel':s(mag)/mag,'magnet':1/(a.MU0*mur)},default=1/a.MU0)
    form=ng.BilinearForm(fes,symmetric=True);form+=a.MU0*ng.x*nu*bu*a.B(v)*ng.dx(bonus_intorder=4)
    g.Set(.8*ng.exp(-10*(ng.x**2+ng.y**2)));old=g.vec.FV().NumPy().copy();direction=g.vec.CreateVector();rng=np.random.default_rng(42)
    d=rng.normal(size=fes.ndof);d[~np.array(fes.FreeDofs(),dtype=bool)]=0;d/=np.linalg.norm(d);direction.FV().NumPy()[:]=d
    form.AssembleLinearization(g.vec);jv=g.vec.CreateVector();jv.data=form.mat*direction;rp=g.vec.CreateVector();rm=g.vec.CreateVector()
    errors=[]
    for eps in [1e-5,1e-6,1e-7]:
        g.vec.FV().NumPy()[:]=old+eps*d;form.Apply(g.vec,rp);g.vec.FV().NumPy()[:]=old-eps*d;form.Apply(g.vec,rm)
        errors.append(np.linalg.norm((rp.FV().NumPy()-rm.FV().NumPy())/(2*eps)-jv.FV().NumPy())/np.linalg.norm(jv.FV().NumPy()))
    assert min(errors)<2e-7,errors

def test_linear_cylinder_against_analytic_axis_field():
    # Magnet has mu_r=1 and steel is replaced by air ONLY in this validation.
    mesh,_=a.geometry(a.BASE/'inputs/D80_H40_flat',3.84,.5);fes=ng.H1(mesh,order=4,dirichlet='outer');u,v=fes.TnT();g=ng.GridFunction(fes)
    A=ng.BilinearForm(fes,symmetric=True);A+=ng.x*a.B(u)*a.B(v)*ng.dx
    f=ng.LinearForm(fes);hc=969969.;f+=a.MU0*ng.x*mesh.MaterialCF({'magnet':hc},default=0)*a.B(v)[1]*ng.dx
    A.Assemble();f.Assemble();g.vec.data=A.mat.Inverse(fes.FreeDofs(),inverse='sparsecholesky')*f.vec
    errors=[]
    for z in [.025,.04,.06]:
        analytic=a.MU0*hc/2*((z+.015)/np.sqrt((z+.015)**2+.04**2)-(z+.005)/np.sqrt((z+.005)**2+.04**2));actual=a.B(g)(mesh(0,z))[1];errors.append((actual-analytic)/analytic)
    assert max(abs(np.array(errors)))<4e-5,errors
