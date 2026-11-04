"""Coupled20x20 main magnets / recessed yoke; all dimensions in mm."""
import copy,math
import numpy as np
from case_spec import layout,signed_area,gap_records,physical as inner_physical,reduced as inner_reduced
YOKE_THICKNESS_MM=15.
CONTINUOUS_BOTTOM_MM=3.
SLIT_FLOOR_Z_MM=-(YOKE_THICKNESS_MM-CONTINUOUS_BOTTOM_MM)
LO=math.radians(7.);HI=math.asin((YOKE_THICKNESS_MM-CONTINUOUS_BOTTOM_MM)/20.)
def physical(x,c):return np.asarray(inner_physical(x[:9],c))
def reduced(g,c):return np.asarray(inner_reduced(g,c))
def derive(c,alpha_deg,angles_deg,check=True):
 c=copy.deepcopy(c);g=c['geometry_mm'];a=math.radians(float(alpha_deg));W=g['main_width_mm'];H=g['main_height_mm'];t=g['yoke_thickness_mm'];half=g['yoke_width_mm']/2
 assert W==20 and H==20 and t==YOKE_THICKNESS_MM and half==40
 co,si=math.cos(a),math.sin(a);xi=half-W*co
 left=[[-half,-W*si],[-xi,0],[-xi-H*si,H*co],[-half-H*si,-W*si+H*co]]
 right=[[-x,z] for x,z in left[::-1]]
 steel=[[-half,-t],[half,-t],[half,-W*si],[xi,0],[-xi,0],[-half,-W*si]]
 g.update(main_left_polygon=left,main_right_polygon=right,steel_polygon=steel,steel_total_area_mm2=signed_area(steel),main_rotation_deg=[alpha_deg,-alpha_deg],main_rotation_pivots_mm=[[-half,-W*si],[half,-W*si]])
 c['magnet'].update(main_left_direction_xz=[-si,co],main_right_direction_xz=[-si,-co],main_magnetization_angles_deg=[90+alpha_deg,270-alpha_deg])
 c['outer_angle']['actual_deg']=alpha_deg;c['angles']['initial_deg_left_to_right']=list(angles_deg)
 c['geometry_guard']={'outer_remaining_thickness_mm':t-W*si,'whole_width_mm':2*half+2*H*si,'width_is_recorded_not_constrained':True,'minimum_noncontact_gap_mm':.5}
 if check:
  assert LO-1e-12<=a<=HI+1e-12
  assert c['geometry_guard']['outer_remaining_thickness_mm']>=3-1e-12
  plan=layout(c,angles_deg);assert plan['minimum_inner_clearance_mm']>=.5-1e-8
 return c
def constraints(c,x):
 a=physical(x,c);q=derive(c,math.degrees(x[-1]),np.rad2deg(a),False)
 return np.array([g['distance_mm']-.5 for g in gap_records(q,np.rad2deg(a))])
def constraint_jac(c,x):
 h=1e-6;e=np.eye(len(x))
 return np.column_stack([(constraints(c,x+e[i]*h)-constraints(c,x-e[i]*h))/(2*h) for i in range(len(x))])
