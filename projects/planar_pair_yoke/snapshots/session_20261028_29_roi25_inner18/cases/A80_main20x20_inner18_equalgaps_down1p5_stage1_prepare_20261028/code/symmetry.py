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
