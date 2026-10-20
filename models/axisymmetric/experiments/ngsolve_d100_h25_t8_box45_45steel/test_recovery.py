import numpy as np
from recovery import basis,recover,analytic_psi
from analytic_disk import cylinder_field

def test_harmonic_basis_and_recovery():
    rng=np.random.default_rng(217);r=rng.uniform(.0002,.008,1600);z=rng.uniform(.021,.029,1600)
    U,Br,Bz=basis(r,z,.025,6);c=np.array([.025,-.006,.0003,-.00008,1e-5,-1e-6,3e-7])
    d=np.c_[r,z,2*np.pi*r*r*(U@c),np.zeros(len(r))]
    br,bz,center,_=recover(d,.025,r,z)
    np.testing.assert_allclose(br,Br@c,atol=1e-15)
    np.testing.assert_allclose(bz,Bz@c,atol=1e-15)
    assert abs(center-2*c[0])<1e-14
    # Independent differential Maxwell check: div B and axisymmetric curl B.
    e=1e-7
    brp,bzp=basis(r+e,z,.025,6)[1:];brm,bzm=basis(r-e,z,.025,6)[1:]
    brzp,bzzp=basis(r,z+e,.025,6)[1:];brzm,bzzm=basis(r,z-e,.025,6)[1:]
    div=(brp-brm)@c/(2*e)+br/r+(bzzp-bzzm)@c/(2*e)
    curl=(brzp-brzm-bzp+bzm)@c/(2*e)
    assert max(abs(div).max(),abs(curl).max())<1e-9

def test_recovery_independent_analytic_cylinder():
    rng=np.random.default_rng(319);r=rng.uniform(.0002,.008,1400);z=rng.uniform(.036,.044,1400)
    psi=analytic_psi(r,z);d=np.c_[r,z,psi,np.zeros(len(r))]
    rr=r[:400]*.6;zz=.04+(z[:400]-.04)*.375
    br,bz,c,_=recover(d,.04,rr,zz,degree=8)
    ar,az=cylinder_field(rr,zz)
    assert max(abs(br-ar).max(),abs(bz-az).max())/c*1e6<.002
