import json
import numpy as np
import pytest
import axisym as a
from run_d50_h18 import CASE
from run_regularized import weights,make_model,shape_metrics
@pytest.mark.parametrize('n',[24,48,96,192,384])
def test_d50_h18_quadrature(n):
    d=np.genfromtxt(a.BASE/'inputs'/CASE/f'femm_{n}.csv',names=True,delimiter=',');r=d['r_mm'];z=d['z_mm']-18;w=d['weight_mm3'];v=w.sum();w=w/v
    assert len(w)==n*n and np.all(w>0) and 24.5<r.max()<25. and abs(z).max()<1.5
    assert np.max((r/25.)**2+(z/1.5)**2)<1
    assert v==pytest.approx(1250*np.pi,rel=1e-13)
    assert w@r**2==pytest.approx(250.,rel=1e-13) and w@z**2==pytest.approx(.45,rel=1e-13) and abs(w@z)<1e-14
def test_fixed_lambda_exact_flat():
    c=json.loads((a.BASE/'study/conditions.json').read_text());assert c['H_mm']==18 and c['ROI_D_mm']==50
    assert weights()['30']==c['fixed_lambda']==.003692780068052225 and not c['lambda_recalibrated']
    np.testing.assert_array_equal(c['initial_p_mm'],np.zeros(10));s=shape_metrics(np.zeros(10));assert s['J_t']==0 and s['min_thickness_mm']==s['max_thickness_mm']==8
def test_d50_h18_fixed_ROI_and_refinement():
    m=make_model(weights()['30']).base;d=m.data;points=m.mesh(d['r_mm']*.001,d['z_mm']*.001)
    for shape in m.shapes:assert np.max(abs(np.asarray(shape(points))))==0
    for r in [.001,.015,.02499,.02549]:assert m.mesh[a.ng.ElementId(a.ng.VOL,m.mesh(r,.018).nr)].mat=='roi'
    assert m.mesh[a.ng.ElementId(a.ng.VOL,m.mesh(.02551,.018).nr)].mat=='air'
    np.testing.assert_array_equal(m.X[:,1],d['z_mm']*.001-m.H_mm*.001)
    assert m.H_mm==18 and (1-4.5*abs(m.det_basis).sum(axis=-1)).min()>.2
def test_prior_D45_is_comparison_only():
    b=json.loads((a.BASE/'baseline/selected_candidate.json').read_text());old=json.loads((a.BASE/'baseline/previous_D45.json').read_text())
    np.testing.assert_array_equal(b['p_mm'],np.zeros(10));assert max(abs(np.asarray(old['p_mm'])))>0
    assert old['source_ROI_D_mm']==45 and old['evaluation_ROI_D_mm']==50
