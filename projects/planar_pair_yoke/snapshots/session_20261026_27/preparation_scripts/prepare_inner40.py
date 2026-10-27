from pathlib import Path
import json,math,shutil,io,tokenize,ast,hashlib,csv,datetime,sys
W=Path(__file__).resolve().parent;S=W/'ec2_2d_z60_20261026/final_2d_z60';R=W/'ec2_2d_z60_outer10_inner40_allright_20261026';P=R/'payload';P.mkdir(parents=True,exist_ok=False)
for n in ['code','config']:shutil.copytree(S/n,P/n)
for n in ['inputs/source_run/config','inputs/source_run/meshes','results','logs','reference','checkpoints','plots','tmp']:(P/n).mkdir(parents=True,exist_ok=True)
c=json.loads((S/'config/case.json').read_text());g=c['geometry_mm'];old=json.loads((S/'config/case.json').read_text());sys.path.insert(0,str(S/'code'));from case_spec import polygon_gap,rectangle
co=math.cos(math.radians(10));si=math.sin(math.radians(10));left=[[-40+co*x-si*z,si*x+co*z] for x,z in [(0,0),(20,0),(20,20),(0,20)]];right=[[-x,z] for x,z in reversed(left)]
gaps=sorted((min(polygon_gap(rectangle(x-1.5,z-1.5,x+1.5,z+1.5),m) for m in [left,right]),i) for i,(x,z) in enumerate(g['inner_centers_xz_mm']))
removed={i for gap,i in gaps if abs(gap-gaps[0][0])<1e-10};assert removed=={30,31} and gaps[2][0]>.78
keep=[i for i in range(42) if i not in removed];mapping={oldi:new for new,oldi in enumerate(keep)}
g['inner_centers_xz_mm']=[g['inner_centers_xz_mm'][i] for i in keep];g['inner_centers_x_mm']=[x for x,z in g['inner_centers_xz_mm']];g['inner_count']=40;g['inner_original_ids_1based']=[i+1 for i in keep];g['removed_original_ids_1based']=[31,32];g['main_left_polygon']=left;g['main_right_polygon']=right;g['main_rotation_deg']=[10.,-10.]
a=-left[1][0];h=left[1][1];g['steel_polygon']=[[-40.,-12.],[40.,-12.],[40.,0.],[a,h],[a,0.],[-a,0.],[-a,h],[-40.,0.]];g['steel_wedge_left']=[[-40.,0.],[-a,0.],[-a,h]];g['steel_wedge_right']=[[a,h],[a,0.],[40.,0.]];g['steel_total_area_mm2']=960+400*si*co;g['position_update']='Remaining positions unchanged; removed original31/32 only; vacated squares are air.'
for k in ['added_centers_xz_mm']:g.pop(k,None)
c['magnet']['main_left_direction_xz']=[-si,co];c['magnet']['main_right_direction_xz']=[-si,-co];c['magnet']['main_magnetization_angles_deg']=[100.,260.]
pairs=[]
for pair in c['symmetry']['pairs']:
 l,r=pair['left_index_0based'],pair['right_index_0based']
 if l in removed or r in removed:assert {l,r}==removed;continue
 pairs.append(dict(pair_index_1based=len(pairs)+1,left_index_0based=mapping[l],right_index_0based=mapping[r],left_index_1based=mapping[l]+1,right_index_1based=mapping[r]+1,original_left_id_1based=l+1,original_right_id_1based=r+1,abs_x_mm=pair['abs_x_mm'],z_mm=pair['z_mm']))
c['symmetry']['pairs']=pairs
for k,v in list(c['angles'].items()):
 if isinstance(v,list) and len(v)==42:c['angles'][k]=[0.]*40
c['angles']['independent_variables']=20;c['angles']['magnetization_angles_deg_initial']=[0.]*40;c['angles']['initial_deg_by_index']=[0.]*40
if 'strengths' in c:c['strengths']['inner_initial']=[1.]*40
c['display_name']='A80 outward10deg fixed pivots;40 inner magnets,20 LR pairs;fixed ROI z60;allright strength1 initialization'
c['change_from_source']='Only outward main tilt15 to10 and associated triangular support; remove original31/32 to air; all remaining40 initial source right strength1. All other independent physics/ROI unchanged.'
c['execution']['initial_solve_released']=True;c['execution']['ROI_height_confirmed']=True;c['source_run']=str(S)
for path in [P/'config/case.json',P/'inputs/source_run/config/case.json']:path.write_text(json.dumps(c,indent=2)+'\n')
o=json.loads((S/'config/optimization.json').read_text());o.update(initial_parameters=[1.]*20+[0.]*20,initial_solution='',state_parameter_count=40,active_optimization_parameter_count=40,full_source_parameter_count=80,objective_scale=None,created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),optimizer_not_started=True,prior_callback_iterations=0,prior_objective_evaluations=0,continuation_start='Fresh cold all40 right+x,strength1; no old optimized initial field',continuation_of='New40-magnet outer10 physical variant',optimizer_plan='L-BFGS-B on20 periodic angles and20 strengths bounded0..3',constraints='20 strength disks only; no field floor or stationarity constraints');o.pop('optimizer_started_utc',None)
(P/'config/optimization.json').write_text(json.dumps(o,indent=2)+'\n')
# Replace dimension literals in the four mathematical modules, not coordinates.
for name in ['engine42.py','homogeneity_engine.py','fixed_roi_contract.py','symmetry.py','run_polar_continuation.py','validate_final.py']:
 p=P/'code'/name;s=p.read_text(encoding='utf8');tokens=[]
 for t in tokenize.generate_tokens(io.StringIO(s).readline):
  if t.type==tokenize.NUMBER and t.string in {'21','42','84'}:t=t._replace(string={'21':'20','42':'40','84':'80'}[t.string])
  elif t.type in [tokenize.STRING,tokenize.COMMENT]:t=t._replace(string=t.string.replace('forty-two','forty').replace('Forty-two','Forty').replace('42','40').replace('21','20').replace('z44 final source','all-right strength1 source'))
  tokens.append(t)
 s=tokenize.untokenize(tokens);ast.parse(s);p.write_text(s,encoding='utf8')
