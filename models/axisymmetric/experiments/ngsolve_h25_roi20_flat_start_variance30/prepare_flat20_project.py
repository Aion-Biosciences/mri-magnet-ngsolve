"""Independent D20 flat-start study, preserving completed D20 and D25 data."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,shutil,time
import numpy as np
SOURCE=Path(r'C:\dev\ngsolve_h25_roi20_radial_variance30')
SOURCE25=Path(r'C:\dev\ngsolve_h25_roi25_radial_variance30')
DEST=Path(r'C:\dev\ngsolve_h25_roi20_flat_start_variance30')
CASE='D100_H25_T8_ROI20_flat'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def write(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False),encoding='utf-8')
def inventory(root):return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob('*')) if p.is_file()}
def main():
    start=time.perf_counter()
    if DEST.exists():raise FileExistsError(DEST)
    prior=read(SOURCE/'study/final_summary.json');assert prior['validation_passed'] and prior['optimization']['optimizer_success']
    DEST.mkdir()
    for name in ['inputs','baseline','calibration','adjoint','sources','study','verification','results','deliverables','logs']:(DEST/name).mkdir()
    write(DEST/'verification/protected_sources_before.json',[{'source':str(p),'files':inventory(p)} for p in [SOURCE,SOURCE25]])
    core=['axisym.py','shape_adjoint.py','shape_safety.py','material_law.py','optimization_run.py','optimize_small.py','radial_regularization.py','run_regularized.py','study_d100.py','common_precision.py','test_optimization_stop.py','test_material_law.py','test_t8_parameterization.py','test_radial_regularization.py','requirements-lock.txt']
    for name in core:shutil.copyfile(SOURCE/name,DEST/name)
    for name in ['sources','adjoint','calibration']:shutil.copytree(SOURCE/name,DEST/name,dirs_exist_ok=True)
    shutil.copytree(SOURCE/'inputs'/CASE,DEST/'inputs'/CASE)
    shutil.copytree(SOURCE/'inputs/optimized_ROI20',DEST/'inputs/optimized_ROI20')
    shutil.copyfile(SOURCE/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json',DEST/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json')
    write(DEST/'baseline/previous_d20_final_summary.json',prior)
    previous={**prior['optimization'],'validation_passed':True,'fine_primary':next(v for v in prior['comparison_same_D20_ROI'] if v['case']=='optimized' and v['material']=='sensors2024')}
    write(DEST/'baseline/previous_d20_summary.json',previous)
    write(DEST/'baseline/selected_candidate.json',{'p_mm':[0.]*10,'source':'Perfectly flat t=8 mm; all deformation coefficients exactly zero.'})
    c=read(SOURCE/'study/conditions.json');c.update(initial_p_mm=[0.]*10,initial_source='Perfectly flat physical front z=0; all 10 deformation coefficients zero',
        comparison='Flat initial, previous D20 result started from D10 optimum, and new flat-start result, all in identical D20/T3/H25 ROI.',
        preparation_utc=datetime.now(timezone.utc).isoformat(),initial_thickness_variance_mm2=0.,
        lambda_recalibrated=False,initial_variance_zero_requires_no_recalibration=True)
    assert c['fixed_lambda']==0.003692780068052225
    write(DEST/'study/conditions.json',c)
    s=(SOURCE/'run_roi20.py').read_text(encoding='utf-8')
    s=s.replace('start from the completed D10 phase30','start from a perfectly flat 8 mm pole')
    s=s.replace("baseline/d10roi_phase30_summary.json","baseline/previous_d20_summary.json")
    s=s.replace("initial=np.array(previous['selected_p_mm'])","initial=np.zeros(10)")
    s=s.replace("make_case('previous30_at_ROI20',initial)","make_case('flat_initial',initial)")
    s=s.replace("'optimized_ROI20'","'optimized_flat_start'")
    s=s.replace('Completed D10 ROI phase30 best feasible shape','Perfectly flat, all shape coefficients zero')
    s=s.replace("    validate()","    assert np.array_equal(initial,np.zeros(10)) and shape_metrics(initial)['J_t']==0\n    validate()")
    (DEST/'run_flat20.py').write_text(s,encoding='utf-8')
    s=(SOURCE25/'continue_roi25.py').read_text(encoding='utf-8').replace('run_roi25','run_flat20').replace('D25','D20').replace('optimized_ROI25','optimized_flat_start').replace('optimized_stage1_ROI25','optimized_stage1_flat_start')
    (DEST/'continue_flat20.py').write_text(s,encoding='utf-8')
    s=(SOURCE25/'optimize_with_continuation.py').read_text(encoding='utf-8').replace('run_roi25.py','run_flat20.py').replace('continue_roi25.py','continue_flat20.py')
    (DEST/'optimize_flat20.py').write_text(s,encoding='utf-8')
    s=(SOURCE/'conditions_roi20.py').read_text(encoding='utf-8').replace('Initial: previous 30% selected shape','Initial: perfectly flat, all coefficients zero').replace('D20 ROI re-optimization','D20 ROI: flat-start re-optimization').replace('Inherited from previous 30% run; no recalibration.','Fixed inherited lambda; zero variance is not recalibrated.')
    (DEST/'conditions_flat20.py').write_text(s,encoding='utf-8')
    s=(SOURCE/'test_roi20.py').read_text(encoding='utf-8').replace('from run_roi20 import CASE','from run_flat20 import CASE').replace('baseline/d10roi_phase30_summary.json','baseline/previous_d20_summary.json')
    s=s.replace('initial_shape_is_previous_best','initial_shape_is_exactly_flat').replace("np.testing.assert_array_equal(c['initial_p_mm'],p['selected_p_mm'])","np.testing.assert_array_equal(c['initial_p_mm'],np.zeros(10))\n    from run_regularized import shape_metrics\n    stats=shape_metrics(np.zeros(10))\n    assert stats['J_t']==0 and stats['thickness_mean_mm']==8 and stats['min_thickness_mm']==8 and stats['max_thickness_mm']==8")
    (DEST/'test_flat20.py').write_text(s,encoding='utf-8')
    # Reuse only exact old D20 solutions, preserving every original byte.
    reused=[]
    for name in ['primary_coarse','primary_medium','primary_fine','sensitivity_medium','sensitivity_fine','primary_tight','primary_large_domain']:
        src=SOURCE/'results'/('optimized_'+name);dst=DEST/'results'/('previous_d20_'+name);shutil.copytree(src,dst)
        reused.append({'source':str(src),'destination':str(dst),'files':inventory(src),'kind':'independent physical mesh'})
    for mat in ['sensors2024','ma2015']:
        src=SOURCE/'results'/('common_optimized_'+mat);dst=DEST/'results'/('common_previous_d20_'+mat);shutil.copytree(src,dst)
        reused.append({'source':str(src),'destination':str(dst),'files':inventory(src),'kind':'identical saved fine reference mesh'})
    src=SOURCE/'results/common_precision_reference';dst=DEST/'results/common_precision_reference';shutil.copytree(src,dst)
    reused.append({'source':str(src),'destination':str(dst),'files':inventory(src),'kind':'canonical saved reference mesh'})
    write(DEST/'verification/reused_results.json',{'source_study':str(SOURCE),'source_validation_passed':True,'unchanged_D20_ROI_and_solver_conditions':True,'folders':reused})
    shutil.copyfile(Path(__file__),DEST/'prepare_flat20_project.py')
    write(DEST/'verification/preparation.json',{'wall_s':time.perf_counter()-start,'protected_source_counts':[len(v['files']) for v in read(DEST/'verification/protected_sources_before.json')],'fixed_lambda':c['fixed_lambda'],'initial_p_mm':[0.]*10})
    print(json.dumps({'project':str(DEST),'setup_s':time.perf_counter()-start,'initial':'exact flat','fixed_lambda':c['fixed_lambda'],'reused_old_D20_folders':len(reused)}))
if __name__=='__main__':main()
