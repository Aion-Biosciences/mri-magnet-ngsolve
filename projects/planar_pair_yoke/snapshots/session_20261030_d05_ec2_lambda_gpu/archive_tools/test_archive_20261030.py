from pathlib import Path
import ast, datetime, hashlib, importlib.util, json, os, shutil, subprocess, sys
import numpy as np

W=Path(__file__).resolve().parent
S=W/'git_archive_20261030'
T=W/'git_light_tests_20261030_final'
assert not T.exists()
T.mkdir()
case='lambda_gpu_full40_20261030'
rel=Path('recovered/project/runs/lambda_gpu_full40_20261030')
original=W/case/rel
archived=S/'cases'/case/rel
run=T/'run'
for folder in ['code','config','results','output']:
    shutil.copytree(archived/folder,run/folder)
(run/'validation').mkdir()
env=os.environ.copy()
env.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
results=[]
for name in ['air_roi.py','validate_deliverables.py']:
    p=subprocess.run([sys.executable,'-B',str(run/'code'/name)],cwd=run,env=env,capture_output=True,text=True,encoding='utf-8',timeout=60)
    results.append({'test':name,'returncode':p.returncode,'stdout':p.stdout,'stderr':p.stderr})
    assert p.returncode==0,results[-1]
sys.path.insert(0,str(run/'code'))
from design3d import build,valid
from outer_geometry import LO,HI
from roi_objective import analyze
v=json.loads((run/'results/final_validation.json').read_text())
m=json.loads((run/'output/final_metrics.json').read_text())
template=json.loads((run/'config/geometry_template.json').read_text())
x=np.asarray(m['angles10_rad'])
assert valid(template,x)
c=build(template,x)
assert c['geometry_guard']['outer_remaining_thickness_mm']>=3
assert c['layout']['minimum_inner_clearance_mm']>=.5-1e-10
assert c['depth_mm']==60 and c['ROI']['width_mm']==15 and c['ROI']['thickness_mm']==3
assert len(c['magnets'])==20 and all(d['strength']==1 for d in c['magnets'].values())
for bound,sign in [(LO,-1),(HI,1)]:
    y=x.copy();y[-1]=bound+sign*1e-5
    assert not valid(template,y)
results.append({'test':'final physical geometry and outside-angle guard','passed':True,'minimum_gap_mm':c['layout']['minimum_inner_clearance_mm'],'remaining_yoke_mm':c['geometry_guard']['outer_remaining_thickness_mm']})
p5=original/'evaluations'/v['independent_checks']['p5']['source_folder'].split('/evaluations/')[-1]/'runs/state/ROI.npz'
q=np.load(p5)
print('ROI keys',q.files)
points=q['points_mm'];weights=q['weights'];B=q['B_T']
a=analyze(B,weights,points,.4)
errors={k:abs(a[k]-m[k]) for k in ['mean_mT','J','gx_T_m','gz_T_m','residual_RMS_ppm','total_RMS_ppm','weighted_RMS_ppm']}
assert max(errors.values())<1e-7,errors
for k in ['residual','total','slope']:
    assert abs(m[k+'_RMS_ppm']*1e-6*m['mean_mT']-m[k+'_RMS_mT'])<1e-12
assert abs(m['weighted_RMS_ppm']**2-(m['residual_RMS_ppm']**2+.4*m['slope_RMS_ppm']**2))<1e-5
results.append({'test':'recompute archived objective from original saved p5 ROI samples; no FEM','errors':errors,'ROI_source':str(p5),'ROI_sha256':hashlib.sha256(p5.read_bytes()).hexdigest(),'passed':True})
accept=json.loads((S/'cases/lambda_gpu_migration_20261030/recovered/CPU_GPU_acceptance.json').read_text())
assert accept['complete']
for k,e in accept['errors'].items():assert e<=accept['tolerances'][k]
for k,e in accept['gradient_errors'].items():assert e['relative_norm']<=accept['tolerances']['gradient_relative_norm']
results.append({'test':'stored CPU/GPU acceptance evidence matches declared tolerances; not a rerun','passed':True})
manifest=json.loads((S/'SOURCE_MANIFEST.json').read_text())
ext={};scanned=0
for e in manifest['files']:
    p=S/e['destination'];data=p.read_bytes()
    assert hashlib.sha256(data).hexdigest()==e['sha256']==hashlib.sha256(Path(e['source']).read_bytes()).hexdigest()
    suffix=p.suffix.lower();ext[suffix]=ext.get(suffix,0)+1
    if suffix=='.py':ast.parse(data.decode('utf-8-sig'),filename=str(p))
    if suffix=='.json':json.loads(data.decode('utf-8-sig'))
    if suffix=='.jsonl':
        for line in data.decode('utf-8-sig').splitlines():
            if line.strip():json.loads(line)
    scanned+=1
out={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'new_FEM_solves':0,'tests':results,'source_copy_hash_files':scanned,'source_copy_hash_match':True,'syntax_and_data_counts':ext,'originals_modified':False,'one_thread_BLAS':True}
(S/'ARCHIVE_TESTS.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
print(json.dumps(out,indent=2))
