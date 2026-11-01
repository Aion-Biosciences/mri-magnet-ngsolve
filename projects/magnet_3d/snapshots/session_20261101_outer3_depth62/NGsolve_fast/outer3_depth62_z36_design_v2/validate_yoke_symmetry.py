"""Exact boundary triangle mirror regression; no meshing or field solves."""
import json,sys
from pathlib import Path
from collections import Counter
import numpy as np
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer3_depth62_z36_20261101_v2'
sys.path.insert(0,str(R/'code'))
from design3d import connection_tetrahedra,yoke_polygon,LO,HI

def error(v,tt):
 faces=Counter(tuple(sorted((t[i],t[j],t[k]))) for t in tt for i,j,k in ((0,1,2),(0,1,3),(0,2,3),(1,2,3)))
 triangles=np.array([v[list(f)] for f,n in faces.items() if n==1])
 weights=np.array([[1/3]*3,[.6,.2,.2],[.2,.6,.2],[.2,.2,.6]])
 samples=(np.einsum('pj,tjk->tpk',weights,triangles).reshape(-1,3))*np.array([-1,1,1])
 best=np.full(len(samples),np.inf)
 for b in triangles:
  N=np.cross(b[1]-b[0],b[2]-b[0]);N/=np.linalg.norm(N)
  signed=(samples-b[0])@N;points=samples-signed[:,None]*N
  bary=np.linalg.lstsq((b[1:]-b[0]).T,(points-b[0]).T,rcond=None)[0].T
  inside=(bary.min(axis=1)>=-1e-9)&(bary.sum(axis=1)<=1+1e-9)
  best[inside]=np.minimum(best[inside],abs(signed[inside]))
 return float(best.max())

rows=[]
cases=[(LO,LO),(LO,HI),(HI,LO),(HI,HI),(.33356,.19065),(.2,.202)]
selected=R/'results/selected_candidate.json'
if selected.exists():
 angles=json.loads(selected.read_text())['angles_rad'][27:];cases.extend(zip(angles[:-1],angles[1:]))
for a,b in cases:
 p=dict(y_mm=-11.,vertices_mm=yoke_polygon(a).tolist());q=dict(y_mm=-10.,vertices_mm=yoke_polygon(b).tolist())
 v,tt=connection_tetrahedra(p,q);e=error(v,tt);assert e<1e-10,(a,b,e)
 rows.append(dict(angles_rad=[a,b],maximum_mirrored_boundary_distance_mm=e))
 # Every oriented tetrahedron remains consistent with the equal-angle initial map.
 v0,t0=connection_tetrahedra(dict(y_mm=-11.,vertices_mm=yoke_polygon(.23374).tolist()),dict(y_mm=-10.,vertices_mm=yoke_polygon(.23374).tolist()))
 d=np.linalg.det(v[tt][:,1:]-v[tt][:,:1]);d0=np.linalg.det(v0[t0][:,1:]-v0[t0][:,:1]);assert min(d/d0)>0
old=[]
for i in range(6):
 u,w,z=sorted((0,i+1,(i+1)%6+1));old.extend(((u,w,z,z+7),(u,w,w+7,z+7),(u,u+7,w+7,z+7)))
rv,unused=connection_tetrahedra(dict(y_mm=-11.,vertices_mm=yoke_polygon(.2).tolist()),dict(y_mm=-10.,vertices_mm=yoke_polygon(.202).tolist()))
regression_error=error(rv,np.array(old));assert regression_error>1e-5
out=dict(passed=True,cases=rows,original_diagonal_regression_detected=True,original_diagonal_error_mm=regression_error,
 final_candidate_included=selected.exists(),
 full_yoke_symmetry='Constant profiles are symmetric; both connecting gaps use this tested symmetric boundary construction.',new_field_solves=0)
(R/'validation/yoke_symmetry.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out))
