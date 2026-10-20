from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,shutil,time
import numpy as np
from numpy.polynomial.legendre import leggauss
SOURCE=Path(r'C:\dev\ngsolve_h25_roi20_flat_start_variance30')
DEST=Path(r'C:\dev\ngsolve_h40_roi25_flat_start_variance30')
CASE='D100_H40_T8_ROI25_flat'
PROTECTED=[SOURCE,Path(r'C:\dev\ngsolve_h25_roi20_radial_variance30'),Path(r'C:\dev\ngsolve_h25_roi25_radial_variance30')]
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def write(p,v):p.write_text(json.dumps(v,indent=2),encoding='utf-8')
def inventory(p):return {str(q.relative_to(p)):hashlib.sha256(q.read_bytes()).hexdigest() for q in p.rglob('*') if q.is_file()}
def main():
    start=time.perf_counter()
    if DEST.exists():raise FileExistsError(DEST)
    assert read(SOURCE/'study/final_summary.json')['validation_passed']
    DEST.mkdir()
    for n in ['inputs','baseline','calibration','sources','study','verification','results','deliverables','logs']:(DEST/n).mkdir()
    write(DEST/'verification/protected_sources_before.json',[{'source':str(p),'files':inventory(p)} for p in PROTECTED])
    core=['axisym.py','shape_adjoint.py','shape_safety.py','material_law.py','optimization_run.py','optimize_small.py','radial_regularization.py','test_optimization_stop.py','test_material_law.py','test_radial_regularization.py','requirements-lock.txt']
    for n in core:shutil.copyfile(SOURCE/n,DEST/n)
    for n in ['calibration','sources','adjoint']:shutil.copytree(SOURCE/n,DEST/n,dirs_exist_ok=True)
    cfg=read(SOURCE/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json')
    write(DEST/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json',{'role':'Inherited parameterization ONLY. Current conditions are in study/conditions.json.','parameterization':cfg['parameterization']})
    write(DEST/'baseline/selected_candidate.json',{'p_mm':[0.]*10,'source':'Exact flat t=8 mm; no H25 shape used as starting values.'})
    case=DEST/'inputs'/CASE;case.mkdir();old=SOURCE/'inputs/D100_H25_T8_ROI20_flat'
    shutil.copyfile(old/'initial_model.fem',case/'initial_model.fem');shutil.copyfile(old/'profile.csv',case/'profile.csv')
    ref=read(old/'reference.json');ref.update(name=CASE,H_mm=40.,ROI_D_mm=25.,ROI_T_mm=3.,roi_refinement_radius_m=.013,provenance='New D25/T3/H40 quadrature. FEM file is N40 material source only; Br/Bz columns are placeholders, not FEMM solutions.')
    write(case/'reference.json',ref)
    for n in [24,96,192]:
        t,wt=leggauss(n);q,wq=leggauss(n);q=(q+1)/2;wq/=2;tt,qq=np.meshgrid(t,q,indexing='ij')
        r=12.5*np.sqrt((1-tt**2)*qq);z=40+1.5*tt;w=np.pi*156.25*1.5*(1-tt**2)*wt[:,None]*wq[None,:]
        assert abs(w.sum()-312.5*np.pi)<2e-10
        np.savetxt(case/f'femm_{n}.csv',np.c_[r.ravel(),z.ravel(),w.ravel(),np.zeros((n*n,2))],delimiter=',',header='r_mm,z_mm,weight_mm3,Br_T,Bz_T',comments='',fmt='%.17g')
    cond=read(SOURCE/'study/conditions.json');cond.update(H_mm=40.,H_reference='Initial flat pole front / fixed outer-front z=0. ROI is fixed in physical coordinates.',ROI_D_mm=25.,initial_p_mm=[0.]*10,
        initial_source='Exactly flat t=8 mm, all ten coefficients zero',quadrature='Gauss t,q; r=12.5sqrt((1-t^2)q), z=40+1.5t, w=pi*156.25*1.5*(1-t^2)*wt*wq',
        mesh='Unchanged material sizes; refined ROI air cylinder r<=13 mm, z=36..44 mm. New H40 mesh generated; shape displacement is zero in ROI.',
        comparison='Flat initial and final shape, both at identical D25/T3/H40 ROI and identical fine reference mesh.',preparation_utc=datetime.now(timezone.utc).isoformat())
    assert cond['fixed_lambda']==.003692780068052225 and not cond['lambda_recalibrated']
    write(DEST/'study/conditions.json',cond)
    s=(SOURCE/'run_regularized.py').read_text(encoding='utf-8').split('\ndef make_case(')[0].replace('D100_H25_T8_ROI20_flat',CASE)
    (DEST/'run_regularized.py').write_text(s,encoding='utf-8')
    s=(SOURCE/'common_precision.py').read_text().split('\ndef evaluate_phase(')[0].replace('D100_H25_T8_ROI20_flat',CASE).replace('C,25.)','C,40.)')
    (DEST/'common_precision.py').write_text(s,encoding='utf-8')
    (DEST/'study_d100.py').write_text("from shape_adjoint import Model\nfrom material_law import SteelLaw\nCASE='"+CASE+"';R=50.;H=40.;L=4.8;T=8.;BOX=4.5\ndef make_model(mat='sensors2024',**kw):return Model(case_name=CASE,L=L,steel_law=SteelLaw(mat),**kw)\n",encoding='utf-8')
    s=(SOURCE/'test_t8_parameterization.py').read_text().replace('H_mm=25','H_mm=40').replace('H_mm=25.','H_mm=40.').replace("'H_mm':25","'H_mm':40").replace("data['z_mm']-25","data['z_mm']-40").replace('200*np.pi)<8e-11','312.5*np.pi)<2e-10')
    (DEST/'test_t8_parameterization.py').write_text(s,encoding='utf-8')
    s=(SOURCE/'conditions_flat20.py').read_text().replace('D20','D25').replace('H25','H40').replace('00_flat20','00_h40').replace('Ellipse((0,25),20,3','Ellipse((0,40),25,3').replace('(9,25),(22,35)','(11,40),(27,50)').replace('(0,25),arrowprops','(0,40),arrowprops').replace("text(-3,15","text(-3,22").replace('ylim=(-32,43)','ylim=(-32,58)').replace('Compare flat / prior / new at the SAME D25 ROI.','Compare flat / final at the SAME D25 / H40 ROI.').replace('D25 ROI: flat-start re-optimization','D25 / H40: flat-start optimization')
    (DEST/'conditions_h40.py').write_text(s,encoding='utf-8')
    for n in ['run_h40.py','test_h40.py']:shutil.copyfile(Path(__file__).parent/n,DEST/n)
    shutil.copyfile(Path(__file__),DEST/Path(__file__).name)
    write(DEST/'verification/preparation.json',{'wall_s':time.perf_counter()-start,'new_directory':str(DEST),'protected_source_counts':[len(v['files']) for v in read(DEST/'verification/protected_sources_before.json')],'source':str(SOURCE),'fixed_lambda':cond['fixed_lambda']})
    print(json.dumps({'project':str(DEST),'setup_s':time.perf_counter()-start}))
if __name__=='__main__':main()
