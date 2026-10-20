"""Fast lifecycle tests: synthetic objectives, no new physical optimization."""
import json,subprocess,sys
from types import SimpleNamespace
from pathlib import Path
import numpy as np
import pytest
import axisym as a
from shape_safety import thickness_profile,coefficient_thickness,ShapeSafetyError,remesh_supported
from shape_adjoint import face_map
from optimize_small import run

class Vector:
    def __init__(self):self.values=np.zeros(10)
    def FV(self):return self
    def NumPy(self):return self.values

class FakeModel:
    def __init__(self):
        self.u49,self.M49=face_map();self.g=SimpleNamespace(vec=Vector());self.solves=[];self.h=1;self.order=3;self.L=3.84;self.tol=1e-11;self.setup_s=0.
    def solve(self,p):
        p=np.asarray(p);self.solves.append(p.copy());self.g.vec.values[:]=p
        J=float(1+np.dot(p,p));return {'J':J,'rms_ppm':100*np.sqrt(J),'center_T':.05,'gradient_T_m':-1.,'min_thickness_mm':float((5+self.M49@p).min())}
    def adjoints(self):return {'J':(2*self.g.vec.values).tolist(),'gradient_T_m':[0.]*10},{}

def test_expanded_search_box_and_shared_adjoints(tmp_path):
    model=FakeModel();counter=[];original=model.adjoints
    def counted():counter.append(True);return original()
    model.adjoints=counted
    def optimizer(fun,p,**kw):
        assert kw['bounds']==[(-3.,3.)]*10 and kw['options']['maxiter']==60
        fun(p);kw['jac'](p);kw['constraints'][1]['jac'](p)
        assert len(counter)==1
        return SimpleNamespace(x=p,success=True,message='Synthetic success')
    out=run('adjoint',maxiter=60,trust_box=(-3,3),initial_p=np.full(10,2.),output_dir=tmp_path/'expanded',model_factory=lambda:model,optimizer=optimizer)
    assert out['settings']['trust_box_mm']==[-3,3]

@pytest.mark.parametrize('delta,classification',[(1.,'positive'),(1e-10,'positive'),(1e-13,'positive'),(1e-14,'zero_or_roundoff_ambiguous'),(0.,'zero_or_roundoff_ambiguous'),(-1e-14,'zero_or_roundoff_ambiguous'),(-1e-13,'negative'),(-1.,'negative')])
def test_explicit_sign_rule_without_clipping(delta,classification):
    front=np.array([-5+delta,0.]);before=front.copy();r=thickness_profile([0.,40.],front)
    assert r['thickness_classification']==classification
    np.testing.assert_array_equal(front,before)
    assert r['min_thickness_mm']==float((front+5).min())

def test_segment_minima_include_internal_vertices_crossings_and_flat_zero():
    x=thickness_profile([0.,1.,2.],[-4.,-6.,-4.])
    assert x['min_thickness_mm']==-1 and x['minimum_vertex_indices']==[1]
    assert x['segment_min_thickness_mm']==[-1.,-1.] and x['zero_crossings_r_mm']==[.5,1.5]
    flat=thickness_profile([0.,1.,2.,3.],[-4.,-5.,-5.,-4.]);assert flat['zero_or_roundoff_segments']==[[1.,2.]]
    # Positive straight-segment endpoints cannot hide a negative interior minimum.
    front=np.array([-4.999,-4.9,-3.]);dense=np.interp(np.linspace(0,2,10001),[0,1,2],front)+5
    assert thickness_profile([0,1,2],front)['min_thickness_mm']==dense.min()

@pytest.mark.parametrize('front',[[-5.,0.],[-5.1,0.]])
def test_geometry_rejected_before_geometry_builder(tmp_path,monkeypatch,front):
    case=tmp_path/'input';case.mkdir();(case/'reference.json').write_text(json.dumps({'radius_mm':40,'H_mm':25}))
    np.savetxt(case/'profile.csv',np.c_[[0,40],front],delimiter=',',header='r_mm,front_z_mm',comments='')
    def forbidden():pytest.fail('Mesh/geometry builder must not be entered')
    monkeypatch.setattr(a,'SplineGeometry',forbidden)
    with pytest.raises(ShapeSafetyError):a.geometry(case,3.84,1)

