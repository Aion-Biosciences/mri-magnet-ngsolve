import numpy as np,json,time
import axisym as a
from shape_adjoint import Model
from shape_safety import inspect_shape,remesh_supported
out=a.BASE/'adjoint';m=Model();ts=time.perf_counter();p=np.full(10,13.);remeshed=remesh_supported(m,p)
cases=[]
for label,q in [('flat',np.zeros(10)),('zero_thickness',np.full(10,-5.)),('negative_thickness',np.full(10,-5.1)),('large13',p),('box_intersection22',np.full(10,22.)),('ROI_contact25',np.full(10,25.)),('nonfinite',np.full(10,np.nan))]:cases.append({'case':label,**inspect_shape(q,m.M49,m.u49,m.det_basis)})
(out/'shape_safety_verification.json').write_text(json.dumps({'cases':cases,'large_positive_shape_remesh':remeshed,'wall_s':time.perf_counter()-ts,'scope':'A few explicit tests, not certification of all large shapes. Zero thickness rejected as unsupported topology although physical minimum remains0. Mesh quality floor.2 is a numerical guard, not a new physical thickness constraint.'},indent=2));print('Safety remesh complete',flush=True)
