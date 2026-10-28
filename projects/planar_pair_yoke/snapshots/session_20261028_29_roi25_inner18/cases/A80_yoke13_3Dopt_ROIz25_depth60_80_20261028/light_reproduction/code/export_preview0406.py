"""Read a finalized current-best state; no FEM solve or optimizer mutation."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
from pathlib import Path
import sys,json,datetime,hashlib
import numpy as np
import ngsolve as ng
from forward3d import field,evaluate
from material_inverse import InverseSteel
R=Path(__file__).resolve().parents[1];ng.SetNumThreads(2)
for depth in [60,80]:
 D=R/f'depth{depth}';v=json.loads((D/'results/best.json').read_text());S=Path(v['source_folder']);s=json.loads((S/'runs/state/result.json').read_text())
 assert s['complete'] and s['nonlinear_relative_residual']<1e-12
 c=json.loads((S/'config/case3d.json').read_text());mesh=ng.Mesh(str(S/'runs/state/mesh.vol'));fes=ng.H1(mesh,order=4,dirichlet='outer');phi=ng.GridFunction(fes);phi.Load(str(S/'runs/state/potential.sol'))
 with ng.TaskManager():
  B=field(mesh,phi,c,InverseSteel());x=np.linspace(-47,47,471);z=np.linspace(-16,55,356);X,Z=np.meshgrid(x,z);p=np.c_[X.ravel(),np.zeros(X.size),Z.ravel()];values=evaluate(B,mesh,p).reshape(len(z),len(x),3)
 O=R/f'output/interim0406_depth{depth}';O.mkdir(exist_ok=False)
 with (O/'field.tmp').open('wb') as f:np.savez_compressed(f,x_mm=x,z_mm=z,B_T=values)
 os.replace(O/'field.tmp',O/'field.npz')
 r={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'INTERIM: optimization ongoing, final independent checks pending','config':c,'metrics':v,'nonlinear_residual':s['nonlinear_relative_residual'],'source_field_sha256':hashlib.sha256((S/'runs/state/potential.sol').read_bytes()).hexdigest()}
 (O/'summary.json').write_text(json.dumps(r,indent=2));(R/f'results/interim0406_depth{depth}.json').write_text(json.dumps(r,indent=2));print(json.dumps({'depth':depth,'mean_mT':v['mean_mT'],'weighted_RMS_ppm':v['weighted_RMS_ppm'],'status':r['status']}),flush=True)
