import math
import numpy as np
import pytest
from magnet_gui.rf_analytic import (MU0,skin_depth,round_wire_impedance,slab_surface_impedance,
    multilayer_slab_reference,loop_axis_field,rectangular_coil_axis_field,
    rectangular_coil_inductance,coil_halfspace_delta_impedance)


def test_wire_dc_and_low_frequency_internal_inductance():
    a=.0001;sigma=58e6;length=.001;f=1
    rdc=length/(math.pi*a*a*sigma)
    assert round_wire_impedance(a,0,length_m=length)==pytest.approx(rdc)
    z=round_wire_impedance(a,f,length_m=length)
    assert z.real==pytest.approx(rdc,rel=1e-8)
    assert z.imag/(2*math.pi*f)==pytest.approx(MU0*length/(8*math.pi),rel=1e-7)
    zreturn=round_wire_impedance(a,f,length_m=length,outer_radius_m=4*a)
    assert (zreturn-z).imag==pytest.approx(f*MU0*length*math.log(4))


def test_wire_high_frequency_and_passivity():
    a=.001;sigma=58e6;f=1e9
    z=round_wire_impedance(a,f,sigma)
    asymptote=1/(2*math.pi*a*sigma*skin_depth(f,sigma))
    assert z.real>0 and z.imag>0
    curvature=1/(4*math.pi*a*a*sigma)
    assert z.real==pytest.approx(asymptote+curvature,rel=1e-5)
    assert z.imag==pytest.approx(asymptote,rel=.001)


def test_layer_transfer_matches_single_material_and_interface():
    t=.0002;f=2e6;sigma=58e6
    direct=slab_surface_impedance(t,f,sigma)
    ref=multilayer_slab_reference([(t/2,sigma,1),(t/2,sigma,1)],f,[0,t/2-1e-13,t/2+1e-13,t])
    assert ref['surface_impedance_ohm']==pytest.approx(direct,rel=1e-12)
    assert abs(ref['back_H_A_m'])<1e-11
    assert np.allclose(ref['H_E'][1],ref['H_E'][2],rtol=1e-7,atol=1e-9)


def test_slab_dc_and_thick_skin_asymptotes():
    assert slab_surface_impedance(.001,0)==pytest.approx(1/(58e6*.001))
    delta=skin_depth(2e6,58e6)
    assert slab_surface_impedance(delta*20,2e6)==pytest.approx((1+1j)/(58e6*delta),rel=1e-12)


def test_coil_biot_savart_and_inverse_radius_integral():
    r=.005;assert loop_axis_field(r,0)==pytest.approx(MU0/(2*r))
    assert rectangular_coil_axis_field(r-.000001,r+.000001,-.000001,.000001)==pytest.approx(MU0/(2*r),rel=1e-7)
    ri=.0008;ro=.0012;th=.0004
    exact=MU0/(th*math.log(ro/ri))*(math.asinh(th/(2*ri))-math.asinh(th/(2*ro)))
    assert rectangular_coil_axis_field(ri,ro,-th/2,th/2,radial_current='inverse_radius')==pytest.approx(exact,rel=1e-12)


def test_maxwell_integral_convergence_and_length_scaling():
    a=rectangular_coil_inductance(.0045,.0055,.001,48)
    b=rectangular_coil_inductance(.0045,.0055,.001,72)
    assert a==pytest.approx(b,rel=.0002)
    assert rectangular_coil_inductance(.009,.011,.002,48)==pytest.approx(2*a,rel=1e-12)


def test_halfspace_passivity_and_identical_layer_invariance():
    args=(.0045,.0055,.002,.003,1e4)
    z=coil_halfspace_delta_impedance(*args)['delta_Z_ohm']
    same=coil_halfspace_delta_impedance(*args,top_layer=(.00015,58e6,1))['delta_Z_ohm']
    assert z.real>0 and z.imag<0
    assert same==pytest.approx(z,rel=1e-10)


@pytest.mark.parametrize('value',[-1,float('inf'),float('nan'),True])
def test_reject_nonphysical_frequency(value):
    with pytest.raises(ValueError):round_wire_impedance(.0001,value)


def test_reject_unknown_suite(tmp_path):
    from magnet_gui.rf_benchmarks import run_validation
    with pytest.raises(ValueError):run_validation(tmp_path,suite='unknown')
