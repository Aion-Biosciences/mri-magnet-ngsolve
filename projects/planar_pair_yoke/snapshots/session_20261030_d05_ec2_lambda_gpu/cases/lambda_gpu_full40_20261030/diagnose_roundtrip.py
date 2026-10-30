"""Read-only saved-field roundtrip check, no nonlinear solve."""
import json,pathlib,sys
import numpy as np
F=pathlib.Path(__file__).resolve().parent;N=F.parent/'project/runs/lambda_gpu_full40_20261030';sys.path.insert(0,str(N/'code'))
import ngsolve as ng
from forward3d import field,evaluate,rings
from material_inverse import InverseSteel
from roi_objective import analyze
v=json.loads((N/'results/final_validation.json').read_text());ref=v['reference'];S=pathlib.Path(ref['source_folder']);D=S/'runs/state';cfg=json.loads((S/'config/case3d.json').read_text());r=json.loads((D/'result.json').read_text());a=np.load(D/'ROI.npz');p,w=rings(z=35.)
ng.SetNumThreads(8)
with ng.TaskManager():
 mesh=ng.Mesh(str(D/'mesh.vol'));fes=ng.H1(mesh,order=r['order'],dirichlet='outer');phi=ng.GridFunction(fes);phi.Load(str(D/'potential.sol'));B=field(mesh,phi,cfg,InverseSteel());re=evaluate(B,mesh,a['points_mm'])
saved=analyze(a['B_T'],a['weights'],a['points_mm']);again=analyze(re,a['weights'],a['points_mm'])
out=dict(point_max_difference_mm=float(np.max(abs(p-a['points_mm']))),weight_max_difference=float(np.max(abs(w-a['weights']))),field_roundtrip_max_component_difference_T=float(np.max(abs(re-a['B_T']))),metrics_roundtrip_difference={k:again[k]-saved[k] for k in ['mean_mT','residual_RMS_ppm','total_RMS_ppm','weighted_RMS_ppm','gz_T_m']},saved_metrics_minus_reference={k:saved[k]-ref[k] for k in ['mean_mT','residual_RMS_ppm','total_RMS_ppm','weighted_RMS_ppm']},nonlinear_solve_performed=False)
(F/'postprocess_roundtrip_diagnosis.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
