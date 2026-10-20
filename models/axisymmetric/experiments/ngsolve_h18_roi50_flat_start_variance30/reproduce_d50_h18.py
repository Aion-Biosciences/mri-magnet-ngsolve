"""Reproduce in a new directory, preserving all prior D45/H25/H40 work."""
from pathlib import Path
import os,argparse,hashlib,json,shutil,subprocess,sys,time
ROOT=Path(__file__).resolve().parent
def main():
    os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
    start=time.perf_counter();ap=argparse.ArgumentParser();ap.add_argument('--destination',type=Path,required=True);dest=ap.parse_args().destination.resolve()
    protected=[Path(v['source']).resolve() for v in json.loads((ROOT/'verification/protected_sources_before.json').read_text())]
    if dest.exists() or any(dest.is_relative_to(p) for p in [ROOT]+protected):raise ValueError('Use a new directory outside current and protected projects')
    dest.mkdir(parents=True)
    for p in ROOT.glob('*.py'):shutil.copyfile(p,dest/p.name)
    for n in ['requirements-lock.txt','README_D50_ja.txt','deliverables/SHAPE_GRADIENT_NEXT_STAGE.json','deliverables/NEXT_STAGE_GRADIENT_PLAN.json','deliverables/00_d50_h18_conditions.png','study/conditions.json','study/numerical_settings.json','verification/conditions_visual_qa.json','verification/protected_sources_before.json','verification/preparation.json']:
        target=dest/n;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/n,target)
    for n in ['inputs/D100_H18_T8_ROI50_flat','calibration','baseline','sources','adjoint']:shutil.copytree(ROOT/n,dest/n)
    (dest/'logs').mkdir();(dest/'results').mkdir()
    for ref in (ROOT/'results').glob('common_precision_reference_L*'):shutil.copytree(ref,dest/'results'/ref.name)
    qa=json.loads((dest/'verification/conditions_visual_qa.json').read_text());assert hashlib.sha256((dest/'deliverables/00_d50_h18_conditions.png').read_bytes()).hexdigest()==qa['sha256']
    prep=dest/'verification/preparation.json';v=json.loads(prep.read_text());v.update(wall_s=time.perf_counter()-start,reproduction_source=str(ROOT));prep.write_text(json.dumps(v,indent=2),encoding='utf-8')
    def call(args,log):
        print('RUN',args,flush=True)
        with (dest/'logs'/log).open('w',encoding='utf-8') as f:subprocess.run([sys.executable]+args,cwd=dest,creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS if os.name=='nt' else 0,stdout=f,stderr=subprocess.STDOUT,check=True)
    call(['preflight_d50_h18.py'],'initial_quadrature.log')
    call(['-m','pytest','-q','test_d50_h18.py','test_t8_parameterization.py','test_material_law.py','test_radial_regularization.py','test_optimization_stop.py','--junitxml=verification/tests.xml'],'tests.log')
    for script,log in [('resource_driver.py','optimization.log'),('validate_d50_h18.py','validation.log'),('supplement_d50_tolerance.py','sensitivity_tolerance.log'),('finalize_d50_h18.py','final_checks.log'),('report_d50_h18.py','report.log')]:call([script],log)
    print('Inspect actual image pixels before Library saving:',dest,flush=True)
if __name__=='__main__':main()
