from pathlib import Path
import json,copy,csv,math,hashlib,datetime,shutil,sys,io,tokenize,ast
W=Path(__file__).resolve().parent
S=W/'ec2_2d_z60_outer10_inner40_mean40_20261026/final_inner40_outer10_z60_mean40'
R=W/'ec2_2d_z60_outer10_inner32_mean40_slope01_20261026';P=R/'payload'
P.mkdir(parents=True,exist_ok=False)
for n in ['code','config']:shutil.copytree(S/n,P/n)
for n in ['reference','results','logs','checkpoints','plots','tmp','inputs/source_run/config','inputs/source_run/meshes']:(P/n).mkdir(parents=True,exist_ok=True)
c=json.loads((S/'config/case.json').read_text());original=copy.deepcopy(c);g=c['geometry_mm'];coords=g['inner_centers_xz_mm'];ids=g['inner_original_ids_1based']
top=max(z for x,z in coords);removed=[i for i,(x,z) in enumerate(coords) if abs(z-top)<1e-10];keep=[i for i in range(len(coords)) if i not in removed]
assert [ids[i] for i in removed]==list(range(35,43)) and len(keep)==32 and top==25.5
mapping={old:new for new,old in enumerate(keep)};newpairs=[]
for pair in c['symmetry']['pairs']:
 l,r=pair['left_index_0based'],pair['right_index_0based']
 if l in removed or r in removed:assert l in removed and r in removed;continue
 p=copy.deepcopy(pair);p.update(pair_index_1based=len(newpairs)+1,left_index_0based=mapping[l],right_index_0based=mapping[r],left_index_1based=mapping[l]+1,right_index_1based=mapping[r]+1);newpairs.append(p)
assert len(newpairs)==16
c['symmetry']['pairs']=newpairs
g.update(inner_count=32,inner_centers_xz_mm=[coords[i] for i in keep],inner_centers_x_mm=[coords[i][0] for i in keep],inner_original_ids_1based=[ids[i] for i in keep],removed_original_ids_1based=[31,32]+[ids[i] for i in removed],position_update='Remove only the entire topmost z25.5mm row; all retained centers unchanged; vacated squares become air.')
for k,v in list(c['angles'].items()):
 if isinstance(v,list) and len(v)==40:c['angles'][k]=[0.]*32
c['angles']['independent_variables']=16
c['angles']['stages']['stage1'].update(shape='zeros(32)',magnetization='16 right-pair angles, mirrored left;16 shared strengths')
c['angles']['stage_transition_note']='Fixed bodies;16 pair directions and16 pair strengths; fixed ROI and centers'
c['strengths']['inner_initial']=[1.]*32
c['ROI'].update(remove_linear_trend=True,optimize_equivalent_objective='(area_mean(residual_after_affine_fit^2)+slope_weight*area_mean(fitted_slope^2))/area_mean(|B|)^2',objective_type='affine_residual_plus_weighted_slope',slope_weight=.1,role='Fixed ellipse with penalized affine trend and residual inhomogeneity')
c['ROI']['height_reference'].update(magnet_top_z_mm=22.5,distance_above_magnet_top_mm=37.5)
c['execution'].update(optimization_authorized=False,initial_solve_released=False,EC2_restart_authorization_pending=True)
c['display_name']='A80 inner32 (top row35..42 removed), outer10, ROI z60, mean40mT, affine slope weight0.1 provisional'
c['change_from_source']='Remove topmost inner row only; change objective to affine residual plus slope weight0.1. Geometry/material/ROI/mean40mT/strength bounds otherwise unchanged.'
c['active_trial']='Minimize weighted affine residual and slope energy; no point-gradient equality or height optimization'
c['source_run']=str(S)
for p in [P/'config/case.json',P/'inputs/source_run/config/case.json']:p.write_text(json.dumps(c,indent=2)+'\n')
o=json.loads((S/'config/optimization.json').read_text());o.update(initial_parameters=[1.]*16+[0.]*16,initial_solution='',state_parameter_count=32,active_optimization_parameter_count=32,full_source_parameter_count=64,objective_scale=None,threads=24,created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),objective=c['ROI']['optimize_equivalent_objective'],objective_type='affine_residual_plus_weighted_slope',slope_weight=.1,slope_weight_status='provisional parent proposal; allow user override before execution',optimizer_plan='SLSQP on16angles and16bounded strengths, same hard area-mean field inequality',constraints='16 strengths0..3; area-weighted mean|B|>=0.040T',continuation_start='Fresh all32 physical+x,strength1; fresh geometry mesh and cold PDE',continuation_of=None,optimizer_not_started=True,solver_resource_policy='Measured24threads for single solve/gradient,3x8for independent verification; BLAS1',execution_released=False,practical_termination_policy='Report practical plateau separately from original strictKKT; preserve best feasible state; use observed improvement and independent numerical checks, no false strict convergence')
(P/'config/optimization.json').write_text(json.dumps(o,indent=2)+'\n')
# Dimension replacements only in mathematical modules, never geometry coordinates.
names=['engine42.py','homogeneity_engine.py','fixed_roi_contract.py','symmetry.py','constraint_tools.py','nnls_kkt.py','run_mean_constrained.py','validate_final.py']
for name in names:
 p=P/'code'/name;s=p.read_text(encoding='utf8');out=[]
 for t in tokenize.generate_tokens(io.StringIO(s).readline):
  if t.type==tokenize.NUMBER and t.string in ['20','40','80']:t=t._replace(string={'20':'16','40':'32','80':'64'}[t.string])
  out.append(t)
 s=tokenize.untokenize(out);ast.parse(s);p.write_text(s,encoding='utf8')
