"""98 magnets: 60 inner5 +36 inner3 +2 fixed outer;27 shared inner angles."""
from pathlib import Path
import copy,hashlib,json,math
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
SOURCE=json.loads((ROOT/'source/selected_previous_case3d.json').read_text())
PROPOSAL=json.loads((ROOT/'source/approved_proposal.json').read_text())
BR_INNER=1.279843943536132;BR_OUTER=1.210
PIVOT=20.;RADIUS=30.;THICKNESS=11.5;DEPTH=70.;BETA=math.asin(THICKNESS/RADIUS)
ALPHA=float(SOURCE['outer_angle_rad'][0]);assert abs(np.rad2deg(ALPHA)-16)<1e-10
INITIAL=np.array(json.loads((ROOT/'config/initial_angles.json').read_text())['q'],float)
BOUNDS=np.array([[-np.pi,np.pi]]*27);OUTERS=['outer_L','outer_R']
INTERVALS5=PROPOSAL['inner5_intervals_mm'];INTERVALS3=PROPOSAL['inner3_intervals_mm']
SECTIONS=copy.deepcopy(PROPOSAL['section_groups'])
GROUPS=[g['name']+'_'+s for g in SECTIONS for s in (('middle','adjacent','ends') if g['side']==5 else ('inner_pair','middle_pair','outer_pair'))]

def prism(name,poly,interval=(-35.,35.)):
    return dict(name=name,kind='prism',vertices_mm=np.asarray(poly,float).tolist(),y_interval_mm=list(interval))

def build(q=None,roi_z=None):
    q=np.asarray(INITIAL if q is None else q,float)
    if q.shape!=(27,) or not np.isfinite(q).all():raise ValueError('27 finite inner angles required')
    if np.any(q<BOUNDS[:,0]-1e-12) or np.any(q>BOUNDS[:,1]+1e-12):raise ValueError('Outside angle bounds')
    q=np.clip(q,BOUNDS[:,0],BOUNDS[:,1]);magnets={}
    solids=[copy.deepcopy(next(d for d in SOURCE['layout']['solids'] if d['name']=='steel'))]
    for k,g in enumerate(SECTIONS):
        h=g['side']/2;square=np.array([[-h,-h],[h,-h],[h,h],[-h,h]])
        intervals=INTERVALS5 if g['side']==5 else INTERVALS3
        for side,tag in ((-1,'L'),(1,'R')):
            for seg,interval in enumerate(intervals):
                depth_group=abs(seg-2) if g['side']==5 else int(abs(seg-2.5)-.5)
                j=3*k+depth_group;theta=float(q[j]);sigma=-side;t=sigma*theta
                c,s=np.cos(t),np.sin(t);rot=np.array([[c,-s],[s,c]])
                n=f"{'inner3' if g['side']==3 else 'inner'}_{g['name']}_{tag}_s{seg}"
                center=[side*g['xabs'],g['z']];d=prism(n,square@rot.T+center,interval)
                d.update(center_xz_mm=center,angle_variable=j,rotation_sign=sigma,actual_angle_rad=t,section_side_mm=g['side'],depth_group=depth_group)
                solids.append(d)
                magnets[n]=dict(Br_xyz_T=[-BR_INNER*c,0.,-BR_INNER*s],Br_full_T=BR_INNER,material='N40',fixed=False,
                    group=j,group_name=GROUPS[j],z_sign=sigma,strength=1.,theta_rad=theta,inner_variable=j,rotation_sign=sigma,
                    optimization_kind='shape_and_magnetization')
    for name in OUTERS:
        solids.append(copy.deepcopy(next(d for d in SOURCE['layout']['solids'] if d['name']==name)))
        m=copy.deepcopy(SOURCE['magnets'][name]);m.pop('outer_variable',None)
        m.update(fixed=True,optimization_kind='fixed_shape_position_and_magnetization');magnets[name]=m
    z=40. if roi_z is None else float(roi_z)
    old=SOURCE['geometry_contract']
    contract={k:copy.deepcopy(old[k]) for k in ['yoke_central_thickness_mm','yoke_bottom_z_mm','slits','arc_radius_mm','outer_pivot_x_mm',
        'physical_outer_upper_for_3mm_deg','outer_remaining_steel_mm','outer_full_bottom_contact','outer_endpoint_coincident_with_arc','microscopic_outer_ledge_mm']}
    contract.update(outer_fixed=True,outer_shared_angle=False,outer_angle_deg=float(np.rad2deg(ALPHA)),outer_angle_is_proposal=False,
        fixed_inner_section_groups=SECTIONS,inner5_intervals_mm=INTERVALS5,inner3_intervals_mm=INTERVALS3,
        inner5_segment_length_mm=12.,inner3_segment_length_mm=10.,inner5_depth_gap_mm=2.5,inner3_depth_gap_mm=2.,
        symmetry='LR mirrored shapes with Mx even/Mz odd; front/back shared. Full 3D field domain.',
        inner_position_shear_angle_deg=13.,manufacturability_certified=False,
        initial_direction='Previous independently checked98-magnet ROI36 eval_0033; all27 angles retained. ROI center moved to40mm.',
        configuration_status='approved_for_optimization',all_angle_inner_gap_lower_bound_mm=.5073593128807152,
        all_angle_inner_yoke_gap_lower_bound_mm=1.0144660940672625)
    return dict(formulation=SOURCE['formulation'],depth_mm=70.,mur=1.05,Br_full_T=BR_INNER,
        design_variables=q.tolist(),variable_names=['theta_'+g for g in GROUPS],variable_units=['rad']*27,
        angle_rad=q.tolist(),outer_angle_rad=[ALPHA],angle_period_rad=2*np.pi,inner_variable_indices=list(range(27)),
        outer_variable_indices=[],strength_variables=False,physical_magnet_count=98,active_magnet_count=98,magnets=magnets,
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

