import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
import json,hashlib
from pathlib import Path
import numpy as np
import ngsolve as ng
from case_spec import read_case,layout
from solve_initial import B
R=Path(__file__).resolve().parents[1];P=R/'independent_checks/cold/evaluations/final_cold'
result=json.loads((P/'result.json').read_text());assert result['mean_feasible']
cfg=read_case();mesh=ng.Mesh(str(P/'mesh.vol'));fes=ng.H1(mesh,order=cfg['numerics']['order'],dirichlet='outer');g=ng.GridFunction(fes);g.Load(str(P/'solution.sol'));field=B(g)
x=np.linspace(-47,47,801);z=np.linspace(-10,55,601);X,Z=np.meshgrid(x,z);values=np.asarray(field(mesh(X.ravel()*.001,Z.ravel()*.001))).reshape(len(z),len(x),2)
np.savez_compressed(R/'output/field2d_plot.npz',x_mm=x,z_mm=z,B_T=values)
angle=json.loads((R/'results/selected_candidate.json').read_text())['record']['angles_deg']
(R/'output/field2d_summary.json').write_text(json.dumps(dict(metrics=result,case=cfg,layout=layout(cfg,angle),angles_deg=angle,mean_threshold_passed_all=all(json.loads((R/'independent_checks'/label/'evaluations'/('final_'+label)/'result.json').read_text())['mean_feasible'] for label in ['cold','fine','outer'])),indent=2))
print('2D plot arrays saved')
