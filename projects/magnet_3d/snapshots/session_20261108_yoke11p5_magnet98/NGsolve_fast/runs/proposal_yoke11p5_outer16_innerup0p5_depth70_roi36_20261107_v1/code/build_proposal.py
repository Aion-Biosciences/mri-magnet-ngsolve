"""Geometry proposal only. No mesh, field solve, optimization, Git or upload."""
from pathlib import Path
import copy, datetime, hashlib, itertools, json, math, shutil
import numpy as np

R=Path(__file__).resolve().parents[1]
P=R.parents[1]
SOURCE=P/'runs/opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1'
T=11.5; ANGLE=16.; ALPHA=np.deg2rad(ANGLE); SHIFT=.5; RAD=30.
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')

def point_poly_distance(p,poly):
    p=np.array(p);poly=np.array(poly);v=np.roll(poly,-1,axis=0)-poly;w=p-poly
    cross=v[:,0]*w[:,1]-v[:,1]*w[:,0]
    if np.all(cross>=-1e-12) or np.all(cross<=1e-12):return 0.
    u=np.clip(np.einsum('ij,ij->i',w,v)/np.einsum('ij,ij->i',v,v),0,1)
    return float(np.linalg.norm(p-(poly+u[:,None]*v),axis=1).min())

def main():
    (R/'source').mkdir(exist_ok=True)
    baseline=read(SOURCE/'results/eval_0032/case3d.json')
    cfg=copy.deepcopy(baseline);c,s=math.cos(ALPHA),math.sin(ALPHA)
    right=np.array([[20.,0.],[20+RAD*c,-RAD*s],[20+RAD*c+20*s,-RAD*s+20*c],[20+20*s,20*c]])
    for solid in cfg['layout']['solids']:
        name=solid['name']
        if name.startswith('inner'):
            solid['center_xz_mm'][1]+=SHIFT
            solid['vertices_mm']=(np.array(solid['vertices_mm'])+[0,SHIFT]).tolist()
        elif name=='steel':
            for part in solid['parts']:
                if part['kind']=='prism':
                    part['vertices_mm']=[[-20.,-T],[20.,-T],[20.,0.],[-20.,0.]]
                else:part.update(thickness_mm=T,alpha_rad=float(ALPHA))
        elif name=='outer_R':solid['vertices_mm']=right.tolist()
        elif name=='outer_L':solid['vertices_mm']=(right[::-1]*[-1,1]).tolist()
    for name,sign in [('outer_L',1),('outer_R',-1)]:
        m=cfg['magnets'][name];m['Br_xyz_T']=[-m['Br_full_T']*s,0.,sign*m['Br_full_T']*c];m['theta_rad']=float(ALPHA)
    cfg['outer_angle_rad']=[float(ALPHA)]
    g=cfg['geometry_contract']
    for section in g['fixed_inner_section_groups']:section['z']+=SHIFT
    g.update(yoke_central_thickness_mm=T,yoke_bottom_z_mm=-T,outer_angle_deg=ANGLE,
             physical_outer_upper_for_3mm_deg=float(np.rad2deg(np.arcsin((T-3)/RAD))),
             outer_remaining_steel_mm=float(T-RAD*s),fixed_inner_centers_z_mm=[4.55,12.15,19.75],
             inner_center_shift_xyz_mm=[0.,0.,SHIFT],inner_x_positions_unchanged=True,
             inner_position_shear_angle_deg=13.,outer_angle_is_proposal=True,
             initial_direction='Retain previous eval_0032 inner angles; rotate fixed outer shape and Br together to proposed16degrees',
             all_angle_inner_yoke_gap_lower_bound_mm=4.55-5/np.sqrt(2))
    inners=[v for v in cfg['layout']['solids'] if v['name'].startswith('inner')]
    outers=[v for v in cfg['layout']['solids'] if v['name'].startswith('outer')]
    pairs=[]
    for a,b in itertools.combinations(inners,2):
        planar=max(0.,np.linalg.norm(np.array(a['center_xz_mm'])-b['center_xz_mm'])-(a['section_side_mm']+b['section_side_mm'])/np.sqrt(2))
        ya,yb=a['y_interval_mm'],b['y_interval_mm'];dy=max(ya[0]-yb[1],yb[0]-ya[1],0.)
        pairs.append(dict(a=a['name'],b=b['name'],gap_lower_bound_mm=float(np.hypot(planar,dy))))
    outer_gaps=[]
    for a,b in itertools.product(inners,outers):
        gap=point_poly_distance(a['center_xz_mm'],b['vertices_mm'])-a['section_side_mm']/np.sqrt(2)
        outer_gaps.append(dict(a=a['name'],b=b['name'],gap_lower_bound_mm=gap))
    g['all_angle_inner_gap_lower_bound_mm']=min(x['gap_lower_bound_mm'] for x in pairs)
    g['all_angle_inner_outer_gap_lower_bound_mm']=min(x['gap_lower_bound_mm'] for x in outer_gaps)
    assert min(g[k] for k in ['all_angle_inner_gap_lower_bound_mm','all_angle_inner_yoke_gap_lower_bound_mm','all_angle_inner_outer_gap_lower_bound_mm'])>=.5
    assert g['outer_remaining_steel_mm']>=3.
    oldsolids={v['name']:v for v in baseline['layout']['solids']}
    assert len(cfg['magnets'])==82 and len(inners)==80 and len(cfg['design_variables'])==24
    assert cfg['design_variables']==baseline['design_variables']
    for v in inners:
        old=oldsolids[v['name']]
        assert np.allclose(np.array(v['vertices_mm'])-old['vertices_mm'],[0,.5],rtol=0,atol=1e-12)
        assert cfg['magnets'][v['name']]==baseline['magnets'][v['name']]
    assert cfg['ROI']==baseline['ROI'] and cfg['constraints']==baseline['constraints'] and cfg['objective']==baseline['objective']
    cfg['authorization']=dict(stage='geometry_proposal_only',field_solve_authorized_now=False,optimization_started=False,
        proposed_outer_fixed_angle_deg=16.,note='Outer angle was unspecified;16deg is a proposal, not an optimized value. Preserve inner x coordinates.')
    evidence=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),passed=True,new_FEM_solves=0,
      source_run=SOURCE.name,source_evaluation='eval_0032',inner_count=80,outer_count=2,variable_count_if_outer_fixed=24,
      old_yoke_mm=10.,new_yoke_mm=T,yoke_added_below_mm=1.5,z_zero_unchanged=True,
      old_outer_deg=13.,proposed_outer_deg=ANGLE,angle_limit_from_3mm_steel_deg=g['physical_outer_upper_for_3mm_deg'],
      new_remaining_steel_mm=g['outer_remaining_steel_mm'],inner_shift_mm=SHIFT,
      all_angle_inner_inner_lower_bound_mm=g['all_angle_inner_gap_lower_bound_mm'],
      all_angle_inner_yoke_lower_bound_mm=g['all_angle_inner_yoke_gap_lower_bound_mm'],
      all_angle_inner_outer_lower_bound_mm=g['all_angle_inner_outer_gap_lower_bound_mm'],
      closest_envelope_pairs=sorted(pairs,key=lambda x:x['gap_lower_bound_mm'])[:5],
      nearest_outer_envelope=sorted(outer_gaps,key=lambda x:x['gap_lower_bound_mm'])[:2],
      outer_contact_length_mm=30.,outer_contact_depth_mm=70.,
      radial_endpoint_matches_bottom_corner=True,microscopic_outer_ledge_mm=0.,
      curved_end_arc_length_mm=float(RAD*(np.arcsin(T/RAD)-ALPHA)),
      proof='Circumscribed-circle bounds cover every independent inner xz rotation. Intended outer-yoke support contacts excluded.',
      numerical_mesh_and_timing_tested=False,manufacturing_tolerances_certified=False)
    write(R/'config/proposal_case3d.json',cfg)
    write(R/'validation/analytic_geometry.json',evidence)
    write(R/'config/experiment.json',dict(stage='geometry_proposal_only',worker_threads=1,BLAS_threads=1,maximum_concurrent_workers=1,
      solve_authorized=False,optimization_authorized=False,proposal_file='config/proposal_case3d.json',outer_angle_pending_confirmation=True))
    shutil.copy2(SOURCE/'results/eval_0032/case3d.json',R/'source/baseline_case3d.json')
    shutil.copy2(SOURCE/'code/geometry3d.py',R/'code/geometry3d_proposal.py')
    shutil.copy2(SOURCE/'linux_python.sh',R/'linux_python.sh')
    write(R/'source/provenance.json',dict(source_run=str(SOURCE),source_evaluation='eval_0032',
      files={n:hashlib.sha256((SOURCE/n).read_bytes()).hexdigest() for n in ['results/eval_0032/case3d.json','code/geometry3d.py']}))
    (R/'ACTIVE_WORKFLOW.txt').write_text('Proposal only: build_proposal.py -> validate_geometry_proposal.py -> plot_proposal.py.\nNo optimizer or field solver is authorized for this preparation phase. Other inherited template files are inactive.\n',encoding='utf8')
    print(json.dumps(evidence,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
