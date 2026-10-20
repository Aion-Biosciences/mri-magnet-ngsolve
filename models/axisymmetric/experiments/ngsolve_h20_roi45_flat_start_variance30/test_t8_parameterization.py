import json
from types import SimpleNamespace
import numpy as np
import pytest
import axisym as a
from study_d100 import make_model,CASE,T,BOX
from shape_adjoint import face_map
from shape_safety import thickness_profile,coefficient_thickness,ShapeSafetyError
from optimize_small import run
from test_optimization_stop import FakeModel

class Fake8(FakeModel):
    def __init__(self):
        super().__init__();self.initial_thickness_mm=8.;self.radius_mm=50.;self.H_mm=20.
    def solve(self,p):
        m=super().solve(p);m['min_thickness_mm']=float((8+self.M49@p).min());return m

def test_t8_actual_geometry_and_fixed_physical_evaluation_points():
    m=make_model();assert T==8 and BOX==4.5
    vertices=np.array([v.point for v in m.mesh.vertices]);bottom=vertices[np.isclose(vertices[:,1],-.018)]
    assert len(bottom)>1 and abs(bottom[:,0].max()-.05)<1e-13
    for z,material in [(-.017,'magnet'),(-.0081,'magnet'),(-.0079,'steel'),(-.0001,'steel'),(.0001,'air')]:
        mp=m.mesh(.025,z);el=a.ng.ElementId(a.ng.VOL,mp.nr)
        assert m.mesh[el].mat==material
    probes=m.mesh(np.array([.01,.025,.049]),np.array([-.017,-.013,-.0081]))
    for shape in m.shapes:assert np.max(abs(np.asarray(shape(probes))))==0
    data=np.genfromtxt(a.BASE/'inputs'/CASE/'femm_24.csv',names=True,delimiter=',')
    assert np.max(abs(data['z_mm']-20))<1.5 and abs(data['weight_mm3'].sum()-1012.5*np.pi)<2e-10
    assert (1-BOX*np.abs(m.det_basis).sum(axis=-1)).min()>.2

@pytest.mark.parametrize('bad,reason',[(-8.,'ZERO_THICKNESS_TOPOLOGY_UNSUPPORTED'),(-8.1,'NEGATIVE_THICKNESS')])
@pytest.mark.parametrize('route',['objective','jac','thickness_fun','thickness_jac','gradient_fun','gradient_jac','callback'])
def test_all_t8_callbacks_fail_entire_run(tmp_path,bad,reason,route):
    model=Fake8();path=tmp_path/'run'
    def optimizer(fun,p,**kw):
        fun(p)
        actions={'objective':fun,'jac':kw['jac'],'thickness_fun':kw['constraints'][0]['fun'],'thickness_jac':kw['constraints'][0]['jac'],'gradient_fun':kw['constraints'][1]['fun'],'gradient_jac':kw['constraints'][1]['jac'],'callback':kw['callback']}
        actions[route](np.full(10,bad));pytest.fail('Invalid candidate returned normally')
    with pytest.raises(ShapeSafetyError) as err:run('adjoint',output_dir=path,model_factory=lambda:model,optimizer=optimizer,trust_box=(-4.5,4.5),radius_mm=50,H_mm=20,initial_thickness_mm=8)
    assert err.value.details['reason']==reason and len(model.solves)==1
    d=json.loads((path/'failure.json').read_text());assert d['status']=='FAILED' and not d['optimizer_success']
    assert d['failed_candidate']['profile']['back_z_mm']==-8 and d['last_valid']['thickness_check']['min_thickness_mm']==8
    csv=np.genfromtxt(path/'failed_candidate_profile.csv',names=True,delimiter=',');np.testing.assert_allclose(csv['thickness_mm'],csv['front_z_mm']+8)
    assert not (path/'result.json').exists()

def test_t8_constraints_snapshot_and_success_metadata(tmp_path):
    model=Fake8();p=np.full(10,-4.5)
    def optimizer(fun,x,**kw):
        assert kw['bounds']==[(-4.5,4.5)]*10
        t=kw['constraints'][0]['fun'](p);assert t.min()==pytest.approx(3.5) and t[-1]==8
        fun(p);return SimpleNamespace(x=p,success=True,message='synthetic')
    out=run('adjoint',output_dir=tmp_path/'run',model_factory=lambda:model,optimizer=optimizer,trust_box=(-4.5,4.5),radius_mm=50,H_mm=20,initial_thickness_mm=8)
    assert out['final']['min_thickness_mm']==pytest.approx(3.5) and out['settings']['initial_thickness_mm']==8
    csv=np.genfromtxt(tmp_path/'run/last_valid_profile.csv',names=True,delimiter=',');assert csv['thickness_mm'][-1]==8

def test_t8_zero_rejected_before_mesh(tmp_path,monkeypatch):
    case=tmp_path/'input';case.mkdir();(case/'reference.json').write_text(json.dumps({'radius_mm':50,'H_mm':20,'initial_pole_thickness_mm':8,'magnet_thickness_mm':10}))
    np.savetxt(case/'profile.csv',np.c_[[0,50],[-8,0]],delimiter=',',header='r_mm,front_z_mm',comments='')
    monkeypatch.setattr(a,'SplineGeometry',lambda:pytest.fail('Must stop before geometry generation'))
    with pytest.raises(ShapeSafetyError):a.geometry(case,4.8,1)

def test_t8_sign_classifier_allows_genuine_small_positive_without_clip():
    u,M=face_map();p=np.full(10,-8+1e-10);before=p.copy();d=coefficient_thickness(p,M,u,R=50,back_z_mm=-8)
    assert d['thickness_classification']=='positive';np.testing.assert_array_equal(p,before)
    assert thickness_profile([0,50],[-8,0],back_z_mm=-8)['thickness_classification']=='zero_or_roundoff_ambiguous'
