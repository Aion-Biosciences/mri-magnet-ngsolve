import json
import numpy as np
import pytest
import ngsolve as ng
import axisym as a
from study_d100 import CASE,ROOT,make_model
from shape_adjoint import Model,face_map
from material_law import SteelLaw
from optimization_run import RunRecorder
from shape_safety import ShapeSafetyError

def test_d100_geometry_volumes_axis_and_fixed_roi():
    m=make_model();assert m.radius_mm==50 and m.H_mm==25 and m.initial_thickness_mm==8
    vols=list(ng.Integrate(2*np.pi*ng.x,m.mesh,region_wise=True))
    assert abs(vols[1]-np.pi*.05**2*.008)<1e-15
    assert abs(vols[2]-np.pi*.05**2*.01)<1e-15
    assert max(abs(m.data['z_mm']-25))<1.5 and max(m.data['r_mm'])<5
    assert abs(m.data['weight_mm3'].sum()-50*np.pi)<2e-11
    mp=m.mesh(m.data['r_mm']*.001,m.data['z_mm']*.001)
    for shape in m.shapes:assert np.max(abs(np.asarray(shape(mp))))==0
    m.g.Set(ng.y);assert abs(float((m.Cz@m.g.vec.FV().NumPy())[0])-.05)<1e-12
    assert np.max(abs(m.M49[-1]))==0 and m.evaluator_error<1e-12

def test_d100_saved_failure_profile_uses_radius50(tmp_path):
    u,M=face_map();r=RunRecorder(tmp_path/'run',u,M,'test',radius_mm=50,H_mm=25,initial_thickness_mm=8)
    with pytest.raises(ShapeSafetyError):r.prepare(np.full(10,-8.),'probe')
    d=json.loads((tmp_path/'run/failure.json').read_text());assert d['failed_candidate']['profile']['r_mm'][-1]==50
    assert d['failed_candidate']['profile']['ROI_center_H_mm']==25 and not d['optimizer_success']

def test_equivalent_pchip_preserves_previous_D80_result():
    expected=json.loads((a.BASE/'fixtures/legacy_D80_material45_baseline.json').read_text())[0]['metrics']
    m=Model(steel_law=SteelLaw('sensors2024'));met=m.solve(np.zeros(10),zero=True)
    assert abs(met['rms_ppm']-expected['rms_ppm'])<1e-7
    assert abs(met['center_T']-expected['center_T'])<1e-12
