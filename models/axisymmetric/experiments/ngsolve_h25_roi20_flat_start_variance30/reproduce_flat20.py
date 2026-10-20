"""Reproduce into a new directory, keeping both prior studies protected."""
from pathlib import Path
import argparse,hashlib,json,shutil,subprocess,sys,time
ROOT=Path(__file__).resolve().parent
def main():
    start=time.perf_counter();parser=argparse.ArgumentParser();parser.add_argument('--destination',required=True,type=Path);dest=parser.parse_args().destination.resolve()
    protected=[Path(v['source']).resolve() for v in json.loads((ROOT/'verification/protected_sources_before.json').read_text(encoding='utf-8'))]
    if dest.exists() or any(dest.is_relative_to(p) for p in [ROOT]+protected):raise ValueError('Use a new directory outside the current and protected completed studies')
    dest.mkdir(parents=True)
    files=['axisym.py','shape_adjoint.py','shape_safety.py','material_law.py','optimization_run.py','optimize_small.py','radial_regularization.py','run_regularized.py','study_d100.py','common_precision.py',
        'run_flat20.py','continue_flat20.py','optimize_flat20.py','conditions_flat20.py','validate_flat20.py','validate_with_refinement.py','refine_flat20_validation.py','assess_initial_dependence.py','finalize_flat20.py','report_flat20.py','report_content_flat20.py','reproduce_flat20.py','audit_flat20_delivery.py','README_flat20_ja.txt',
        'test_flat20.py','test_optimization_stop.py','test_t8_parameterization.py','test_radial_regularization.py','test_material_law.py','requirements-lock.txt',
        'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json','deliverables/00_flat20_conditions.png','study/conditions.json','verification/conditions_visual_qa.json','verification/protected_sources_before.json','verification/preparation.json','verification/reused_results.json']
    for name in files:
        target=dest/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,target)
    for name in ['inputs/D100_H25_T8_ROI20_flat','inputs/optimized_ROI20','baseline','calibration','sources','adjoint']:shutil.copytree(ROOT/name,dest/name)
    (dest/'logs').mkdir();(dest/'results').mkdir()
    reused=json.loads((ROOT/'verification/reused_results.json').read_text(encoding='utf-8'))
    for item in reused['folders']:
        name=Path(item['destination']).name;shutil.copytree(ROOT/'results'/name,dest/'results'/name)
    qa=json.loads((dest/'verification/conditions_visual_qa.json').read_text());assert hashlib.sha256((dest/'deliverables/00_flat20_conditions.png').read_bytes()).hexdigest()==qa['sha256']
    prep_path=dest/'verification/preparation.json';prep=json.loads(prep_path.read_text())
    shutil.copyfile(prep_path,dest/'verification/source_preparation.json')
    prep.update(wall_s=time.perf_counter()-start,reproduction_source=str(ROOT))
    prep_path.write_text(json.dumps(prep,indent=2),encoding='utf-8')
    def call(args,log):
        print('RUN',args,flush=True)
        with (dest/'logs'/log).open('w',encoding='utf-8') as f:subprocess.run([sys.executable]+args,cwd=dest,stdout=f,stderr=subprocess.STDOUT,check=True)
    call(['-m','pytest','-q','test_flat20.py','test_radial_regularization.py','test_optimization_stop.py','test_t8_parameterization.py','test_material_law.py','--junitxml=verification/tests.xml'],'tests.log')
    call(['optimize_flat20.py'],'optimization.log');call(['validate_with_refinement.py'],'validation.log');call(['assess_initial_dependence.py'],'initial_dependence.log');call(['finalize_flat20.py'],'final_checks.log');call(['report_flat20.py'],'report.log')
    print('Completed. Inspect newly rendered image pixels before delivery:',dest,flush=True)
if __name__=='__main__':main()
