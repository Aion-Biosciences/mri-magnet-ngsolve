"""Create an isolated D20 ROI study; never modify the completed D10 study."""
from pathlib import Path
from datetime import datetime,timezone
import csv,hashlib,json,shutil,sys,time
import numpy as np
from numpy.polynomial.legendre import leggauss

SOURCE=Path(r'C:\dev\ngsolve_h25_radial_variance_regularized')
DEST=Path(r'C:\dev\ngsolve_h25_roi20_radial_variance30')
CASE='D100_H25_T8_ROI20_flat'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def write(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False),encoding='utf-8')
def inventory(root):
    return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob('*')) if p.is_file()}
def main():
    start=time.perf_counter()
    if DEST.exists():raise FileExistsError(DEST)
    DEST.mkdir()
    for name in ['inputs','baseline','calibration','adjoint','sources','study','verification','results','deliverables','logs']:(DEST/name).mkdir()
    write(DEST/'verification/source_inventory_before.json',{'source':str(SOURCE),'files':inventory(SOURCE)})
    files=['axisym.py','shape_adjoint.py','shape_safety.py','material_law.py','optimization_run.py','optimize_small.py','radial_regularization.py',
           'run_regularized.py','study_d100.py','common_precision.py','test_optimization_stop.py','test_material_law.py','test_t8_parameterization.py','test_radial_regularization.py','requirements-lock.txt']
    for name in files:shutil.copyfile(SOURCE/name,DEST/name)
    for name in ['sources','adjoint','calibration']:shutil.copytree(SOURCE/name,DEST/name,dirs_exist_ok=True)
    shutil.copyfile(SOURCE/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json',DEST/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json')
    previous=read(SOURCE/'study/phase30/phase_summary.json')
    assert previous['optimizer_success'] and previous['validation_passed']
    write(DEST/'baseline/d10roi_phase30_summary.json',previous)
    write(DEST/'baseline/selected_candidate.json',{'p_mm':previous['selected_p_mm'],'source':'Completed D10 ROI phase30 best feasible total-objective shape','source_path':str(SOURCE/'study/phase30/phase_summary.json')})
    with (DEST/'calibration/lambda_candidates.csv').open(encoding='utf-8-sig') as f:
        lam=next(float(row['lambda_dimensionless']) for row in csv.DictReader(f) if float(row['regularizer_percent_of_current_JB'])==30)
    assert lam==previous['fixed_lambda']
    for name in ['run_regularized.py','study_d100.py','common_precision.py']:
        p=DEST/name;p.write_text(p.read_text(encoding='utf-8').replace('D100_H25_T8_flat',CASE),encoding='utf-8')
    p=DEST/'axisym.py';s=p.read_text(encoding='utf-8');old="near=ref.get('near_air_m',.09);rb=.008;zl=H-.004;zu=H+.004"
    assert s.count(old)==1;s=s.replace(old,"near=ref.get('near_air_m',.09);rb=float(ref.get('roi_refinement_radius_m',.008));zl=H-.004;zu=H+.004")
    p.write_text(s,encoding='utf-8')
    p=DEST/'test_t8_parameterization.py';s=p.read_text(encoding='utf-8').replace('50*np.pi)<2e-11','200*np.pi)<8e-11');p.write_text(s,encoding='utf-8')
    case=DEST/'inputs'/CASE;case.mkdir()
    shutil.copyfile(SOURCE/'inputs/D100_H25_T8_flat/initial_model.fem',case/'initial_model.fem')
    ref=read(SOURCE/'inputs/D100_H25_T8_flat/reference.json')
    ref.update(name=CASE,ROI_D_mm=20.,ROI_T_mm=3.,roi_refinement_radius_m=.013,
               provenance='D20 ellipsoidal fixed ROI. N40 material file only; generated sample CSV columns Br/Bz are placeholders, not FEMM results.')
    write(case/'reference.json',ref)
    for n in [24,96,192]:
        t,wt=leggauss(n);q,wq=leggauss(n);q=(q+1)/2;wq=wq/2;tt,qq=np.meshgrid(t,q,indexing='ij')
        r=10*np.sqrt((1-tt**2)*qq);z=25+1.5*tt;w=np.pi*100*1.5*(1-tt**2)*wt[:,None]*wq[None,:]
        assert abs(w.sum()-200*np.pi)<1e-10
        np.savetxt(case/f'femm_{n}.csv',np.c_[r.ravel(),z.ravel(),w.ravel(),np.zeros((n*n,2))],delimiter=',',header='r_mm,z_mm,weight_mm3,Br_T,Bz_T',comments='',fmt='%.17g')
    np.savetxt(case/'profile.csv',np.c_[np.linspace(0,50,49),np.zeros(49)],delimiter=',',header='r_mm,front_z_mm',comments='',fmt='%.17g')
    cond=read(SOURCE/'study/conditions.json')
    for name in ['sequence','initialization','actual_initial_coefficients_mm']:cond.pop(name,None)
    cond.update(ROI_D_mm=20.,ROI_T_mm=3.,initial_p_mm=previous['selected_p_mm'],initial_source='Completed previous D10 ROI phase30 best feasible shape',
                quadrature='Gauss t in [-1,1], q in [0,1]; r=10sqrt((1-t^2)q), z=25+1.5t, w=pi*100*1.5*(1-t^2)*wt*wq',
                mesh='Same material mesh sizes. ROI refinement cylinder radius expanded 8 to 13 mm to enclose the entire D20 ROI; z=21..29 mm. Fixed ROI is outside shape deformation support.',
                fixed_lambda=lam,lambda_recalibrated=False,
                comparison='Both previous D10-optimized shape and newly optimized shape are evaluated in identical D20 ROI; never interpret cross-ROI RMS as improvement.',
                objective='J_total=(RMS_ppm/100)^2+fixed_lambda*uniform_dr_R_variance_of_actual_thickness/(1mm)^2',
                optimizer={'method':'SLSQP','ftol':1e-9,'maxiter':120,'RMS_threshold_stop':False},
                preparation_utc=datetime.now(timezone.utc).isoformat())
    cond['regularization']['fixed_lambda']=lam;cond['regularization'].pop('fixed_lambda_by_phase',None)
    write(DEST/'study/conditions.json',cond)
    write(DEST/'verification/preparation.json',{'wall_s':time.perf_counter()-start,'source_file_count':len(read(DEST/'verification/source_inventory_before.json')['files']),'fixed_lambda':lam,'new_directory':str(DEST)})
    print(json.dumps({'project':str(DEST),'fixed_lambda':lam,'setup_s':time.perf_counter()-start}))
if __name__=='__main__':main()
