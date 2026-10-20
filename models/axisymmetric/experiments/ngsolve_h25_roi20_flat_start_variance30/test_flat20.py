import json
import numpy as np
import pytest
import axisym as a
from run_regularized import make_model,weights
from run_flat20 import CASE

@pytest.mark.parametrize('n',[24,96,192])
def test_d20_ellipsoid_quadrature_volume_moments_and_boundaries(n):
    d=np.genfromtxt(a.BASE/'inputs'/CASE/f'femm_{n}.csv',names=True,delimiter=',');w=d['weight_mm3'];w=w/w.sum();r=d['r_mm'];z=d['z_mm']-25
    assert len(w)==n*n and np.all(w>0)
    assert 9.9<r.max()<10 and abs(z).max()<1.5
    assert np.max((r/10)**2+(z/1.5)**2)<1
    assert d['weight_mm3'].sum()==pytest.approx(200*np.pi,rel=1e-13)
    assert w@r**2==pytest.approx(40,rel=1e-13)
    assert w@z**2==pytest.approx(.45,rel=1e-13)
    assert abs(w@z)<1e-14

def test_lambda_is_inherited_exactly_not_recalibrated_and_initial_shape_is_exactly_flat():
    c=json.loads((a.BASE/'study/conditions.json').read_text());p=json.loads((a.BASE/'baseline/previous_d20_summary.json').read_text())
    assert weights()['30']==c['fixed_lambda']==p['fixed_lambda']==0.003692780068052225
    assert c['lambda_recalibrated'] is False
    np.testing.assert_array_equal(c['initial_p_mm'],np.zeros(10))
    from run_regularized import shape_metrics
    stats=shape_metrics(np.zeros(10))
    assert stats['J_t']==0 and stats['thickness_mean_mm']==8 and stats['min_thickness_mm']==8 and stats['max_thickness_mm']==8

def test_all_d20_samples_are_in_refined_air_and_have_zero_mesh_displacement():
    m=make_model(weights()['30']);base=m.base;data=base.data;points=base.mesh(data['r_mm']*.001,data['z_mm']*.001)
    for shape in base.shapes:assert np.max(abs(np.asarray(shape(points))))==0
    for r in [0.001,.0079,.00999,.01299]:
        mp=base.mesh(r,.025);assert base.mesh[a.ng.ElementId(a.ng.VOL,mp.nr)].mat=='roi'
    mp=base.mesh(.01301,.025);assert base.mesh[a.ng.ElementId(a.ng.VOL,mp.nr)].mat=='air'
    np.testing.assert_array_equal(base.X[:,1],data['z_mm']*.001-.025)
    assert np.max(abs(base.Pr@np.zeros(base.fes.ndof)))==0
    assert (1-4.5*np.abs(base.det_basis).sum(axis=-1)).min()>.2
