import copy,math
import numpy as np
from case_spec import layout,signed_area
LO=math.radians(7);HI=math.asin(.5)
def physical(x):return np.array([-x[0],-x[1],-x[2],x[2],x[1],x[0]])
def reduced(g):return np.array([g[5]-g[0],g[4]-g[1],g[3]-g[2]])
def derive(c,alpha_deg,angles_deg):
 c=copy.deepcopy(c);g=c['geometry_mm'];a=math.radians(float(alpha_deg));assert LO-1e-12<=a<=HI+1e-12
 co,si=math.cos(a),math.sin(a);xi=40-20*co;t=g['yoke_thickness_mm']
 left=[[-40,-20*si],[-xi,0],[-xi-10*si,10*co],[-40-10*si,-20*si+10*co]]
 right=[[-x,z] for x,z in left[::-1]]
 steel=[[-40,-t],[40,-t],[40,-20*si],[xi,0],[-xi,0],[-40,-20*si]]
 g.update(main_left_polygon=left,main_right_polygon=right,steel_polygon=steel,steel_total_area_mm2=signed_area(steel))
 c['magnet'].update(main_left_direction_xz=[-si,co],main_right_direction_xz=[-si,-co],main_magnetization_angles_deg=[90+alpha_deg,270-alpha_deg])
 g.update(main_rotation_deg=[alpha_deg,-alpha_deg],main_rotation_pivots_mm=[[-40,-20*si],[40,-20*si]])
 c['outer_angle']['actual_deg']=alpha_deg
 c['angles']['initial_deg_left_to_right']=list(angles_deg)
 c['geometry_guard']={'outer_remaining_thickness_mm':t-20*si,'whole_width_mm':80+20*si,'all_rotation_main_inner_gap_lower_bound_mm':(23-20*co)*co+7.527036446661393*si-5/math.sqrt(2),'inner_inner_gap_lower_bound_mm':.6232731377506533}
 assert c['geometry_guard']['outer_remaining_thickness_mm']>=3-1e-12
 assert c['geometry_guard']['whole_width_mm']<=90+1e-12
 assert c['geometry_guard']['all_rotation_main_inner_gap_lower_bound_mm']>=.5-1e-12
 plan=layout(c,angles_deg);assert plan['minimum_inner_clearance_mm']>=.5-1e-8
 return c
