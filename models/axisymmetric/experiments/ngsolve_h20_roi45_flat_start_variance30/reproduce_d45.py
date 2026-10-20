"""Reproduce in a new directory, preserving all prior D35/H25/H40 work."""
from pathlib import Path
import argparse,hashlib,json,shutil,subprocess,sys,time
ROOT=Path(__file__).resolve().parent
def main():
    start=time.perf_counter();ap=argparse.ArgumentParser();ap.add_argument('--destination',type=Path,required=True);dest=ap.parse_args().destination.resolve()
    protected=[Path(v['source']).resolve() for v in json.loads((ROOT/'verification/protected_sources_before.json').read_text())]
    if dest.exists() or any(dest.is_relative_to(p) for p in [ROOT]+protected):raise ValueError('Use a new directory outside current and protected projects')
    dest.mkdir(parents=True)
    for p in ROOT.glob('*.py'):shutil.copyfile(p,dest/p.name)
    for n in ['requirements-lock.txt','README_D45_ja.txt','deliverables/SHAPE_GRADIENT_NEXT_STAGE.json','deliverables/NEXT_STAGE_GRADIENT_PLAN.json','deliverables/00_d45_h20_conditions.png','study/conditions.json','study/numerical_settings.json','verification/conditions_visual_qa.json','verification/protected_sources_before.json','verification/preparation.json']:
        target=dest/n;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/n,target)
    for n in ['inputs/D100_H20_T8_ROI45_flat','calibration','baseline','sources','adjoint']:shutil.copytree(ROOT/n,dest/n)
    (dest/'logs').mkdir();(dest/'results').mkdir()
    for ref in (ROOT/'results').glob('common_precision_reference_L*'):shutil.copytree(ref,dest/'results'/ref.name)
    qa=json.loads((dest/'verification/conditions_visual_qa.json').read_text());assert hashlib.sha256((dest/'deliverables/00_d45_h20_conditions.png').read_bytes()).hexdigest()==qa['sha256']
    prep=dest/'verification/preparation.json';v=json.loads(prep.read_text());v.update(wall_s=time.perf_counter()-start,reproduction_source=str(ROOT));prep.write_text(json.dumps(v,indent=2),encoding='utf-8')
    def call(args,log):
        print('RUN',args,flush=True)
        with (dest/'logs'/log).open('w',encoding='utf-8') as f:subprocess.run([sys.executable]+args,cwd=dest,stdout=f,stderr=subprocess.STDOUT,check=True)
    call(['preflight_d45.py'],'initial_quadrature.log')
    call(['-m','pytest','-q','test_d45.py','test_t8_parameterization.py','test_material_law.py','test_radial_regularization.py','test_optimization_stop.py','--junitxml=verification/tests.xml'],'tests.log')
    for script,log in [('run_d45.py','optimization.log'),('validate_d45.py','validation.log'),('finalize_d45.py','final_checks.log'),('report_d45.py','report.log')]:call([script],log)
    print('Inspect actual image pixels before Library saving:',dest,flush=True)
if __name__=='__main__':main()
