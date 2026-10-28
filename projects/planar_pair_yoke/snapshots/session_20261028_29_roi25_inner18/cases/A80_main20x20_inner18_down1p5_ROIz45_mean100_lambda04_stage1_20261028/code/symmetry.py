import json
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
def pairs():return json.loads((ROOT/'config/case.json').read_text())['symmetry']['pairs']
def expansion_matrix():
 e=np.zeros((36,18))
 for j,p in enumerate(pairs()):
  l,r=p['left_index_0based'],p['right_index_0based'];e[l,j]=e[r,j]=1;e[18+l,9+j]=-1;e[18+r,9+j]=1
 return e
def expand(q):
 q=np.asarray(q);assert q.shape==(18,) and np.all(np.isfinite(q));return expansion_matrix()@q
def magnetization_record(q):
 q=np.asarray(q);v=expand(q)
 return {'angles_deg':np.rad2deg(np.arctan2(v[18:],v[:18])).tolist(),'strengths':np.hypot(v[:18],v[18:]).tolist(),'full_components_xz':v.tolist(),'pair_angles_deg':np.rad2deg(np.arctan2(q[9:],q[:9])).tolist(),'pair_strengths':np.hypot(q[:9],q[9:]).tolist()}

def measure_field_symmetry(engine,z0):
    # All these samples are in central air. No field symmetrization is applied.
    x,z=np.meshgrid(np.array([.1,.5,1.,2.5,5.]),np.array([z0-1,z0-.2,z0,z0+.2,z0+1]))
    plus=engine.locations.evaluate(engine.b,engine.mesh,(x,z),engine.revision,.001)
    minus=engine.locations.evaluate(engine.b,engine.mesh,(-x,z),engine.revision,.001)
    even=plus[...,0]-minus[...,0];odd=plus[...,1]+minus[...,1]
    magdiff=np.linalg.norm(plus,axis=-1)-np.linalg.norm(minus,axis=-1)
    center=np.asarray(engine.b(engine.mesh(0,z0*.001)))
    return dict(samples_per_side=int(x.size),x_positive_mm=x.tolist(),z_mm=z.tolist(),
                max_abs_Bx_even_defect_T=float(np.max(abs(even))),max_abs_Bz_odd_defect_T=float(np.max(abs(odd))),
                max_abs_norm_even_defect_T=float(np.max(abs(magdiff))),center_Bz_T=float(center[1]),
                FEM_field_averaged=False,half_domain_FEM=False,
                interpretation='Symmetric geometry/material/source; unstructured mesh may not be mirrored. These are raw full-domain discretization defects.')
