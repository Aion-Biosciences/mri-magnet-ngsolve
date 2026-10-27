"""Exact design-space reduction; never average, constrain, or mirror FEM fields."""
from pathlib import Path
from functools import lru_cache
import json
import numpy as np
R=Path(__file__).resolve().parents[1]

@lru_cache(None)
def pairs():
    return json.loads((R/'config/case.json').read_text())['symmetry']['pairs']

@lru_cache(None)
def expansion_matrix():
    e=np.zeros((80,40))
    for j,p in enumerate(pairs()):
        left,right=p['left_index_0based'],p['right_index_0based']
        e[left,j]=e[right,j]=1.
        e[40+left,20+j]=-1.;e[40+right,20+j]=1.
    e.setflags(write=False)
    return e

def expand(reduced):
    q=np.asarray(reduced,dtype=float)
    if q.shape!=(40,) or not np.all(np.isfinite(q)):raise ValueError('40 finite reduced pair components required')
    return expansion_matrix()@q

def magnetization_record(reduced):
    q=np.asarray(reduced);v=expand(q)
    return dict(angles_deg=np.rad2deg(np.arctan2(v[40:],v[:40])).tolist(),strengths=np.hypot(v[:40],v[40:]).tolist(),
                pair_angles_deg=np.rad2deg(np.arctan2(q[20:],q[:20])).tolist(),pair_strengths=np.hypot(q[:20],q[20:]).tolist(),
                full_components_xz=v.tolist(),magnetization_symmetry_exact=True,pair_angle_convention='Right angle; left is its negative modulo360deg')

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
