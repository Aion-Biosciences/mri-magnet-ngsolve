"""Reproduce sequentially in a new directory, leaving completed artifacts intact."""
from pathlib import Path
import argparse,shutil,subprocess,sys,json
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parent
def main():
    p=argparse.ArgumentParser();p.add_argument('--destination',type=Path,required=True);args=p.parse_args();dest=args.destination.resolve()
    if dest.exists():raise FileExistsError('Destination must be new')
    if dest.is_relative_to(ROOT):raise ValueError('Destination must be outside the completed project')
    dest.mkdir(parents=True)
    files=['axisym.py','shape_adjoint.py','shape_safety.py','material_law.py','optimization_run.py','optimize_small.py','study_d100.py',
           'radial_regularization.py','run_regularized.py','common_precision.py','report_regularized.py','finalize_regularized.py',
           'reproduce_regularized.py','test_radial_regularization.py','test_optimization_stop.py','test_t8_parameterization.py','test_material_law.py',
           'requirements-lock.txt','deliverables/SHAPE_GRADIENT_NEXT_STAGE.json','study/conditions.json','verification/source_inventory_before.json']
    for rel in files:
        target=dest/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/rel,target)
    for rel in ['inputs/D100_H25_T8_flat','baseline','calibration','adjoint','sources']+[f'results/baseline_{x}' for x in ['primary_medium','primary_fine','sensitivity_medium','sensitivity_fine']]:
        shutil.copytree(ROOT/rel,dest/rel)
    for folder in ['logs','verification','study','deliverables']:(dest/folder).mkdir(exist_ok=True)
    def call(arguments,log):
        print('RUN',arguments,flush=True)
        with (dest/'logs'/log).open('w',encoding='utf-8') as f:subprocess.run([sys.executable]+arguments,cwd=dest,stdout=f,stderr=subprocess.STDOUT,check=True)
    call(['-m','pytest','-q','test_radial_regularization.py','test_optimization_stop.py','test_t8_parameterization.py','test_material_law.py','--junitxml=verification/tests.xml'],'tests.log')
    call(['run_regularized.py','validate'],'combined_gradient_validation.log')
    call(['run_regularized.py','10'],'phase10.log')
    summary=json.loads((dest/'study/phase10/phase_summary.json').read_text())
    print('10% COMPLETE BEFORE STARTING 30%',json.dumps({k:summary[k] for k in ['shape','fine_primary','fine_primary_J_total','stop_reason','timing_s']},indent=2),flush=True)
    (dest/'study/phase10_reported.json').write_text(json.dumps({'reported_to':'stdout','utc':datetime.now(timezone.utc).isoformat()}),encoding='utf-8')
    call(['run_regularized.py','30'],'phase30.log');call(['finalize_regularized.py'],'final_checks.log');call(['report_regularized.py'],'report.log')
    print('Reproduction complete. Visually inspect the new figures before delivery:',dest,flush=True)
if __name__=='__main__':main()
