"""Create an independent D25 ROI run from the completed D20 study."""
from pathlib import Path
from datetime import datetime,timezone
import csv,hashlib,json,shutil,time,re
import numpy as np
from numpy.polynomial.legendre import leggauss

SOURCE=Path(r'C:\dev\ngsolve_h25_roi20_radial_variance30')
DEST=Path(r'C:\dev\ngsolve_h25_roi25_radial_variance30')
CASE='D100_H25_T8_ROI25_flat'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def write(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False),encoding='utf-8')
def transform(s):
    s=s.replace('roi20','roi25').replace('ROI20','ROI25').replace('D20','D25').replace('d20','d25')
    return re.sub(r'D10(?![0-9])','D20',s).replace('d10','d20')
def main():
    start=time.perf_counter()
    if DEST.exists():raise FileExistsError(DEST)
    prior=read(SOURCE/'study/final_summary.json');previous=prior['optimization']
    assert prior['validation_passed'] and previous['optimizer_success']
    assert prior['fixed_lambda']==0.003692780068052225
    DEST.mkdir()
    for name in ['inputs','baseline','calibration','adjoint','sources','study','verification','results','deliverables','logs']:(DEST/name).mkdir()
    inventory={str(p.relative_to(SOURCE)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(SOURCE.rglob('*')) if p.is_file()}
    write(DEST/'verification/source_inventory_before.json',{'source':str(SOURCE),'files':inventory})
    unchanged=['axisym.py','shape_adjoint.py','shape_safety.py','material_law.py','optimization_run.py','optimize_small.py','radial_regularization.py','test_optimization_stop.py','test_material_law.py','test_radial_regularization.py','requirements-lock.txt']
    for name in unchanged:shutil.copyfile(SOURCE/name,DEST/name)
    for name in ['run_regularized.py','study_d100.py','common_precision.py','conditions_roi20.py','run_roi20.py','validate_roi20.py','report_roi20.py','finalize_roi20.py','reproduce_roi20.py','test_roi20.py','audit_roi20_delivery.py','test_t8_parameterization.py']:
        (DEST/transform(name)).write_text(transform((SOURCE/name).read_text(encoding='utf-8')),encoding='utf-8')
    for name in ['sources','adjoint','calibration']:shutil.copytree(SOURCE/name,DEST/name,dirs_exist_ok=True)
    shutil.copyfile(SOURCE/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json',DEST/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json')
    # Preserve the full previous completed output and expose compatible baseline fields.
    write(DEST/'baseline/d20roi_final_summary.json',prior)
    baseline={**previous,'validation_passed':True,'fine_primary':next(r for r in prior['comparison_same_D20_ROI'] if r['case']=='optimized' and r['material']=='sensors2024')}
    write(DEST/'baseline/d20roi_phase30_summary.json',baseline)
    write(DEST/'baseline/selected_candidate.json',{'p_mm':previous['selected_p_mm'],'source':'Completed D20 ROI best feasible fixed-lambda shape','source_path':str(SOURCE/'study/optimization_summary.json')})
    with (DEST/'calibration/lambda_candidates.csv').open(encoding='utf-8-sig') as f:
        lam=next(float(row['lambda_dimensionless']) for row in csv.DictReader(f) if float(row['regularizer_percent_of_current_JB'])==30)
    assert lam==prior['fixed_lambda']
    case=DEST/'inputs'/CASE;case.mkdir();oldcase=SOURCE/'inputs/D100_H25_T8_ROI20_flat'
    shutil.copyfile(oldcase/'initial_model.fem',case/'initial_model.fem')
    ref=read(oldcase/'reference.json');ref.update(name=CASE,ROI_D_mm=25.,ROI_T_mm=3.,roi_refinement_radius_m=.013,
        provenance='D25 fixed spheroidal ROI. N40 source only; Br/Bz CSV zeros are placeholders, not FEMM analyses.')
    write(case/'reference.json',ref)
    for n in [24,96,192]:
        t,wt=leggauss(n);q,wq=leggauss(n);q=(q+1)/2;wq/=2;tt,qq=np.meshgrid(t,q,indexing='ij')
        r=12.5*np.sqrt((1-tt**2)*qq);z=25+1.5*tt;w=np.pi*12.5**2*1.5*(1-tt**2)*wt[:,None]*wq[None,:]
        assert abs(w.sum()-312.5*np.pi)<2e-10
        np.savetxt(case/f'femm_{n}.csv',np.c_[r.ravel(),z.ravel(),w.ravel(),np.zeros((n*n,2))],delimiter=',',header='r_mm,z_mm,weight_mm3,Br_T,Bz_T',comments='',fmt='%.17g')
    shutil.copyfile(oldcase/'profile.csv',case/'profile.csv')
    cond=read(SOURCE/'study/conditions.json')
    cond.update(ROI_D_mm=25.,initial_p_mm=previous['selected_p_mm'],initial_source='Completed D20 ROI best feasible fixed-lambda shape',
        quadrature='Gauss t in [-1,1], q in [0,1]; r=12.5sqrt((1-t^2)q), z=25+1.5t, w=pi*156.25*1.5*(1-t^2)*wt*wq',
        mesh='Unchanged D20 mesh settings, including ROI refinement cylinder radius 13 mm and z=21..29 mm. Encloses the complete D25 ROI, with zero displacement throughout ROI.',
        fixed_lambda=lam,lambda_recalibrated=False,
        comparison='Previous D20-optimized shape and new shape are evaluated in the identical D25/T3/H25 ROI. No cross-ROI RMS improvement claim.',
        preparation_utc=datetime.now(timezone.utc).isoformat())
    write(DEST/'study/conditions.json',cond)
    replacements={
      'run_roi25.py':[("cond['ROI_D_mm']==20","cond['ROI_D_mm']==25"),('ROI_D_mm=20','ROI_D_mm=25')],
      'conditions_roi25.py':[('Ellipse((0,25),20,3','Ellipse((0,25),25,3'),("(9,25),(22,35)","(11,25),(25,35)"),('Initial: previous 30% selected shape','Initial: completed D20 selected shape')],
      'test_t8_parameterization.py':[('200*np.pi)<8e-11','312.5*np.pi)<2e-10')],
      'test_roi25.py':[('9.9<r.max()<10','12.3<r.max()<12.5'),('(r/10)**2','(r/12.5)**2'),('200*np.pi','312.5*np.pi'),('approx(40,','approx(62.5,'),('.00999,.01299','.00999,.01249,.01299')],
      'report_roi25.py':[('Previous 30% shape at D25 ROI','D20-selected shape at D25 ROI'),('Ellipse((0,25),20,3','Ellipse((0,25),25,3'),("text(13,25","text(15,25"),('ox=10*np.cos(theta)','ox=12.5*np.cos(theta)'),('xlim=(0,10)','xlim=(0,12.5)')],
      'finalize_roi25.py':[("assert any(c['rms_ppm']<100 for c in opt['history'][:-1])","assert opt['settings']['RMS_threshold_stop'] is False")]
    }
    for name,pairs in replacements.items():
        p=DEST/name;s=p.read_text(encoding='utf-8')
        for old,new in pairs:
            assert old in s,(name,old);s=s.replace(old,new)
        p.write_text(s,encoding='utf-8')
    shutil.copyfile(Path(__file__),DEST/'prepare_roi25_project.py')
    write(DEST/'verification/preparation.json',{'wall_s':time.perf_counter()-start,'source_file_count':len(inventory),'fixed_lambda':lam,'new_directory':str(DEST)})
    print(json.dumps({'project':str(DEST),'fixed_lambda':lam,'setup_s':time.perf_counter()-start,'source_files':len(inventory)}))
if __name__=='__main__':main()