@pytest.mark.parametrize('bad',[np.full(10,-5.),np.full(10,-5.1)])
def test_initial_failure_precedes_model_mesh_and_saves_null_history(tmp_path,bad):
    def forbidden():pytest.fail('Model construction must not occur')
    path=tmp_path/'run'
    with pytest.raises(ShapeSafetyError):run('adjoint',initial_p=bad,output_dir=path,model_factory=forbidden)
    result=json.loads((path/'failure.json').read_text());assert result['status']=='FAILED' and result['optimizer_success'] is False
    assert result['last_valid'] is None and result['best_valid'] is None and result['failed_candidate']['phase']=='initial_pre_mesh'
    assert not (path/'result.json').exists()

@pytest.mark.parametrize('bad,reason',[(np.full(10,-5.),'ZERO_THICKNESS_TOPOLOGY_UNSUPPORTED'),(np.full(10,-5.1),'NEGATIVE_THICKNESS')])
def test_fatal_stop_preserves_failed_last_and_best_candidates(tmp_path,bad,reason):
    model=FakeModel();p1=np.full(10,.2);p2=np.full(10,.5);path=tmp_path/'run';continued=[]
    def optimizer(fun,p,**kw):
        fun(p1);fun(p2);fun(bad);continued.append(True)
        return SimpleNamespace(x=p,success=True,message='must not return')
    with pytest.raises(ShapeSafetyError) as caught:run('adjoint',output_dir=path,model_factory=lambda:model,optimizer=optimizer)
    assert caught.value.details['reason']==reason and not continued and len(model.solves)==2
    result=json.loads((path/'failure.json').read_text())
    assert result['failed_candidate']['p_mm']==bad.tolist() and result['last_valid']['p_mm']==p2.tolist() and result['best_valid']['p_mm']==p1.tolist()
    for name,p in [('failed_candidate',bad),('last_valid',p2),('best_valid',p1)]:
        d=np.genfromtxt(path/(name+'_profile.csv'),delimiter=',',names=True);np.testing.assert_array_equal(d['front_z_mm'],model.M49@p)
    assert result['status']=='FAILED' and not (path/'result.json').exists()

@pytest.mark.parametrize('route',['objective','jac','thickness_fun','thickness_jac','gradient_fun','gradient_jac','callback'])
def test_every_optimizer_callback_fails_closed(tmp_path,route):
    model=FakeModel();bad=np.full(10,-5.)
    def optimizer(fun,p,**kw):
        fun(p)
        actions={'objective':fun,'jac':kw['jac'],'thickness_fun':kw['constraints'][0]['fun'],'thickness_jac':kw['constraints'][0]['jac'],'gradient_fun':kw['constraints'][1]['fun'],'gradient_jac':kw['constraints'][1]['jac'],'callback':kw['callback']}
        actions[route](bad);pytest.fail('Returned a penalty or continued after invalid candidate')
    with pytest.raises(ShapeSafetyError):run('adjoint',output_dir=tmp_path/'run',model_factory=lambda:model,optimizer=optimizer)
    assert len(model.solves)==1

def test_fd_probe_failure_stops_without_restore_or_next_probe(tmp_path):
    model=FakeModel();p=np.zeros(10);p[0]=-4.9975
    def optimizer(fun,initial,**kw):fun(p);kw['jac'](p);pytest.fail('FD continued')
    path=tmp_path/'run'
    with pytest.raises(ShapeSafetyError):run('fd',output_dir=path,model_factory=lambda:model,optimizer=optimizer)
    result=json.loads((path/'failure.json').read_text());assert result['failed_candidate']['phase']=='fd_minus_0'
    assert len(model.solves)==2 and result['last_valid']['phase']=='fd_plus_0'

def test_swallowed_callback_exception_cannot_become_success(tmp_path):
    model=FakeModel();path=tmp_path/'run'
    def optimizer(fun,p,**kw):
        fun(p)
        try:fun(np.full(10,-5.))
        except ShapeSafetyError:pass
        return SimpleNamespace(x=p,success=True,message='falsely recovered')
    with pytest.raises(ShapeSafetyError):run('adjoint',output_dir=path,model_factory=lambda:model,optimizer=optimizer)
    assert json.loads((path/'status.json').read_text())['status']=='FAILED' and not (path/'result.json').exists()

