import numpy as np
import ngsolve as ng
import pytest
from material_law import SteelLaw,MU0

@pytest.mark.parametrize('name',['sensors2024','ma2015'])
def test_exact_points_positive_tangent_and_c1_tail(name):
    law=SteelLaw(name);b,h=law.bh.T
    np.testing.assert_allclose(law.evaluate(b),h,rtol=1e-14,atol=1e-11)
    x=np.linspace(0,3,30001);assert min(law.evaluate(x,1))>0
    end=b[-1];eps=1e-8
    np.testing.assert_allclose(law.evaluate(end-eps,1),law.evaluate(end+eps,1),rtol=2e-5)
    np.testing.assert_allclose(law.evaluate(3,1),1/MU0,rtol=1e-8)
    np.testing.assert_allclose((law.evaluate(x[10:-10]+1e-8)-law.evaluate(x[10:-10]-1e-8))/2e-8,law.evaluate(x[10:-10],1),rtol=1e-5,atol=.01)

@pytest.mark.parametrize('name',['sensors2024','ma2015'])
def test_ngsolve_value_and_ad_tangent_match_scipy(name):
    from netgen.geom2d import unit_square
    mesh=ng.Mesh(unit_square.GenerateMesh(maxh=.5));law=SteelLaw(name);p=ng.Parameter(.1);f=law.cf(p);df=f.Diff(p,ng.CF(1));pt=mesh(.2,.2)
    for value in np.r_[np.linspace(0,2.5,113),law.bh[:,0]]:
        p.Set(value)
        np.testing.assert_allclose(f(pt),law.evaluate(value),rtol=1e-11,atol=1e-9)
        np.testing.assert_allclose(df(pt),law.evaluate(value,1),rtol=1e-11,atol=1e-8)
