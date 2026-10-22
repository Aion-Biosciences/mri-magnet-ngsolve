"""One-time scoped copy and provenance; never writes to an earlier case."""
import json,hashlib,shutil,datetime
from pathlib import Path
R=Path(__file__).resolve().parents[1]
S=R.parent/'A60_stage2_shape_adjoint_outer_in1_ROI10x2_opt30_20261021'
Z=R.parent/'A60_stage2_shape_adjoint_outer_in1_z7_ROI10x2_opt30_20261022'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,obj):p.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
assert not (R/'reference/provenance.json').exists()
c=json.loads((R/'config/case.json').read_text());z5=json.loads((S/'evaluations/final_cold/result.json').read_text());z7=json.loads((Z/'evaluations/final_cold/result.json').read_text())
angles=z5['shape_angles_deg'];assert z5['RMS_ppm']<z7['RMS_ppm']
for source in (S,Z):
    old=json.loads((source/'config/case.json').read_text())
    for k in ('ROI','steel','magnet','strengths','numerics'):assert old[k]==c[k],k
    for k in ('inner_centers_x_mm','inner_sizes_mm','yoke','main_left','main_right'):assert old['geometry_mm'][k]==c['geometry_mm'][k],k
manifest=[]
for name in ('mesh.vol','solution.sol','ROI.npz','result.json'):
    src=S/'evaluations/final_cold'/name;dst=R/'reference'/('initial_'+name)
    assert not dst.exists();shutil.copyfile(src,dst);assert sha(src)==sha(dst)
    if name!='result.json':assert sha(src)==z5['artifacts_sha256'][name]
    manifest.append({'source':str(src),'copy':str(dst),'sha256':sha(src),'bytes':src.stat().st_size})
write(R/'reference/z7_cold_comparison.json',z7)
c['status']='angle_height8_preparation';c['source_run']=str(S);c['created_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
g=c['geometry_mm'];g.pop('inner_center_z');g['initial_centers_z_mm']=[5.]*4;g['height_bounds_mm']=[3.,7.];g['position_update']='Four independent center heights in [3,7] mm. Horizontal centers fixed; no stage1 strength variables.'
for k in ('include_main_magnet_gaps','inner_neighbor_gap_mm_if_excluding_main','removed_center_region_mm','initial_five_magnet_gap_mm'):g.pop(k,None)
c['angles']['initial_deg_left_to_right']=angles;c['angles']['shape_angles_deg_initial']=angles;c['angles']['magnetization_angles_deg_initial']=angles
c['angles']['stage_transition_note']='Four coupled body/magnetization angles plus four independent physical heights; all source coefficients 1.'
c['design']={'variables':8,'angle_count':4,'height_count':4,'height_bounds_mm':[3.,7.],'yoke_clearance_mm':.02,'clearance_reason':'20 micrometres avoids exact contact/zero air gap in a separate-domain conforming FEM; numerical clearance, not a manufacturing requirement. Only angle-dependent bottom clearance is constrained.','smooth_abs_delta':1e-6,'smooth_max_eta_mm':1e-6,'angle_scale_rad':0.06981317007977318,'height_parameterization':'z = ell(theta) + (7-ell(theta))*u; u in [0,1]; ell is smooth conservative max(3, square half-height + .02 mm).'}
write(R/'config/case.json',c)
write(R/'config/optimization.json',{'max_iterations':30,'objective_scale':1e5,'gtol_scaled':1e-5,'ftol':1e-12,'local_max_angle_step_deg':4.,'local_max_height_step_mm':.25,'local_F_deviation_norm_bound':.4,'stop_after_utc':None})
write(R/'reference/provenance.json',{'utc':c['created_utc'],'files':manifest,'initial_selection':{'selected':'saved z5 final cold','reason':'Same sizes/materials/ROI/boundary; feasible and lower objective than z7 final cold. No additional starting-point search.','z5_RMS_ppm':z5['RMS_ppm'],'z7_RMS_ppm':z7['RMS_ppm']},'old_runs_written':False})
print(json.dumps({'created':str(R),'initial_RMS_ppm':z5['RMS_ppm'],'initial_mean_mT':z5['mean_B_T']*1000,'source_hashes_verified':len(manifest)}))