def test_solver_exception_identity_is_preserved_and_saved(tmp_path):
    model=FakeModel();error=RuntimeError('sentinel nonlinear failure')
    def failing(p):raise error
    model.solve=failing
    def optimizer(fun,p,**kw):fun(p)
    with pytest.raises(RuntimeError) as caught:run('adjoint',output_dir=tmp_path/'run',model_factory=lambda:model,optimizer=optimizer)
    assert caught.value is error
    result=json.loads((tmp_path/'run/failure.json').read_text());assert result['error_type']=='RuntimeError' and result['last_valid'] is None

def test_positive_tiny_candidate_is_not_a_zero_or_clipped_by_lifecycle(tmp_path):
    model=FakeModel();p=np.full(10,-5+1e-10)
    def optimizer(fun,initial,**kw):fun(p);return SimpleNamespace(x=p,success=True,message='synthetic success')
    out=run('adjoint',output_dir=tmp_path/'run',model_factory=lambda:model,optimizer=optimizer)
    assert out['optimizer_success'] and out['p_mm']==p.tolist()
    np.testing.assert_array_equal(model.solves[0],p)
    assert coefficient_thickness(p,model.M49,model.u49)['thickness_classification']=='positive'

def test_existing_output_is_not_overwritten(tmp_path):
    folder=tmp_path/'run';folder.mkdir();sentinel=folder/'sentinel';sentinel.write_text('keep')
    with pytest.raises(FileExistsError):run('adjoint',output_dir=folder,model_factory=FakeModel)
    assert sentinel.read_text()=='keep' and list(folder.iterdir())==[sentinel]

def test_real_slsqp_wiring_with_positive_synthetic_objective(tmp_path):
    # Exercise scipy's real constraint/Jacobian callbacks without a PDE solve.
    out=run('adjoint',maxiter=2,output_dir=tmp_path/'run',model_factory=FakeModel)
    assert out['optimizer_success'] and out['final']['min_thickness_mm']==5.
    assert json.loads((tmp_path/'run/status.json').read_text())['status']=='SUCCEEDED'

def test_zero_rejected_before_independent_remesh(tmp_path,monkeypatch):
    model=FakeModel();model.det_basis=np.zeros((1,10))
    def forbidden(*args,**kwargs):pytest.fail('Remesh must not be generated')
    monkeypatch.setattr(a,'geometry',forbidden)
    with pytest.raises(ShapeSafetyError):remesh_supported(model,np.full(10,-5.),name='must_not_be_created')
    assert not (a.BASE/'inputs/must_not_be_created').exists()

def test_best_valid_and_best_feasible_are_not_conflated(tmp_path):
    model=FakeModel();original=model.solve
    def solve(p):
        met=original(p);met['gradient_T_m']=1. if np.all(p==0) else -1.;return met
    model.solve=solve
    def optimizer(fun,p,**kw):fun(np.full(10,.2));fun(np.zeros(10));fun(np.full(10,-5.))
    with pytest.raises(ShapeSafetyError):run('adjoint',output_dir=tmp_path/'run',model_factory=lambda:model,optimizer=optimizer)
    out=json.loads((tmp_path/'run/failure.json').read_text())
    assert out['best_valid']['p_mm']==[0.]*10 and not out['best_valid']['physical_constraints_satisfied']
    assert out['best_feasible']['p_mm']==[.2]*10 and out['best_feasible']['physical_constraints_satisfied']

def test_uncaught_failure_has_nonzero_process_exit(tmp_path):
    target=tmp_path/'child_run'
    code='import numpy as np; from optimize_small import run; run("adjoint",initial_p=np.full(10,-5.),output_dir='+repr(str(target))+')'
    result=subprocess.run([sys.executable,'-c',code],cwd=a.BASE,capture_output=True,text=True,timeout=30)
    assert result.returncode!=0 and 'ShapeSafetyError' in result.stderr
    assert json.loads((target/'status.json').read_text())['status']=='FAILED'
