import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
import json,time
from pathlib import Path
import numpy as np
import ngsolve as ng
import psutil
from netgen.csg import unit_cube
ROOT=Path(__file__).resolve().parents[1]
psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
ng.SetNumThreads(1)
with ng.TaskManager():
    mesh=ng.Mesh(unit_cube.GenerateMesh(maxh=.5))
    fes=ng.H1(mesh,order=4,dirichlet='.*');u,v=fes.TnT()
    gf=ng.GridFunction(fes);gf.Set(ng.x**3+ng.x*ng.y+ng.z**2)
    a=ng.BilinearForm(fes,symmetric=True);a+=(ng.grad(u)*ng.grad(v))*ng.dx
    pre=ng.Preconditioner(a,'bddc');a.Assemble()
    points=mesh(np.array([.21,.63]),np.array([.27,.52]),np.array([.44,.71]))
    elements=list(mesh.Elements(ng.VOL));pred=[]
    for p in points:
        el=elements[int(p['nr'])];vertices=np.array([mesh[q].point for q in el.vertices])
        J=np.column_stack([vertices[i]-vertices[3] for i in range(3)])
        ds=np.asarray(fes.GetFE(el).CalcDShape(float(p['x']),float(p['y']),float(p['z']))).copy()@np.linalg.inv(J)
        pred.append(gf.vec.FV().NumPy()[np.array(fes.GetDofNrs(el))]@ds)
    exact=np.asarray(ng.grad(gf)(points))
    data={'ndof':fes.ndof,'gradient_mapping_max_error':float(np.max(abs(np.asarray(pred)-exact))),
          'timers':ng.Timers(),'mesh_is_curved':str(getattr(mesh,'is_curve',None))}
    (ROOT/'results/api_probe.json').write_text(json.dumps(data,indent=2,default=str)+'\n')
    print(json.dumps(data,default=str))
    assert data['gradient_mapping_max_error']<1e-12
