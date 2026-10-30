"""Read-only field/ROI reload diagnosis; no FEM solve and no reference writer."""
import argparse,json,sys
from pathlib import Path
import numpy as np

p=argparse.ArgumentParser();p.add_argument('--folder',required=True);args=p.parse_args()
root=Path(args.folder);sys.path.insert(0,str(root/'code'))
import ngsolve as ng
from adjoint import Observation
from forward3d import field,evaluate
from material_inverse import InverseSteel
from roi_objective import analyze
ng.SetNumThreads(1)
cfg=json.loads((root/'config/case3d.json').read_text());req=json.loads((root/'request.json').read_text())
state=root/'results/field';saved=np.load(state/'ROI.npz');old=json.loads((root/'fit_result.json').read_text())
with ng.TaskManager():
    mesh=ng.Mesh(str(state/'mesh.vol'));fes=ng.H1(mesh,order=req['order'],dirichlet='outer')
    phi=ng.GridFunction(fes);phi.Load(str(state/'potential.sol'))
    obs=Observation(mesh,fes,cfg);values,rhs,B=obs.values_rhs(phi)
    direct=evaluate(field(mesh,phi,cfg,InverseSteel()),mesh,saved['points_mm'])
    delta=np.max(np.abs(B-saved['B_T']),axis=1);bad=np.flatnonzero(delta>1e-12)
    out=dict(saved_J=old['J'],reloaded_J=values['J'],delta_J=values['J']-old['J'],
        delta_mean_T=values['mean_T']-old['mean_mT']*.001,max_saved_B_delta_T=float(delta.max()),
        max_direct_vs_observation_T=float(np.max(abs(direct-B))),changed_sample_count=len(bad),
        changed_samples=[dict(index=int(i),point_mm=saved['points_mm'][i].tolist(),delta_T=float(delta[i]),
                             element=int(obs.mps[i]['nr']),local=[float(obs.mps[i][q]) for q in ('x','y','z')]) for i in bad[:20]],
        mapped_point_dtype=str(obs.mps.dtype))
    # These records contain the current mesh pointer. Only element/local data may be restored.
    copy=obs.mps.copy();copy['nr']=obs.mps['nr'];out['mapped_point_assignment_supported']=bool(np.array_equal(copy['nr'],obs.mps['nr']))
print(json.dumps(out,indent=2))
