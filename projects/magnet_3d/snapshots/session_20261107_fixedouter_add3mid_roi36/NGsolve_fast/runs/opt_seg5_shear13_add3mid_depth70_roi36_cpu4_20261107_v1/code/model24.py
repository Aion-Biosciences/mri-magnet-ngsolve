"""82 magnets:60 inner5mm+20 inner3mm+2 fixed outer;24 inner angles."""
from pathlib import Path
import copy,hashlib,json,math
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
SOURCE=json.loads((ROOT/'source/fixed_outer_source.json').read_text())
BR_INNER=1.279843943536132;BR_OUTER=1.210
PIVOT=20.;RADIUS=30.;THICKNESS=10.;DEPTH=70.;BETA=math.asin(THICKNESS/RADIUS)
ALPHA=float(SOURCE['outer_angle_rad'][0]);assert abs(np.rad2deg(ALPHA)-13)<1e-10
INITIAL=np.array(json.loads((ROOT/'config/initial_angles.json').read_text())['q'],float)
BOUNDS=np.array([[-np.pi,np.pi]]*24);OUTERS=['outer_L','outer_R']
INTERVALS=[[-35.,-23.],[-20.5,-8.5],[-6.,6.],[8.5,20.5],[23.,35.]]
SECTIONS=[]
for row,z in enumerate((4.05,11.65,19.25)):
    for col,x in enumerate((8.3,15.9)):
        SECTIONS.append(dict(name=f'r{row}_x{col}',xabs=x+(z-4.05)*np.tan(ALPHA),z=z,side=5.))
SECTIONS += [dict(name='3mm_middle',xabs=3.8,z=11.65,side=3.),dict(name='3mm_top',xabs=4.,z=19.25,side=3.)]
GROUPS=[d['name']+'_'+s for d in SECTIONS for s in ('middle','adjacent','ends')]
def prism(name,poly,interval=(-35.,35.)):
    return dict(name=name,kind='prism',vertices_mm=np.asarray(poly,float).tolist(),y_interval_mm=list(interval))
def build(q=None,roi_z=None):
    q=np.asarray(INITIAL if q is None else q,float)
    if q.shape!=(24,) or not np.isfinite(q).all():raise ValueError('24 finite inner angles required')
    if np.any(q<BOUNDS[:,0]-1e-12) or np.any(q>BOUNDS[:,1]+1e-12):raise ValueError('Outside angle bounds')
    q=np.clip(q,BOUNDS[:,0],BOUNDS[:,1]);magnets={}
    solids=[copy.deepcopy(next(d for d in SOURCE['layout']['solids'] if d['name']=='steel'))]
    for k,g in enumerate(SECTIONS):
        h=g['side']/2;square=np.array([[-h,-h],[h,-h],[h,h],[-h,h]])
        for side,tag in ((-1,'L'),(1,'R')):
            for seg,interval in enumerate(INTERVALS):
                j=3*k+abs(seg-2);theta=float(q[j]);sigma=-side;t=sigma*theta
                c,s=np.cos(t),np.sin(t);rot=np.array([[c,-s],[s,c]])
                n=f"{'inner3' if g['side']==3 else 'inner'}_{g['name']}_{tag}_s{seg}"
                center=[side*g['xabs'],g['z']];d=prism(n,square@rot.T+center,interval)
                d.update(center_xz_mm=center,angle_variable=j,rotation_sign=sigma,actual_angle_rad=t,section_side_mm=g['side'])
                solids.append(d)
                magnets[n]=dict(Br_xyz_T=[-BR_INNER*c,0.,-BR_INNER*s],Br_full_T=BR_INNER,material='N40',fixed=False,
                    group=j,group_name=GROUPS[j],z_sign=sigma,strength=1.,theta_rad=theta,inner_variable=j,rotation_sign=sigma,
                    optimization_kind='shape_and_magnetization')
    for name in OUTERS:
        solids.append(copy.deepcopy(next(d for d in SOURCE['layout']['solids'] if d['name']==name)))
        m=copy.deepcopy(SOURCE['magnets'][name]);m.pop('outer_variable',None)
        m.update(fixed=True,optimization_kind='fixed_shape_position_and_magnetization');magnets[name]=m
    z=36. if roi_z is None else float(roi_z);contract=copy.deepcopy(SOURCE['geometry_contract'])
    for key in ['fixed_inner_centers_x_mm','inner_section_mm','outward_shift_each_side_mm','all_angle_inner_outer_gap_lower_bound_mm','outer_bounds_deg']:
        contract.pop(key,None)
    contract.update(outer_fixed=True,outer_shared_angle=False,outer_angle_deg=np.rad2deg(ALPHA),
        fixed_inner_section_groups=SECTIONS,inner_section_sizes_mm=[5.,3.],all_angle_inner_outer_gap_lower_bound_mm=1.3704351297793784,
        added3_middle_centers_x_mm=[-3.8,3.8],added3_top_centers_x_mm=[-4.,4.],
        added3_middle_placement_reason='x=+/-4 would allow0.397744mm gap; shift new middle magnets0.2mm inward to guarantee0.597744mm',
        initial_direction='All inner shape angles0 and Br -x; outer exactly previous eval_0033',
        shift_each_side_mm=[0.,float(7.6*np.tan(ALPHA)),float(15.2*np.tan(ALPHA))])
    return dict(formulation=SOURCE['formulation'],depth_mm=70.,mur=1.05,Br_full_T=BR_INNER,
        design_variables=q.tolist(),variable_names=['theta_'+g for g in GROUPS],variable_units=['rad']*24,
        angle_rad=q.tolist(),outer_angle_rad=[ALPHA],angle_period_rad=2*np.pi,inner_variable_indices=list(range(24)),
        outer_variable_indices=[],strength_variables=False,physical_magnet_count=82,active_magnet_count=82,magnets=magnets,
        layout=dict(solids=solids),ROI=dict(shape='ellipsoid',full_dimensions_xyz_mm=[15.,15.,3.],center_xyz_mm=[0.,0.,z],center_mm=[0.,z],volume_quadrature=[16,20,40]),
        objective=copy.deepcopy(SOURCE['objective']),constraints=copy.deepcopy(SOURCE['constraints']),geometry_contract=contract,
        material_assumptions=copy.deepcopy(SOURCE['material_assumptions']),
        authorization=dict(stage='user_authorized_optimization_after_limited_validation',maximum_iterations=30))
def br_derivative(cfg,j):
    out={}
    for n,m in cfg['magnets'].items():
        if m.get('inner_variable')==j:
            t=m['rotation_sign']*cfg['design_variables'][j];s=m['rotation_sign']
            out[n]=[BR_INNER*np.sin(t)*s,0.,-BR_INNER*np.cos(t)*s]
    return out
def geometry_key(cfg):return hashlib.sha256(json.dumps(dict(layout=cfg['layout'],ROI=cfg['ROI']),sort_keys=True,separators=(',',':')).encode()).hexdigest()
def stencil(q,j,h):
    lo,hi=BOUNDS[j]
    if q[j]-h>=lo and q[j]+h<=hi:return [(1.,1/(2*h)),(-1.,-1/(2*h))]
    if q[j]+2*h<=hi:return [(0.,-3/(2*h)),(1.,4/(2*h)),(2.,-1/(2*h))]
    if q[j]-2*h>=lo:return [(0.,3/(2*h)),(-1.,-4/(2*h)),(-2.,1/(2*h))]
    raise ValueError('No feasible stencil')
