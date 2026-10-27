from pathlib import Path
import ast,csv,copy,datetime,hashlib,json,shutil,sys,math
import numpy as np
W=Path(__file__).resolve().parent
S=W/'ec2_2d_z50_outer10_inner32_mean40_slope01_20261026'
SF=S/'final_inner32_z50'
R=W/'ec2_2d_z50_outer10_inner32_mean40_slope01_leftinit_20261026';R.mkdir(exist_ok=False)
P=R/'payload';shutil.copytree(S/'payload',P,ignore=shutil.ignore_patterns('__pycache__','*.pyc','initial_all32_right_strength1.csv'))
for n in ['probe_existing_environment.py','remote.py','worker_supervisor.py','optimization_controller.py','deploy_new.py','compact_status.py','watch_brief.py','validation_summary.py','launch_restored_validations.py','finish_restoration.py','restored_status.py','collect_results.py','receive_results.py','package_final.py','upload_final.py','verify_final_remote.py','test_affine_objective.py']:
 t=(S/n).read_text(encoding='utf8').replace('final_inner32_z50','final_inner32_z50_leftinit').replace('deliverables_inner32_z50','deliverables_inner32_z50_leftinit')
 (R/n).write_text(t,encoding='utf8')
D=json.loads((S/'deployment.json').read_text());D.update(remote_base='/mnt/ngsolve/experiments/'+R.name,right_start_reference='/mnt/ngsolve/experiments/'+S.name+'/deliverables_final')
(R/'deployment.json').write_text(json.dumps(D,indent=2)+'\n')
c=json.loads((P/'config/case.json').read_text());old=copy.deepcopy(c)
for k in ['magnetization_angles_deg_initial','initial_deg_by_index']:c['angles'][k]=[180.]*32
c['display_name']='A80 inner32 / outer10 / ROI50 / mean40 / lambda0.1 / ALL LEFT initial'
c['source_run']=str(SF);c['change_from_source']='Only inner initial vectors reversed: all32 physical -x, strength1. Outer magnets, physical model, objective, constraints and numerical settings unchanged.'
c['execution']['optimization_authorized']=True
for p in [P/'config/case.json',P/'inputs/source_run/config/case.json']:p.write_text(json.dumps(c,indent=2)+'\n')
for key in ['geometry_mm','ROI','steel','magnet','strengths','symmetry','numerics']:assert c[key]==old[key],key
assert c['angles']['shape_angles_deg_initial']==old['angles']['shape_angles_deg_initial']
o=json.loads((P/'config/optimization.json').read_text());o.update(initial_parameters=[-1.]*16+[0.]*16,initial_solution='',objective_scale=None,created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),continuation_start='Fresh all32 actualphysical -x(left),strength1; same hashed meshes as right-start case; cold PDE')
(P/'config/optimization.json').write_text(json.dumps(o,indent=2)+'\n')
p=P/'run_ec2.py';t=p.read_text();assert 'np.ones(16)' in t;t=t.replace('np.r_[np.ones(16),np.zeros(16)]','np.r_[-np.ones(16),np.zeros(16)]').replace('All32 physical+x strength1','All32 physical-x strength1').replace('mean40_fresh_allright_baseline','mean40_fresh_allleft_baseline');p.write_text(t)
meshes={}
for folder in ['base','mesh_refined','boundary_expanded']:
 source=SF/'inputs/source_run/meshes'/folder;dest=P/'inputs/source_run/meshes'/folder;shutil.copytree(source,dest)
 meshes[folder]=hashlib.sha256((dest/'mesh.vol').read_bytes()).hexdigest();assert meshes[folder]==hashlib.sha256((source/'mesh.vol').read_bytes()).hexdigest()
sys.path.insert(0,str(P/'code'));from symmetry import expand
v=expand(np.r_[-np.ones(16),np.zeros(16)]);assert np.array_equal(v[:32],-np.ones(32)) and np.array_equal(v[32:],np.zeros(32))
br=4*math.pi*1e-7*c['magnet']['mur']*c['magnet']['Hc_A_m']
with (P/'reference/initial_all32_left_strength1.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['new_id','original_id','x_mm','z_mm','angle_deg_from_right','strength','source_x','source_z','Br_x_T','Br_z_T'])
 for j,(x,z) in enumerate(c['geometry_mm']['inner_centers_xz_mm']):w.writerow([j+1,c['geometry_mm']['inner_original_ids_1based'][j],x,z,180,1,-1,0,-br,0])
manifest=json.loads((SF/'FINAL_FILES_SHA256.json').read_text())
for name,h in manifest.items():assert hashlib.sha256((SF/name).read_bytes()).hexdigest()==h['sha256'],name
audit=dict(source=str(SF),source_final_files_hash_verified=len(manifest),only_change='All inner initial physical vectors +x to -x at strength1',actual_full32_source_x=v[:32].tolist(),actual_full32_source_z=v[32:].tolist(),outer_magnetization_unchanged=True,geometry_material_ROI_objective_constraints_unchanged=True,mesh_sha256=meshes,quadrature=c['ROI']['quadrature'],right_start_reference=D['right_start_reference'],keep_EC2_running=True)
(P/'reference/INITIALIZATION_CHANGE.json').write_text(json.dumps(audit,indent=2)+'\n');(R/'CASE_CHANGE_AUDIT.json').write_text(json.dumps(audit,indent=2)+'\n')
p=R/'optimization_controller.py';t=p.read_text();start=t.index('  begin=utc();t=time.monotonic();jobs=[]');end=t.index("  begin=utc();t=time.monotonic();p=run('baseline'",start)
t=t[:start]+"  assert len(list((B/'template/inputs/source_run/meshes').rglob('mesh.vol')))==3\n"+t[end:];p.write_text(t)
p=R/'deploy_new.py';t=p.read_text().replace("assert not list((B/'template/inputs/source_run/meshes').rglob('mesh.vol'))","audit=json.loads((B/'template/reference/INITIALIZATION_CHANGE.json').read_text())\nfor folder,h in audit['mesh_sha256'].items():\n assert hashlib.sha256((B/'template/inputs/source_run/meshes'/folder/'mesh.vol').read_bytes()).hexdigest()==h\n assert hashlib.sha256((Path(D['right_start_reference'])/'inputs/source_run/meshes'/folder/'mesh.vol').read_bytes()).hexdigest()==h")
t=t.replace('fresh_geometry_no_mesh_reuse=True','same_meshes_as_right_start=True');p.write_text(t)
for p in list(P.rglob('*.py'))+list(R.glob('*.py')):ast.parse(p.read_text(encoding='utf8'))
print(json.dumps(dict(directory=str(R),source_hashes_verified=len(manifest),mesh_sha256=meshes,all32_initial_vectors='(-1,0),strength1',main_magnets='unchanged'),indent=2))
