"""Read saved tetrahedral geometry only; no matrix assembly or field solve."""
import json
from pathlib import Path
from collections import Counter
import numpy as np
import ngsolve as ng
ng.SetNumThreads(1)
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z36_a100_20261103_v2'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
result=read(R/'results/optimization_result.json')
failed=result['termination'].get('failed_candidate')
if not failed:raise SystemExit('No failed candidate to diagnose')
selected=Path(result['selected']['source_folder']).name
def inspect(name):
 p=R/'evaluations'/name/'results/field/mesh.vol'
 mesh=ng.Mesh(str(p));elements=list(mesh.Elements(ng.VOL))
 xyz=np.asarray([v.point for v in mesh.vertices],dtype=float)
 ids=np.asarray([[v.nr for v in e.vertices] for e in elements],dtype=int)
 assert ids.shape[1]==4
 pts=xyz[ids];j=np.stack([pts[:,k]-pts[:,0] for k in (1,2,3)],axis=2)
 volume=np.abs(np.linalg.det(j))/6
 sv=np.linalg.svd(j,compute_uv=False);jac_condition=sv[:,0]/sv[:,-1]
 edges=np.stack([np.linalg.norm(pts[:,a]-pts[:,b],axis=1) for a,b in ((0,1),(0,2),(0,3),(1,2),(1,3),(2,3))],axis=1)
 areas=np.stack([np.linalg.norm(np.cross(pts[:,b]-pts[:,a],pts[:,c]-pts[:,a]),axis=1)/2 for a,b,c in ((0,1,2),(0,1,3),(0,2,3),(1,2,3))],axis=1)
 height=3*volume/areas.max(axis=1)
 ratio=height/edges.max(axis=1)
 mean_ratio=12*(3*volume)**(2/3)/(edges**2).sum(axis=1)
 worst=np.argsort(ratio)[:10]
 def row(i):return dict(element_index_zero_based=int(i),material=elements[i].mat,center_mm=(pts[i].mean(axis=0)*1000).tolist(),min_altitude_mm=float(height[i]*1000),longest_edge_mm=float(edges[i].max()*1000),altitude_to_edge=float(ratio[i]),mean_ratio_quality=float(mean_ratio[i]),Jacobian_singular_condition=float(jac_condition[i]),volume_mm3=float(volume[i]*1e9))
 return dict(source=p.relative_to(P).as_posix(),elements=len(elements),vertices=mesh.nv,min_altitude_mm=float(height.min()*1000),min_altitude_to_edge=float(ratio.min()),max_Jacobian_singular_condition=float(jac_condition.max()),mean_ratio_percentiles={str(x):float(np.percentile(mean_ratio,x)) for x in (0,1,5,50)},nonpositive_absolute_volumes=int((volume<=0).sum()),low_mean_ratio_below_0p01_materials=dict(Counter(elements[i].mat for i in np.flatnonzero(mean_ratio<.01))),worst_by_altitude_to_edge=[row(i) for i in worst])
out=dict(selected=inspect(selected),failed=inspect(failed),new_field_solves=0,matrix_assembly=False,conclusion='Geometric diagnostics only. Slender elements can affect conditioning, but these metrics do not prove the root cause of the observed CG convergence failure. No solver tolerance or geometry changed.')
(R/'validation/failed_mesh_geometry_diagnostic.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps({k:{q:v[q] for q in ('elements','min_altitude_mm','min_altitude_to_edge','max_Jacobian_singular_condition')} for k,v in out.items() if k in ('selected','failed')}))
