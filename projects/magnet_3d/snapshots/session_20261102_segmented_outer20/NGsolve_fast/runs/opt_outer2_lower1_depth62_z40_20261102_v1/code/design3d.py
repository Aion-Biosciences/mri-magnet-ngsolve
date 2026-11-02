"""29 independent angles: inner27, outer front/back shared,outer center.

Physical geometry is the unchanged full30 slit kernel. E maps reduced angles
to full angles; its transpose sums sensitivities of both outer end slabs.
"""
import numpy as np
import design3d_full30 as full
from design3d_full30 import LO,HI,KINDS,GROUP,OUTER_NAMES,OUTER_INTERVALS,slab_geometry,prism_gap,yoke_polygon,yoke_vertex_derivative,outer_weights,connection_vertex_order,connection_tetrahedra,tetra_volume_mm3,yoke_volume_mm3
FULL_TO_REDUCED=np.array(list(range(29))+[27]);E=np.eye(29)[FULL_TO_REDUCED]
def expand(x):
 x=np.asarray(x,float);assert x.shape==(29,) and np.isfinite(x).all()
 return E@x
def parent_angles(template,x,segment):return full.parent_angles(template,expand(x),segment)
def remap(m):
 return {n:{**v,'variable':int(FULL_TO_REDUCED[v['variable']])} for n,v in m.items()}
def geometry(template,x):
 solids,inner,outer=full.geometry(template,expand(x));return solids,remap(inner),remap(outer)
def constraints(template,x):return full.constraints(template,expand(x))
def constraint_jac(template,x):return full.constraint_jac(template,expand(x))@E
def valid(template,x):
 return len(x)==29 and np.isfinite(x).all() and full.valid(template,expand(x))
def yoke_profile_at(x,y):return full.yoke_profile_at(expand(x),y)
def slit_steel_displacement(x,xyz,direction=None,target=None):
 return full.slit_steel_displacement(expand(x),xyz,direction=None if direction is None else expand(direction),target=None if target is None else expand(target))
def build(template,x,mean_floor=.028):
 cfg=full.build(template,expand(x),mean_floor)
 cfg['angles_rad']=np.asarray(x,float).tolist()
 cfg['physical_angles_30_rad']=expand(x).tolist()
 cfg['segment_variables']=remap(cfg['segment_variables']);cfg['outer_variables']=remap(cfg['outer_variables'])
 cfg['angle_reduction']=dict(variables=29,physical_variables=30,full_to_reduced=FULL_TO_REDUCED.tolist(),outer_front_back_shared=True)
 cfg['ROI_definition']='uniform volume ellipsoid15x10x3 at z'+str(template['ROI']['center_xyz_mm'][2])
 return cfg
def stencil(template,x,j,h):
 for scale in (1.,.5,.25,.125,.0625):
  for sign in (1.,-1.):
   y=np.array(x,float);step=h*scale*sign;y[j]+=step
   if valid(template,y):return y,step
 raise RuntimeError('No feasible finite-difference stencil')
