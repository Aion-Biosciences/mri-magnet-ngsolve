"""Rerun into a new folder; never overwrite this or protected H25 projects."""
from pathlib import Path
import argparse,hashlib,json,shutil,subprocess,sys,time
ROOT=Path(__file__).resolve().parent
def main():
    start=time.perf_counter();ap=argparse.ArgumentParser();ap.add_argument('--destination',type=Path,required=True);dest=ap.parse_args().destination.resolve()
    protected=[Path(v['source']).resolve() for v in json.loads((ROOT/'verification/protected_sources_before.json').read_text())]
    if dest.exists() or any(dest.is_relative_to(p) for p in [ROOT]+protected):raise ValueError('Use a new directory outside current and protected studies')
    dest.mkdir(parents=True)
    for p in ROOT.glob('*.py'):shutil.copyfile(p,dest/p.name)
    for n in ['requirements-lock.txt','README_H40_ja.txt','deliverables/SHAPE_GRADIENT_NEXT_STAGE.json','deliverables/00_h40_conditions.png','study/conditions.json','verification/conditions_visual_qa.json','verification/protected_sources_before.json','verification/preparation.json']:
        target=dest/n;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/n,target)
    for n in ['inputs/D100_H40_T8_ROI25_flat','calibration','baseline','sources','adjoint']:shutil.copytree(ROOT/n,dest/n)
    (dest/'logs').mkdir();(dest/'results').mkdir()
    if (ROOT/'results/common_precision_reference').exists():shutil.copytree(ROOT/'results/common_precision_reference',dest/'results/common_precision_reference')
    qa=json.loads((dest/'verification/conditions_visual_qa.json').read_text());assert hashlib.sha256((dest/'deliverables/00_h40_conditions.png').read_bytes()).hexdigest()==qa['sha256']
    prep=dest/'verification/preparation.json';v=json.loads(prep.read_text());v.update(wall_s=time.perf_counter()-start,reproduction_source=str(ROOT));prep.write_text(json.dumps(v,indent=2),encoding='utf-8')
    def call(args,log,check=True):
        print('RUN',args,flush=True)
        with (dest/'logs'/log).open('w',encoding='utf-8') as f:subprocess.run([sys.executable]+args,cwd=dest,stdout=f,stderr=subprocess.STDOUT,check=check)
    call(['-m','pytest','-q','test_h40.py','test_t8_parameterization.py','test_material_law.py','test_radial_regularization.py','test_optimization_stop.py','--junitxml=verification/tests.xml'],'tests.log')
    call(['run_h40.py'],'optimization.log')
    call(['validate_h40.py'],'validation.log',check=False)
    if not (dest/'study/final_summary.json').exists():raise RuntimeError('Base validation failed before saving its check results')
    for script,log in [('refine_h40_order.py','order_refinement.log'),('finalize_h40.py','final_checks.log'),('report_h40.py','report.log')]:call([script],log)
    print('Complete. Inspect newly rendered image pixels before Library saving:',dest,flush=True)
if __name__=='__main__':main()
