from pathlib import Path
import ast,copy,hashlib,json,shutil,datetime
W=Path(__file__).resolve().parent
S=W/'ec2_2d_z60_outer10_inner32_mean40_slope01_20261026'
R=W/'ec2_2d_z50_outer10_inner32_mean40_slope01_20261026'
R.mkdir(exist_ok=False)
P=R/'payload';shutil.copytree(S/'payload',P,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
for n in ['probe_existing_environment.py','remote.py','worker_supervisor.py','optimization_controller.py','deploy_new.py','compact_status.py','test_affine_objective.py']:
    shutil.copy2(S/n,R/n)
D=json.loads((S/'deployment.json').read_text());D['remote_base']=D['remote_base'].replace('z60','z50')
(R/'deployment.json').write_text(json.dumps(D,indent=2)+'\n')
c=json.loads((P/'config/case.json').read_text());old=copy.deepcopy(c)
c['ROI']['center_mm']=[0.,50.]
c['ROI']['height_reference'].update(distance_mm=50.,absolute_center_z_mm=50.,distance_above_magnet_top_mm=27.5)
c['display_name']='A80 inner32, outer10, ROI z50, mean40mT, affine slope weight0.1'
c['source_run']=str(S/'final_inner32_affine')
c['change_from_source']='Only fixed ROI center changes from yoke+60 to yoke+50mm; all-right strength1 initialization unchanged.'
for p in [P/'config/case.json',P/'inputs/source_run/config/case.json']:p.write_text(json.dumps(c,indent=2)+'\n')
assert all(c[k]==old[k] for k in ['geometry_mm','steel','magnet','angles','strengths','symmetry','numerics'])
o=json.loads((P/'config/optimization.json').read_text());o.update(ROI_center_z_mm=50.,objective_scaling='J/J_initial_z50; scale fixed after fresh baseline',created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),slope_weight_status='Unchanged lambda0.1 for requested repeat',initial_parameters=[1.]*16+[0.]*16,initial_solution='',objective_scale=None)
(P/'config/optimization.json').write_text(json.dumps(o,indent=2)+'\n')
for path in [P/'run_ec2.py',P/'code/case_spec.py']:
    t=path.read_text();assert '[0.,60.]' in t;t=t.replace('[0.,60.]','[0.,50.]');path.write_text(t)
path=P/'code/fixed_roi_contract.py';t=path.read_text();t=t.replace("return {'absolute_model_z':60.,'above_magnet_top':27.+60.}","case=json.loads((ROOT/'config/case.json').read_text()); z=case['ROI']['center_mm'][1]\n    top=max(v[1] for v in case['geometry_mm']['inner_centers_xz_mm'])+case['geometry_mm']['inner_size']/2\n    return {'absolute_model_z':z,'above_magnet_top':z-top}");path.write_text(t)
path=P/'code/plot_results.py';path.write_text(path.read_text().replace("xlabel='z60 optimization iteration'","xlabel=f'z{ROI_CENTER:g} optimization iteration'"))
path=R/'deploy_new.py';t=path.read_text().replace(",str(R/'timeline_origin.json')",'');path.write_text(t)
for path in P.rglob('*.py'):ast.parse(path.read_text(encoding='utf8'))
m=json.loads((S/'final_inner32_affine/FINAL_FILES_SHA256.json').read_text())
for n,v in m.items():assert hashlib.sha256((S/'final_inner32_affine'/n).read_bytes()).hexdigest()==v['sha256'],n
changes={n:dict(before=hashlib.sha256((S/'payload'/n).read_bytes()).hexdigest(),after=hashlib.sha256((P/n).read_bytes()).hexdigest()) for n in ['run_ec2.py','code/case_spec.py','code/fixed_roi_contract.py','code/plot_results.py','config/case.json','config/optimization.json','inputs/source_run/config/case.json']}
audit=dict(source=str(S),source_final_files_hash_verified=len(m),changed_files=changes,only_physical_change='ROI center z60 -> z50mm',geometry_and_materials_unchanged=True,initialization='All32 physical+x, strength1',mean_floor_T=.040,slope_weight=.1,keep_EC2_running=True,additional_timing_study_requested=False)
(R/'CASE_CHANGE_AUDIT.json').write_text(json.dumps(audit,indent=2)+'\n')
print(json.dumps(audit,indent=2))
