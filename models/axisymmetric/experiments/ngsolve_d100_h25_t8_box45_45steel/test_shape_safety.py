import numpy as np
import pytest
from shape_adjoint import Model
from shape_safety import inspect_shape,ShapeSafetyError,clearance_mm

@pytest.fixture(scope='module')
def model():return Model()

def test_valid_shapes_and_exact_clearance(model):
    p=np.zeros(10);s=inspect_shape(p,model.M49,model.u49,model.det_basis);assert s['action']=='solve' and s['clearance_mm']==23.5
    r=np.array([0.,2.,5.,40.]);z=np.array([0.,.4,-.3,0.]);rr=np.linspace(0,5,100001);dense=np.min(25-1.5*np.sqrt(1-(rr/5)**2)-np.interp(rr,r,z))
    assert abs(clearance_mm(r,z)-dense)<1e-7

@pytest.mark.parametrize('p,reason',[(np.full(10,-5.),'ZERO_THICKNESS_TOPOLOGY_UNSUPPORTED'),(np.full(10,-5.1),'NEGATIVE_THICKNESS'),(np.full(10,25.),'ROI_CONTACT_OR_INTERSECTION'),(np.full(10,22.),'ROI_REFINEMENT_BOX_INTERSECTION_UNSUPPORTED'),(np.full(10,np.nan),'NONFINITE_OR_WRONG_PARAMETER_SHAPE'),(np.zeros(9),'NONFINITE_OR_WRONG_PARAMETER_SHAPE')])
def test_rejections_are_safe_before_state_mutation(model,p,reason):
    before=model.disp.vec.FV().NumPy().copy();u=model.g.vec.FV().NumPy().copy()
    with pytest.raises(ShapeSafetyError) as err:model.solve(p)
    assert err.value.details['reason']==reason
    assert np.array_equal(before,model.disp.vec.FV().NumPy()) and np.array_equal(u,model.g.vec.FV().NumPy())

def test_large_shape_requires_remesh_without_changing_physical_bounds(model):
    p=np.full(10,13.);s=inspect_shape(p,model.M49,model.u49,model.det_basis)
    assert s['physical_feasible'] and s['action']=='remesh' and s['min_det']<0
    with pytest.raises(ShapeSafetyError):model.solve(p)
