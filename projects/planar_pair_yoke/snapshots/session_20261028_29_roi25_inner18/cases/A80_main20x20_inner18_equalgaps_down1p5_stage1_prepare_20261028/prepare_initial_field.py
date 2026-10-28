"""Release one cold initial field only. No optimizer is installed in this case."""
from pathlib import Path
import json,math,hashlib,ast,datetime,shutil
R=Path(__file__).resolve().parent
for d in ['code','meshes/base','logs','results','output','checkpoints']:(R/d).mkdir(parents=True,exist_ok=True)
cfg=json.loads((R/'preview/geometry_config.json').read_text(encoding='utf8'));ref=json.loads((R/'source/solver6_case.json').read_text(encoding='utf8'))
inn=[m for m in cfg['solids'] if m['kind']=='inner'];main=[m for m in cfg['solids'] if m['kind']=='main'];steel=next(m for m in cfg['solids'] if m['kind']=='steel')
pairs=[dict(pair_index_1based=3*r+j+1,left_index_0based=6*r+j,right_index_0based=6*r+5-j) for r in range(3) for j in range(3)]
c={'status':'INITIAL_FIELD_ONLY_RELEASED','formulation':'planar_2D_Ay_infinite_depth','physical_depth_mm':None,
   'geometry_mm':{'A':80.,'yoke':[-40.,-10.,40.,0.],'yoke_width_mm':80.,'yoke_thickness_mm':10.,'inner_count':18,'inner_sizes_mm':[m['side_mm'] for m in inn],'inner_centers_xz_mm':[m['center_mm'] for m in inn],'inner_original_ids_1based':list(range(1,19)),'main_width_mm':20.,'main_height_mm':20.,'main_left_polygon':main[0]['vertices_mm'],'main_right_polygon':main[1]['vertices_mm'],'steel_polygon':steel['vertices_mm'],'main_rotation_deg':[15.,-15.],'steel_total_area_mm2':700.,'inner_top_mm':max(m['top_z_mm'] for m in inn),'geometry_variant':'recessed_yoke'},
   'angles':{'mode':'magnetization_only','independent_variables':9,'shape_angles_deg_initial':[0.]*18,'magnetization_angles_deg_initial':[180.]*18,'convention':'0deg +x, positive toward +z; right pair angle, left mirrored z component'},
   'ROI':dict(ref['ROI']),'steel':ref['steel'],'magnet':dict(ref['magnet']),'numerics':dict(ref['numerics']),
   'execution':{'initial_solve_released':True,'FEM_solve_authorized':True,'optimization_authorized':False,'stage1_authorized':False,'stage2_authorized':False,'ROI_height_confirmed':True,'geometry_confirmed':True},
   'strengths':{'inner_initial':[1.]*18,'inner_bounds':None,'main_fixed':[1.,1.]},'symmetry':{'full_domain_FEM':True,'pairs':pairs},
   'mean_floor_rule':{'type':'pending_after_initial_field','fixed_floor_T':None},'per_case_constraints':{'mean_field_lower_bound_T':None},
   'depth_note':'Planar2D infinite depth; this is not finite-depth3D.',
   'source_run':str(R/'source'),'initialization':'All actual inner vectors -x at strength1; no prior solution warm start.'}
c['ROI'].update(center_mm=[0.,40.],width_mm=15.,thickness_mm=3.,slope_weight=.4)
c['ROI']['height_reference']={'plane':'central yoke top','surface_z_mm':0.,'absolute_center_z_mm':40.,'distance_mm':40.}
c['ROI']['objective_role']='Reference weighted RMS only, lambda0.4; no optimization authorized.'
c['magnet'].update(main_left_direction_xz=[-math.sin(math.pi/12),math.cos(math.pi/12)],main_right_direction_xz=[-math.sin(math.pi/12),-math.cos(math.pi/12)],main_magnetization_angles_deg=[105.,255.])
c['numerics'].update(threads=8,local_air_strip_z_mm=[35.,45.])
o={'mesh_file':'meshes/base/mesh.vol','initial_solution':None,'initial_parameters':[-1.]*9+[0.]*9,'stage2_authorized':False,'mean_constraint_is_per_case':True,'mean_field_lower_bound_T':None,'nonlinear_relative_residual':2e-14,'slope_weight':.4,'threads':8,'created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'execution_released':False,'optimization_authorized':False,'initial_field_only':True,'strength_bounds':None,'state_parameter_count':18,'full_source_parameter_count':36}
for name,obj in [('case.json',c),('optimization.json',o)]:
 p=R/'config'/name;assert not p.exists();p.write_text(json.dumps(obj,indent=2),encoding='utf8')
gate=json.loads((R/'config/execution_gate.json').read_text());gate.update(status='ONE_INITIAL_FIELD_ONLY_RELEASED',FEM_released=True,optimization_released=False,mean_field_lower_bound_T=None,initial_strength_confirmed=1.,reference_slope_weight=.4);(R/'config/execution_gate.json').write_text(json.dumps(gate,indent=2))
core=['solve_initial.py','engine42.py','material_law.py','roi_evaluation.py','native_backend.py','affine_objective.py','objective.py','roundoff_gate.py','live_csv.py']
manifest=[]
for name in core:
 source=R/'source'/('solver6_'+name);s=source.read_text(encoding='utf8')
 if name=='engine42.py':
  for a,b in [('theta.shape!=(6,)','theta.shape!=(18,)'),('Thirty-two finite components required','Eighteen finite components required'),('self.parameters[3+j]','self.parameters[9+j]'),('theta[:3]','theta[:9]'),('theta[3:]','theta[9:]'),('6 reduced pair tangent solves','18 reduced pair tangent solves')]:
   assert a in s,a;s=s.replace(a,b)
  s=s.replace('Fixed-shape nonlinear solves and forty implicit source sensitivities.','Fixed-shape18magnet nonlinear initial solve; no optimizer or sensitivities run.')
 ast.parse(s);(R/'code'/name).write_text(s,encoding='utf8');manifest.append({'source':str(source),'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'target':'code/'+name,'target_sha256':hashlib.sha256(s.encode()).hexdigest(),'modified':name=='engine42.py'})
(R/'preparation/initial_solver_manifest.json').write_text(json.dumps(manifest,indent=2))
print(json.dumps({'case':str(R),'initial_field_released':True,'optimization_released':False,'N':18,'pairs':9,'mean_floor':None}))
