import numpy as np
from analytic_disk import cylinder_field,MU0

def test_disk_biot_savart_quadrature_and_axis_limit():
    r=np.array([0,1e-6,.003,.005]);z=np.array([.025,.04,.041,.039]);b=cylinder_field(r,z,64);c=cylinder_field(r,z,128)
    # Elliptic-loop Br subtracts nearly equal terms close to the axis.
    # 2e-13 T accommodates that roundoff, still <6e-6 ppm of the center field.
    np.testing.assert_allclose(b,c,atol=2e-13,rtol=1e-12)
    axis=cylinder_field(np.zeros(3),np.array([.025,.04,.06]));small=cylinder_field(np.full(3,1e-6),np.array([.025,.04,.06]))
    np.testing.assert_allclose(axis[1],small[1],atol=1e-10,rtol=1e-8)
    assert np.max(abs(small[0]))<2e-6
    # div B = (1/r)d(r Br)/dr + dBz/dz for a source-free point.
    r=.003;z=.04;h=1e-6
    div=((r+h)*cylinder_field(r+h,z)[0]-(r-h)*cylinder_field(r-h,z)[0])/(2*h*r)+(cylinder_field(r,z+h)[1]-cylinder_field(r,z-h)[1])/(2*h)
    assert abs(div)<1e-8