p=P/'code/solve_initial.py';s=p.read_text().replace('range(40)','range(32)');p.write_text(s)
p=P/'code/case_spec.py';s=p.read_text().replace("g['inner_count']==40","g['inner_count']==32").replace("len(g['inner_centers_xz_mm'])==40","len(g['inner_centers_xz_mm'])==32").replace("g['removed_original_ids_1based']==[31,32]","g['removed_original_ids_1based']==[31,32]+list(range(35,43))").replace("[i for i in range(1,43) if i not in [31,32]]","list(range(1,31))+[33,34]").replace("len(c['symmetry']['pairs'])==20","len(c['symmetry']['pairs'])==16").replace('range(40)','range(32)').replace('[0]*40','[0]*32').replace("c['ROI']['remove_linear_trend'] is False","c['ROI']['remove_linear_trend'] is True and c['ROI']['objective_type']=='affine_residual_plus_weighted_slope'")
p.write_text(s)
for name in ['roi_evaluation.py','fixed_roi_contract.py']:
 p=P/'code'/name;s=p.read_text().replace("if roi.get('remove_linear_trend',False):", "if roi.get('remove_linear_trend',False) and roi.get('objective_type')!='affine_residual_plus_weighted_slope':").replace("if case['ROI']['remove_linear_trend']:","if case['ROI']['remove_linear_trend'] and case['ROI'].get('objective_type')!='affine_residual_plus_weighted_slope':")
 p.write_text(s)
sys.path.insert(0,str(P/'code'));from case_spec import layout,geometry_signature
lay=layout(c)
from symmetry import magnetization_record,expand
import numpy as np
q=np.r_[np.ones(16),np.zeros(16)];v=expand(q);assert np.array_equal(v[:32],np.ones(32)) and np.array_equal(v[32:],np.zeros(32))
assert all(original[k]==c[k] for k in ['steel','magnet'])
for k in ['main_left_polygon','main_right_polygon','steel_polygon','steel_wedge_left','steel_wedge_right','yoke','main_rotation_pivots_mm']:assert original['geometry_mm'][k]==g[k]
br=4*math.pi*1e-7*c['magnet']['mur']*c['magnet']['Hc_A_m']
with (P/'reference/initial_all32_right_strength1.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['new_id','original_id','x_mm','z_mm','angle_deg','strength','Br_x_T','Br_z_T'])
 for j,(x,z) in enumerate(g['inner_centers_xz_mm']):w.writerow([j+1,g['inner_original_ids_1based'][j],x,z,0,1,br,0])
audit=dict(UTC=datetime.datetime.now(datetime.timezone.utc).isoformat(),source_case_sha256=hashlib.sha256((S/'config/case.json').read_bytes()).hexdigest(),removed_top_row_center_z_mm=top,removed_top_row_original_ids=[ids[i] for i in removed],removed_centers_mm=[coords[i] for i in removed],previously_removed_ids=[31,32],remaining_original_ids=g['inner_original_ids_1based'],remaining_count=32,symmetric_pairs=16,optimization_variables=32,remaining_centers_unchanged=True,removed_regions='air_near',new_inner_top_surface_z_mm=22.5,minimum_clearance_mm=lay['minimum_inner_clearance_mm'],overlap_checks_passed=True,convex_pair_checks=lay['convex_pair_checks'],material_solids_count=len(lay['solids']),geometry_signature=geometry_signature(c),fresh_mesh_required=True,old_mesh_reuse_for_new_geometry=False,all_initial_vectors_physical_plus_x_strength1=True,EC2_started=False,FEM_solve_started=False)
(P/'reference/GEOMETRY_CHANGE.json').write_text(json.dumps(audit,indent=2)+'\n')
for n in ['material_law.py','native_backend.py','roundoff_gate.py']:assert (S/'code'/n).read_bytes()==(P/'code'/n).read_bytes()
for p in (P/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
source_manifest=json.loads((S/'FINAL_FILES_SHA256.json').read_text())
for n,m in source_manifest.items():assert hashlib.sha256((S/n).read_bytes()).hexdigest()==m['sha256'],n
(R/'SOURCE_UNCHANGED.json').write_text(json.dumps(dict(source=str(S),verified_files=len(source_manifest),passed=True),indent=2)+'\n')
print(json.dumps(audit,indent=2))
