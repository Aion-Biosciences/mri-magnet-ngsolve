"""Reproduce in a new independent directory with the current Python environment."""
from pathlib import Path
import argparse,hashlib,json,shutil,subprocess,sys
ROOT=Path(__file__).resolve().parent
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--destination',type=Path,required=True);dest=parser.parse_args().destination.resolve()
    protected=Path(json.loads((ROOT/'verification/source_inventory_before.json').read_text(encoding='utf-8'))['source']).resolve()
    if dest.exists() or dest.is_relative_to(ROOT) or dest.is_relative_to(protected):raise ValueError('Use a new directory outside both the completed project and the protected D10 source')
    dest.mkdir(parents=True)
    for name in ['axisym.py','shape_adjoint.py','shape_safety.py','material_law.py','optimization_run.py','optimize_small.py','radial_regularization.py','run_regularized.py','study_d100.py','common_precision.py',
                 'conditions_roi20.py','run_roi20.py','validate_roi20.py','report_roi20.py','finalize_roi20.py','reproduce_roi20.py','test_roi20.py','test_optimization_stop.py','test_t8_parameterization.py','test_radial_regularization.py','test_material_law.py','requirements-lock.txt',
                 'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json','deliverables/00_ROI20_conditions.png','study/conditions.json','verification/conditions_visual_qa.json','verification/source_inventory_before.json','verification/preparation.json']:
        target=dest/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,target)
    for name in ['inputs/D100_H25_T8_ROI20_flat','baseline','calibration','sources','adjoint']:shutil.copytree(ROOT/name,dest/name)
    for name in ['logs','results']:(dest/name).mkdir()
    qa=json.loads((dest/'verification/conditions_visual_qa.json').read_text());assert hashlib.sha256((dest/'deliverables/00_ROI20_conditions.png').read_bytes()).hexdigest()==qa['sha256']
    def call(args,log):
        print('RUN',args,flush=True)
        with (dest/'logs'/log).open('w',encoding='utf-8') as f:subprocess.run([sys.executable]+args,cwd=dest,stdout=f,stderr=subprocess.STDOUT,check=True)
    call(['-m','pytest','-q','test_roi20.py','test_radial_regularization.py','test_optimization_stop.py','test_t8_parameterization.py','test_material_law.py','--junitxml=verification/tests.xml'],'tests.log')
    call(['run_roi20.py','optimize'],'optimization.log');call(['validate_roi20.py'],'validation.log');call(['finalize_roi20.py'],'final_checks.log');call(['report_roi20.py'],'report.log')
    print('Completed. Inspect the newly generated result figures before delivery:',dest,flush=True)
if __name__=='__main__':main()
