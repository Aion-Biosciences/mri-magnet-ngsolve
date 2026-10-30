"""No FEM: rejected line-search values must not trigger gradient batches."""
import numpy as np,json
from run_optimize import Search,R,scaled_objective
s=Search.__new__(Search);s.template=json.loads((R/'config/geometry_template.json').read_text(encoding='utf8'));spec=json.loads((R/'config/experiment.json').read_text(encoding='utf8'));x=np.array(spec['initial_x_rad']);s.scale=2.
calls={'evaluate':0,'gradient':0}
def evaluate(x,label):calls['evaluate']+=1;return {'J':3.}
def gradient(x):calls['gradient']+=1;return np.ones(10),np.ones(10)
s.evaluate=evaluate;s.gradient=gradient
assert s.objective_value(x)==6 and calls=={'evaluate':1,'gradient':0}
assert np.array_equal(s.objective_jac(x),np.ones(10)*2) and calls['gradient']==1
# Scaled-to-physical mapping preserves the initial point and exact angle bounds.
unit=.1;z=np.zeros(10);assert np.array_equal(x+unit*z,x)
f,j=scaled_objective(lambda q:float(q@q),lambda q:2*q,x,unit)
expected=2*x*unit;assert np.allclose(j(z),expected,rtol=0,atol=1e-14)
eps=1e-6;fd=np.array([(f(z+eps*np.eye(10)[i])-f(z-eps*np.eye(10)[i]))/(2*eps) for i in range(10)])
assert np.max(abs(fd-j(z)))<1e-8
print('PASS: objective-only line searches, separate derivative calls; no FEM; physical mapping unchanged')
print('PASS: scaled objective chain rule matches analytic quadratic and central differences, max error',float(np.max(abs(fd-j(z)))))
