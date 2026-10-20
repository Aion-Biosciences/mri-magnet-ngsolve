import json
from types import SimpleNamespace
import numpy as np
import pytest
import axisym as a
from shape_adjoint import face_map
from shape_safety import ShapeSafetyError
from radial_regularization import RadialThicknessVariance,RegularizedModel
from optimize_small import run
from run_regularized import weights
from test_optimization_stop import Vector

def exact_gauss(r,t):
    alpha=(1+np.array([-1.,1.])/np.sqrt(3))/2
    values=t[:-1,None]*(1-alpha)+t[1:,None]*alpha
    ww=np.diff(r)[:,None]/(2*r[-1]);mean=np.sum(ww*values)
    return float(np.sum(ww*(values-mean)**2)),float(mean)

@pytest.mark.parametrize('phase',['10','30'])
def test_exact_integral_and_all_ten_gradient_components(phase):
    u,M=face_map();r=50*u;reg=RadialThicknessVariance(r,M,-8)
    p=np.array(json.loads((a.BASE/'baseline/selected_candidate.json').read_text())['p_mm'])
    info,g=reg.evaluate(p);v,mean=exact_gauss(r,M@p+8)
    assert info['J_t']==pytest.approx(v,abs=1e-12)
    assert info['thickness_mean_mm']==pytest.approx(mean,abs=1e-12)
    lam=weights()[phase]
    for eps in [1e-3,1e-4,1e-5]:
        fd=[]
        for j in range(10):
            plus=exact_gauss(r,M@(p+eps*np.eye(10)[j])+8)[0]
            minus=exact_gauss(r,M@(p-eps*np.eye(10)[j])+8)[0]
            fd.append(lam*(plus-minus)/(2*eps))
        np.testing.assert_allclose(fd,lam*g,atol=2e-11,rtol=1e-7)

def test_mean_shift_unpenalized_and_units():
    r=np.array([0.,.7,2.1,5.]);M=np.zeros((4,10));M[:,0]=1;M[:,1]=r
    reg=RadialThicknessVariance(r,M,0);p=np.zeros(10);p[:2]=[2,3]
    info,g=reg.evaluate(p);assert info['thickness_mean_mm']==pytest.approx(9.5)
    assert info['J_t']==pytest.approx(18.75);assert abs(g[0])<1e-13
    p[0]+=7;assert reg.evaluate(p)[0]['J_t']==pytest.approx(18.75)
    vv,_=exact_gauss(r*.001,(M@p)*.001);assert vv*1e6==pytest.approx(18.75)

class SmallMagnetic:
    def __init__(self):
        self.u49,self.M49=face_map();self.radius_mm=50.;self.H_mm=25.;self.initial_thickness_mm=8.;self.back_z_mm=-8.
        self.h=1;self.order=3;self.L=4.8;self.tol=1e-11;self.setup_s=0.;self.g=SimpleNamespace(vec=Vector());self.solves=[]
    def solve(self,p,**kw):
        self.p=np.asarray(p).copy();self.solves.append(self.p.copy());self.g.vec.values[:]=p
        self.metrics={'J':float(.01+.01*np.sum((self.p-.3)**2)),'center_T':.05,'gradient_T_m':-1.,'solve_s':0.}
        self.metrics['rms_ppm']=100*np.sqrt(self.metrics['J']);return self.metrics.copy()
    def adjoints(self):return {'J':(.02*(self.p-.3)).tolist(),'center_T':[0.]*10,'gradient_T_m':[0.]*10},{}

def test_adapter_does_not_contaminate_magnetic_metrics_or_center_normalization():
    base=SmallMagnetic();m=RegularizedModel(base,weights()['30']);p=np.linspace(-2,2,10)
    result=m.solve(p);gb=.02*(p-.3);g,_=m.adjoints();_,gt=m.regularizer.evaluate(p)
    assert base.metrics['J']==result['J_B'] and result['J']>base.metrics['J']
    assert result['rms_ppm']==100*np.sqrt(result['J_B'])
    np.testing.assert_allclose(g['J'],gb+m.weight*gt)
    assert g['gradient_T_m']==[0.]*10
    old=m.weight;m.solve(np.zeros(10));assert m.weight==old

def test_below_100ppm_does_not_short_circuit_total_objective_convergence(tmp_path):
    base=SmallMagnetic();model=RegularizedModel(base,weights()['10'])
    initial=np.zeros(10);first=model.solve(initial)
    assert first['rms_ppm']<100
    result=run('adjoint',maxiter=120,initial_p=initial,output_dir=tmp_path/'run',model_factory=lambda:model,
               trust_box=(-4.5,4.5),radius_mm=50,H_mm=25,initial_thickness_mm=8)
    assert result['optimizer_success'] and len(result['history'])>1
    assert result['final']['J']<first['J']-1e-5
    assert np.linalg.norm(np.asarray(result['p_mm'])-initial)>.01
    assert all(c['rms_ppm']<100 for c in result['calls'])
    assert all(c['J']==pytest.approx(c['J_B']+model.weight*c['J_t']) for c in result['calls'])
    best=json.loads((tmp_path/'run/best_feasible.json').read_text())
    assert best['metrics']['J']==min(c['J'] for c in result['calls'])

@pytest.mark.parametrize('bad',[-8.,-8.1])
@pytest.mark.parametrize('route',['objective','jac','thickness_fun','thickness_jac','gradient_fun','gradient_jac','callback'])
def test_regularized_invalid_thickness_is_fatal_every_callback(tmp_path,bad,route):
    model=RegularizedModel(SmallMagnetic(),weights()['10'])
    def optimizer(fun,p,**kw):
        fun(p)
        routes={'objective':fun,'jac':kw['jac'],'thickness_fun':kw['constraints'][0]['fun'],
                'thickness_jac':kw['constraints'][0]['jac'],'gradient_fun':kw['constraints'][1]['fun'],
                'gradient_jac':kw['constraints'][1]['jac'],'callback':kw['callback']}
        routes[route](np.full(10,bad));pytest.fail('Invalid thickness returned normally')
    with pytest.raises(ShapeSafetyError):
        run('adjoint',output_dir=tmp_path/'run',model_factory=lambda:model,optimizer=optimizer,trust_box=(-4.5,4.5),radius_mm=50,H_mm=25,initial_thickness_mm=8)
    saved=json.loads((tmp_path/'run/failure.json').read_text());assert saved['status']=='FAILED'
    assert len(model.base.solves)==1 and not (tmp_path/'run/result.json').exists()

def test_fixed_outer_thickness_and_no_area_weight():
    u,M=face_map();reg=RadialThicknessVariance(50*u,M,-8)
    np.testing.assert_array_equal(M[-1],np.zeros(10))
    np.testing.assert_allclose(reg.q[1:-1],np.full(47,1/48),atol=1e-15)
    assert reg.q[0]==pytest.approx(1/96) and reg.q[-1]==pytest.approx(1/96)
    assert reg.evaluate(np.full(10,4.5))[0]['outer_thickness_mm']==8
