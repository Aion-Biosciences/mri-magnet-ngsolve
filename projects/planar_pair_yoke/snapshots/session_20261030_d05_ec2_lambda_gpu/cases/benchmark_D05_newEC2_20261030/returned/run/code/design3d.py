"""Ten-angle 20x20/18-inner geometry; exact inherited coupled cut construction."""
import json,math
from pathlib import Path
import numpy as np
from outer_geometry import derive,physical,LO,HI,constraints,constraint_jac
from case_spec import layout
ROOT=Path(__file__).resolve().parents[1]
def build(template,x,mean_floor=.028):
 x=np.asarray(x,float);assert x.shape==(10,) and np.isfinite(x).all()
 angles=np.rad2deg(physical(x,template)).tolist()
 c=derive(template,math.degrees(x[-1]),angles,True)
 plan=layout(c,angles);br=4*math.pi*1e-7*c['magnet']['mur']*c['magnet']['Hc_A_m']
 magnets={}
 for n,k in [('mag_left','main_left_direction_xz'),('mag_right','main_right_direction_xz')]:
  a,b=c['magnet'][k];magnets[n]={'Br_xyz_T':[br*a,0.,br*b],'strength':1.}
 for i,a in enumerate(np.radians(angles)):magnets[f'mag_inner_{i}']={'Br_xyz_T':[br*math.cos(a),0.,br*math.sin(a)],'strength':1.}
 assert max(v[1] for p in plan['solids'] for v in p['vertices_mm'])<23.
 return dict(formulation='3D_H1_scalar_potential_full_domain',depth_mm=60.,layout=plan,magnets=magnets,mur=c['magnet']['mur'],steel=c['steel'],ROI=c['ROI'],air_partition_policy='original',mean_floor_T=mean_floor,outer_angle_deg=math.degrees(x[-1]),angles10_rad=x.tolist(),geometry_guard=c['geometry_guard'],ROI_definition='central y0 plane area ellipse15x3mm at z35; not volume ROI')
def valid(template,x):
 return len(x)==10 and LO-1e-12<=x[-1]<=HI+1e-12 and np.min(constraints(template,np.asarray(x)))>=-1e-8
def stencil(template,x,j,h):
 """Choose a feasible one-sided numerical derivative; never solve intersecting geometry."""
 x=np.asarray(x);options=[]
 for sign in [1.,-1.]:
  step=sign*h
  for k in range(13):
   y=x.copy();y[j]+=step
   if valid(template,y):options.append((abs(step),step,y));break
   step*=.5
 if not options:raise ValueError(f'No feasible coordinate stencil for angle{j}')
 _,step,y=max(options,key=lambda a:a[0])
 if abs(step)<math.radians(.0001):raise ValueError(f'Feasible stencil too small for reliable remeshed FD: angle{j}, step{step}')
 return y,step