p=P/'code/solve_initial.py';s=p.read_text().replace('range(42)','range(40)').replace('forty-two','forty');p.write_text(s)
p=P/'code/plot_results.py';s=p.read_text().replace('42 inner','40 inner').replace('IDs 1-42','IDs 1-40').replace("theta=105 if name=='mag_left' else 255","theta=100 if name=='mag_left' else 260").replace("[105,255]","[100,260]").replace("'z60 bounded polar optimization (8 threads)'","'40 magnets, outer10, all-right start'")
s=s.replace("['id','x_mm'","['id','original_id_1based','x_mm'").replace("w.writerow([i+1,*xy,3,angle,s,br*s,0])","w.writerow([i+1,c['geometry_mm']['inner_original_ids_1based'][i],*xy,3,angle,s,br*s,0])");p.write_text(s)
source=(S/'code/case_spec.py').read_text();helpers=source[source.index('def rectangle'):source.index('def validate_config')]
contract='''def validate_config(c):
    g=c['geometry_mm'];co,si=math.cos(math.radians(10)),math.sin(math.radians(10))
    left=[[-40+co*x-si*z,si*x+co*z] for x,z in [(0,0),(20,0),(20,20),(0,20)]]
    assert c['formulation']=='planar_2D_Ay_infinite_depth' and c['angles']['mode']=='magnetization_only'
    assert g['inner_count']==40 and g['inner_size']==3 and g['A']==80 and g['yoke']==[-40.,-12.,40.,0.]
    assert g['main_left_polygon']==left and g['main_right_polygon']==[[-x,z] for x,z in reversed(left)]
    assert g['main_rotation_deg']==[10.,-10.] and g['main_rotation_pivots_mm']==[[-40.,0.],[40.,0.]]
    assert c['magnet']['main_left_direction_xz']==[-si,co] and c['magnet']['main_right_direction_xz']==[-si,-co]
    assert c['magnet']['main_magnetization_angles_deg']==[100.,260.]
    assert len(g['inner_centers_xz_mm'])==40 and g['removed_original_ids_1based']==[31,32]
    assert sorted(g['inner_original_ids_1based'])==[i for i in range(1,43) if i not in [31,32]]
    assert c['symmetry']['full_domain_FEM'] and len(c['symmetry']['pairs'])==20
    assert sorted([p[k] for p in c['symmetry']['pairs'] for k in ['left_index_0based','right_index_0based']])==list(range(40))
    assert c['ROI']['center_mm']==[0.,60.] and c['ROI']['remove_linear_trend'] is False
def require_initial_solve_release(c):validate_config(c);assert c['execution']['initial_solve_released']
'''
layout=source[source.index('def layout'):];layout=layout.replace('range(42)','range(40)').replace('>0.94','>0.78').replace('[0]*42','[0]*40').replace('[15,-15]','[10,-10]').replace('[105,255]','[100,260]')
(P/'code/case_spec.py').write_text('"""Authorized40-magnet10degree variant; original source kept separately."""\nimport json,math,hashlib\nfrom pathlib import Path\nROOT=Path(__file__).resolve().parents[1]\ndef read_case():return json.loads((ROOT/"config/case.json").read_text())\n'+helpers+contract+layout)
for p in (P/'code').glob('*.py'):ast.parse(p.read_text())
for n in ['material_law.py','objective.py','roi_evaluation.py','native_backend.py']:assert (P/'code'/n).read_bytes()==(S/'code'/n).read_bytes()
br=4*math.pi*1e-7*c['magnet']['mur']*c['magnet']['Hc_A_m']
with (P/'reference/initial_all40_right_strength1.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['new_id','original_id','x_mm','z_mm','angle_deg','strength','Br_x_T','Br_z_T'])
 for j,xy in enumerate(g['inner_centers_xz_mm']):w.writerow([j+1,keep[j]+1,*xy,0,1,br,0])
audit=dict(removed_original_ids=[31,32],removed_centers_mm=[old['geometry_mm']['inner_centers_xz_mm'][i] for i in sorted(removed)],removed_pair_previous_gap_at10_mm=gaps[0][0],next_gap_mm=gaps[2][0],next_original_ids=[gaps[2][1]+1,gaps[3][1]+1],tie_only_one_symmetric_pair=True,remaining_count=40,pair_count=20,source_components=40,removed_regions_material='air_near',main_body_angles=[10,-10],main_magnetization_angles=[100,260],pivots_mm=[[-40,0],[40,0]],steel_area_mm2=g['steel_total_area_mm2'],initial_all_right_strength1=True,original_case_sha256=hashlib.sha256((S/'config/case.json').read_bytes()).hexdigest())
(P/'reference/GEOMETRY_CHANGE.json').write_text(json.dumps(audit,indent=2)+'\n')
(R/'deployment.json').write_text(json.dumps(dict(remote_base='/mnt/ngsolve/experiments/ec2_2d_z60_outer10_inner40_allright_20261026',existing_environment='/mnt/ngsolve/experiments/ec2_parallel_20261025',instance_id='[EC2_INSTANCE_REDACTED]',region='ap-northeast-1'),indent=2)+'\n')
for n in ['remote.py','probe_existing_environment.py']:shutil.copy2(W/'ec2_2d_z60_20261026'/n,R/n)
print(json.dumps(audit,indent=2))
