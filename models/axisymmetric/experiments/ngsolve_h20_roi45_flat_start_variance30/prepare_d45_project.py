from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,shutil,time
import numpy as np
from numpy.polynomial.legendre import leggauss
SOURCE=Path(r'C:\dev\ngsolve_h20_roi35_flat_start_variance30')
DEST=Path(r'C:\dev\ngsolve_h20_roi45_flat_start_variance30')
CASE='D100_H20_T8_ROI45_flat'
PROTECTED=[SOURCE]+[Path(v['source']) for v in json.loads((SOURCE/'verification/protected_sources_before.json').read_text())]
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2),encoding='utf-8')
def inventory(p):return {str(q.relative_to(p)):hashlib.sha256(q.read_bytes()).hexdigest() for q in p.rglob('*') if q.is_file()}
def adapt(s):return s.replace('run_h20','run_d45').replace('gradient_h20','gradient_d45').replace('validate_h20','validate_d45').replace('D35','D45').replace('ROI35','ROI45').replace('roi35','roi45')
def main():
    start=time.perf_counter();assert load(SOURCE/'study/final_summary.json')['validation_passed']
    if DEST.exists():raise FileExistsError(DEST)
    DEST.mkdir()
    for name in ['inputs','baseline','calibration','sources','study','verification','results','deliverables','logs']:(DEST/name).mkdir()
    write(DEST/'verification/protected_sources_before.json',[{'source':str(p),'files':inventory(p)} for p in PROTECTED])
    core=['axisym.py','shape_adjoint.py','shape_safety.py','material_law.py','optimization_run.py','optimize_small.py','radial_regularization.py','test_optimization_stop.py','test_material_law.py','test_radial_regularization.py','requirements-lock.txt']
    for n in core:shutil.copyfile(SOURCE/n,DEST/n)
    for n in ['calibration','sources','adjoint']:shutil.copytree(SOURCE/n,DEST/n,dirs_exist_ok=True)
    shape=load(SOURCE/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json');shape['parameterization']['physical_geometry']=shape['parameterization']['physical_geometry'].replace('D35','D45');write(DEST/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json',shape)
    write(DEST/'baseline/selected_candidate.json',{'p_mm':[0.]*10,'source':'Exactly flat t=8 mm; prior D35 is a comparison only, never the optimization initialization.'})
    previous=load(SOURCE/'study/optimization_summary.json')
    write(DEST/'baseline/previous_D35.json',{'p_mm':previous['selected_p_mm'],'source_project':str(SOURCE),'source_ROI_D_mm':35,'evaluation_ROI_D_mm':45,'source_summary_sha256':hashlib.sha256((SOURCE/'study/final_summary.json').read_bytes()).hexdigest(),'role':'Frozen prior D35 optimized shape, reevaluated at D45; not a starting guess.'})
    old=SOURCE/'inputs/D100_H20_T8_ROI35_flat';case=DEST/'inputs'/CASE;case.mkdir()
    for n in ['initial_model.fem','profile.csv']:shutil.copyfile(old/n,case/n)
    ref=load(old/'reference.json');ref.update(name=CASE,ROI_D_mm=45.,roi_refinement_radius_m=.023,provenance='D45/T3/H20 quadrature and expanded air refinement. FEM file supplies N40 material only; CSV Br/Bz zeros are placeholders, not FEMM solutions.');write(case/'reference.json',ref)
    for n in [24,48,96,192,384]:
        t,wt=leggauss(n);q,wq=leggauss(n);q=(q+1)/2;wq/=2;tt,qq=np.meshgrid(t,q,indexing='ij')
        r=22.5*np.sqrt((1-tt**2)*qq);z=20+1.5*tt;w=np.pi*506.25*1.5*(1-tt**2)*wt[:,None]*wq[None,:]
        assert abs(w.sum()-1012.5*np.pi)<6e-10
        np.savetxt(case/f'femm_{n}.csv',np.c_[r.ravel(),z.ravel(),w.ravel(),np.zeros((n*n,2))],delimiter=',',header='r_mm,z_mm,weight_mm3,Br_T,Bz_T',comments='',fmt='%.17g')
    c=load(SOURCE/'study/conditions.json');c.update(ROI_D_mm=45.,initial_p_mm=[0.]*10,baseline_flat_initial_p_mm=[0.]*10,sampling_n=[24,48,96,192,384],quadrature='Gauss t,q: r=22.5sqrt((1-t^2)q), z=20+1.5t; w=pi*506.25*1.5*(1-t^2)*wt*wq',mesh='ROI air cylinder r<=23 mm, z=16..24 mm; fixed physical ROI has zero shape displacement.',comparison='Flat initial, frozen prior D35 optimized shape, and new optimized shape at identical D45/T3/H20 points; same final reference mesh/order/domain.',finite_air_L_m=[4.8,9.6,19.2],optimization_air_L_m=4.8,planned_final_comparison_L_m=9.6,comparison_reference_ROI_D_mm=35,prior_shape_is_initial_guess=False,preparation_utc=datetime.now(timezone.utc).isoformat())
    assert c['fixed_lambda']==.003692780068052225 and not c['lambda_recalibrated'];write(DEST/'study/conditions.json',c)
    write(DEST/'study/numerical_settings.json',{'optimization_n':96,'minimum_optimization_n':96,'preflight_required':True,'quadrature_RMS_tolerance_ppm':.01,'fine_n':192,'reference_n':384})
    for source,target in [('run_regularized.py','run_regularized.py'),('run_h20.py','run_d45.py'),('common_precision.py','common_precision.py'),('gradient_h20.py','gradient_d45.py'),('study_d100.py','study_d100.py')]:
        s=adapt((SOURCE/source).read_text(encoding='utf-8')).replace("c['ROI_D_mm']==35","c['ROI_D_mm']==45").replace('ROI_D_mm=35','ROI_D_mm=45')
        if target=='run_d45.py':
            s=s.replace('import copy,json,shutil,time','import copy,json,shutil,time,itertools').replace('for stage in range(1,5):','for stage in itertools.count(1):')
            s=s.replace("if not opt['optimizer_success']:raise RuntimeError('Four iteration-limited stages retained; convergence not established')","assert opt['optimizer_success']")
        if target=='gradient_d45.py':s=s.replace('default_rng(3520)','default_rng(4520)')
        (DEST/target).write_text(s,encoding='utf-8')
    s=(SOURCE/'test_t8_parameterization.py').read_text(encoding='utf-8').replace('612.5*np.pi','1012.5*np.pi');(DEST/'test_t8_parameterization.py').write_text(s,encoding='utf-8')
    s=adapt((SOURCE/'conditions_h20.py').read_text(encoding='utf-8')).replace('Ellipse((0,20),35,3','Ellipse((0,20),45,3').replace('(15,20),(30,35)','(20,20),(31,35)').replace('00_h20_conditions.png','00_d45_h20_conditions.png').replace('Compare flat / final at the SAME D45 / H20 ROI.','Compare flat / prior D35 / final at the SAME D45 ROI.').replace('Finite air L = 4.8 m; check L = 9.6 m.','Search L=4.8 m; final L=9.6 m, check 19.2 m.')
    (DEST/'conditions_d45.py').write_text(s,encoding='utf-8')
    for n in ['preflight_d45.py','test_d45.py']:shutil.copyfile(Path(__file__).parent/n,DEST/n)
    shutil.copyfile(Path(__file__),DEST/Path(__file__).name)
    write(DEST/'verification/preparation.json',{'wall_s':time.perf_counter()-start,'source':str(SOURCE),'new_directory':str(DEST),'protected_source_counts':[len(v['files']) for v in load(DEST/'verification/protected_sources_before.json')],'measured_scope':'Directory creation, source/data copying, quadrature generation, and preservation hashes only; not total manual setup time.'})
    for p in DEST.glob('*.py'):compile(p.read_text(encoding='utf-8'),str(p),'exec')
    print(json.dumps({'project':str(DEST),'setup_s':time.perf_counter()-start}))
if __name__=='__main__':main()
