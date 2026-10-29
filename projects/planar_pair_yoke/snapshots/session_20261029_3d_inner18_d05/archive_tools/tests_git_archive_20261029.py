from pathlib import Path
import json,shutil,subprocess,sys,os,hashlib,csv,datetime
import numpy as np
W=Path(__file__).resolve().parent
T=W/'git_light_tests_20261029';T.mkdir(exist_ok=False)
cases=['A80_main20x20_inner18_yoke12_3Dopt_depth60_ROIz40_mean28_20261029','A80_main20x20_inner18_yoke12_3Dopt_depth60_ROIz35_mean28_fromz40_20261029']
env=os.environ.copy();env.update(PYTHONUTF8='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
results=[]
for i,name in enumerate(cases):
 E=W/name/'ec2_return';d=T/name
 for folder in ['code','config','source','inputs_2d']:
  shutil.copytree(E/folder,d/folder,ignore=shutil.ignore_patterns('__pycache__'))
 (d/'validation').mkdir();(d/'baseline').mkdir()
 shutil.copy2(E/'baseline/case3d.json',d/'baseline/case3d.json')
 if i==1:shutil.copy2(E/'phase_archive/phase1/config/experiment.json',d/'config/experiment.json')
 for n in (['test_setup.py','test_linesearch_fix.py'] if i==0 else ['test_case_change.py','test_linesearch_fix.py']):
  r=subprocess.run([sys.executable,str(d/'code'/n)],cwd=d,env=env,capture_output=True,text=True,encoding='utf-8',timeout=90)
  results.append(dict(case=name,test=n,returncode=r.returncode,stdout=r.stdout,stderr=r.stderr));assert r.returncode==0,results[-1]
C=W/'catalog_main20x20_3D_20261029';rows=json.loads((C/'catalog_metrics.json').read_text(encoding='utf-8'));cc=[]
for c in rows:
 q=np.load(C/'data'/c['id']/'map.npz');x=q['x_mm'];z=q['z_mm'];b=q['B_T'];ix=np.argmin(abs(x));iz=np.argmin(abs(z-c['ROI_z_mm']));v=float(np.linalg.norm(b[iz,ix])*1000)
 assert abs(v-c['center_mT'])<1e-7
 for prefix in ['residual','total']:
  assert abs(c[prefix+'_RMS_ppm']*1e-6*c['mean_mT']-c[prefix+'_RMS_mT'])<1e-10
 cc.append(dict(id=c['id'],center_error_mT=v-c['center_mT']))
audit=json.loads((C/'source_hashes.json').read_text(encoding='utf-8'))
assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==a['sha256'] for p,a in audit.items())
D=W/'D05_axis_z30_50_20261029';ver=json.loads((D/'verification.json').read_text(encoding='utf-8'))
axis=np.genfromtxt(D/'D05_axis_z30_50.csv',delimiter=',',names=True,encoding='utf-8')
assert len(axis)==201
assert abs(float(axis['z_mm'][0])-30)<1e-12 and abs(float(axis['z_mm'][-1])-50)<1e-12
assert np.allclose(np.diff(axis['z_mm']),.1,rtol=0,atol=1e-12)
assert all(np.isfinite(axis[k]).all() for k in axis.dtype.names)
assert hashlib.sha256(Path(ver['source_axis']).read_bytes()).hexdigest()==ver['source_axis_sha256']
out=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),regression_tests=results,catalog_cards_checked=cc,catalog_sources_SHA256_match=True,D05_axis_samples=201,D05_range_mm=[30,50],D05_source_SHA256_match=True,new_FEM_solves=0,originals_written=False,threads=1,BLAS=1,full_optimization_repeated=False)
(W/'git_archive_tests_20261029.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
print(json.dumps(out,indent=2))
