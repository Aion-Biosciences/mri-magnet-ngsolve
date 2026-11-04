"""Locate saved failed coarse DOFs on the saved mesh; no assembly or field solve."""
import json,sys,time
from pathlib import Path
import numpy as np
import ngsolve as ng
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z40_a100_20261103_v1'
ng.SetNumThreads(1)
read=lambda p:json.loads(p.read_text())
diag=read(R/'validation/failure_diagnosis.json')['records'][0]
failed=R/'evaluations'/read(R/'results/optimization_result.json')['termination']['failed_candidate']
mesh=ng.Mesh(str(failed/'results/field/mesh.vol'));fes=ng.H1(mesh,order=4,dirichlet='outer')
assert fes.ndof==read(R/diag['metadata'])['full_n'],'Saved coarse indices must match the original finite-element numbering'
targets={int(v[k]) for v in diag['worst_entries'] for k in ('full_row','full_col')}
coordinates=np.array([v.point for v in mesh.vertices]);entities={}
for v in mesh.vertices:
 for d in fes.GetDofNrs(ng.NodeId(ng.VERTEX,v.nr)):
  if d in targets:entities[d]=dict(kind='vertex',nr=v.nr,vertex_ids=[v.nr],center_mm=(coordinates[v.nr]*1000).tolist())
for e in mesh.edges:
 for d in fes.GetDofNrs(ng.NodeId(ng.EDGE,e.nr)):
  if d in targets:
   ids=[v.nr for v in e.vertices]
   entities[d]=dict(kind='edge',nr=e.nr,vertex_ids=ids,center_mm=(coordinates[ids].mean(0)*1000).tolist())
for f in mesh.faces:
 for d in fes.GetDofNrs(ng.NodeId(ng.FACE,f.nr)):
  if d in targets:
   ids=[v.nr for v in f.vertices]
   entities[d]=dict(kind='face',nr=f.nr,vertex_ids=ids,center_mm=(coordinates[ids].mean(0)*1000).tolist())
assert set(entities)==targets,(targets-set(entities))
elements=list(mesh.Elements(ng.VOL));connectivity=np.array([[v.nr for v in el.vertices] for el in elements]);assert connectivity.shape[1]==4
pts=coordinates[connectivity];J=pts[:,1:]-pts[:,:1];vol=np.abs(np.linalg.det(J))/6.
sumedges=sum(np.sum((pts[:,a]-pts[:,b])**2,axis=1) for a in range(4) for b in range(a))
quality=12.*np.power(3.*vol,2./3.)/sumedges
assert np.isfinite(quality).all() and np.all(vol>0)
def element_record(k):
 el=elements[k];p=pts[k]
 return dict(element_nr=el.nr,material=el.mat,vertices_mm=(p*1000).tolist(),volume_mm3=float(vol[k]*1e9),
  normalized_tet_quality=float(quality[k]),edge_jacobian_condition=float(np.linalg.cond(J[k])))
rows=[]
for dof,entity in sorted(entities.items()):
 mask=np.all(np.stack([np.any(connectivity==v,axis=1) for v in entity['vertex_ids']]),axis=0)
 ids=np.flatnonzero(mask);assert len(ids)
 rows.append(dict(dof=dof,**entity,incident_elements=len(ids),incident_materials=sorted(set(elements[k].mat for k in ids)),
  minimum_incident_quality=float(quality[ids].min()),worst_incident_elements=[element_record(int(k)) for k in ids[np.argsort(quality[ids])[:5]]]))
worst=diag['worst_entries'][0];left=entities[worst['full_row']]['vertex_ids'];right=entities[worst['full_col']]['vertex_ids']
ids=np.flatnonzero(np.all(np.stack([np.any(connectivity==v,axis=1) for v in set(left+right)]),axis=0))
result=dict(complete=True,failed_candidate=failed.name,mesh_file=str(failed/'results/field/mesh.vol'),order=4,DOF=fes.ndof,
 coarse_dof_interpretation='Saved full indices are checked against the H1 finite-element space; coarse projection retains this original numbering.',
 entities=rows,worst_pair_common_elements=[element_record(int(k)) for k in ids],
 mesh_quality=dict(elements=len(elements),minimum=float(quality.min()),percentile_01=float(np.percentile(quality,.1)),median=float(np.median(quality)),
  worst_elements=[element_record(int(k)) for k in np.argsort(quality)[:8]]),
 assembly_stage='Newton0,zero potential; GPU element matrices supplied to native BDDC AddElementMatrix/FinalizeLevel; failure in coarse Upload before cuDSS analysis/numerical factorization.',
 limitations='DOF support/material localization does not identify the exact element contribution that caused nonsymmetry after BDDC local elimination. Local pre/post-elimination matrices were not saved. No root cause or repair is certified.',
 root_cause_resolved=False,new_field_solves=0,new_matrix_assemblies=0,new_factorizations=0,NGSolve_threads=1)
(R/'validation/failed_matrix_localization.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(dict(complete=True,dofs=len(rows),worst_pair_materials=sorted(set(q['material'] for q in result['worst_pair_common_elements'])),
 worst_pair_centers_mm=[entities[worst[k]]['center_mm'] for k in ('full_row','full_col')],minimum_mesh_quality=float(quality.min()),new_field_solves=0)))
