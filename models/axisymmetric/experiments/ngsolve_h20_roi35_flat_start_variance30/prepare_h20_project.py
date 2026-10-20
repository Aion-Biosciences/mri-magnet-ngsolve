from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,shutil,time
import numpy as np
from numpy.polynomial.legendre import leggauss
SOURCE=Path(r'C:\dev\ngsolve_h40_roi25_flat_start_variance30')
DEST=Path(r'C:\dev\ngsolve_h20_roi35_flat_start_variance30')
CASE='D100_H20_T8_ROI35_flat'
PROTECTED=[SOURCE,Path(r'C:\dev\ngsolve_h25_roi20_flat_start_variance30'),Path(r'C:\dev\ngsolve_h25_roi20_radial_variance30'),Path(r'C:\dev\ngsolve_h25_roi25_radial_variance30')]
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def write(p,v):p.write_text(json.dumps(v,indent=2),encoding='utf-8')
def inventory(p):return {str(q.relative_to(p)):hashlib.sha256(q.read_bytes()).hexdigest() for q in p.rglob('*') if q.is_file()}
def adapt(s):return s.replace('H40','H20').replace('h40','h20').replace('D25','D35').replace('ROI25','ROI35').replace('roi25','roi35')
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
    write(DEST/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json',{'role':'Inherited parameterization only. Current dimensions and objective are in study/conditions.json.','parameterization':read(SOURCE/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json')['parameterization']})
    write(DEST/'baseline/selected_candidate.json',{'p_mm':[0.]*10,'source':'Exactly flat t=8 mm. No prior optimized shape used.'})
    case=DEST/'inputs'/CASE;case.mkdir();old=SOURCE/'inputs/D100_H40_T8_ROI25_flat'
    for name in ['initial_model.fem','profile.csv']:shutil.copyfile(old/name,case/name)
    ref=read(old/'reference.json');ref.update(name=CASE,H_mm=20.,ROI_D_mm=35.,ROI_T_mm=3.,roi_refinement_radius_m=.018,provenance='New D35/T3/H20 physical quadrature. FEM file supplies N40 material only; zero Br/Bz columns are placeholders, not FEMM solutions.')
    write(case/'reference.json',ref)
    for n in [24,48,96,192,384]:
        t,wt=leggauss(n);q,wq=leggauss(n);q=(q+1)/2;wq/=2;tt,qq=np.meshgrid(t,q,indexing='ij')
        r=17.5*np.sqrt((1-tt**2)*qq);z=20+1.5*tt;w=np.pi*306.25*1.5*(1-tt**2)*wt[:,None]*wq[None,:]
        assert abs(w.sum()-612.5*np.pi)<3e-10
        np.savetxt(case/f'femm_{n}.csv',np.c_[r.ravel(),z.ravel(),w.ravel(),np.zeros((n*n,2))],delimiter=',',header='r_mm,z_mm,weight_mm3,Br_T,Bz_T',comments='',fmt='%.17g')
    cond=read(SOURCE/'study/conditions.json');cond.update(H_mm=20.,ROI_D_mm=35.,initial_p_mm=[0.]*10,sampling_n=[24,48,96,192,384],initial_source='Exactly flat t=8 mm; all ten coefficients zero',quadrature='Gauss t,q: r=17.5sqrt((1-t^2)q), z=20+1.5t; w=pi*306.25*1.5*(1-t^2)*wt*wq',mesh='Inherited material mesh sizes; ROI air cylinder r<=18 mm, z=16..24 mm. Fresh H20 mesh; zero deformation in the physical ROI.',comparison='Flat initial and optimized shape at identical D35/T3/H20 ROI and common fine reference conditions.',preparation_utc=datetime.now(timezone.utc).isoformat())
    assert cond['fixed_lambda']==.003692780068052225 and not cond['lambda_recalibrated'];write(DEST/'study/conditions.json',cond)
    write(DEST/'study/numerical_settings.json',{'optimization_n':96,'minimum_optimization_n':96,'preflight_required':True,'quadrature_RMS_tolerance_ppm':.01})
    s=adapt((SOURCE/'run_regularized.py').read_text(encoding='utf-8')).replace('n=24,tol=1e-11',"n=load(ROOT/'study/numerical_settings.json')['optimization_n'],tol=1e-11")
    (DEST/'run_regularized.py').write_text(s,encoding='utf-8')
    s=adapt((SOURCE/'run_h40.py').read_text(encoding='utf-8')).replace("c['H_mm']==40 and c['ROI_D_mm']==25","c['H_mm']==20 and c['ROI_D_mm']==35").replace('H_mm=40','H_mm=20').replace('ROI_D_mm=25','ROI_D_mm=35')
    s=s.replace("for n in ['initial_model.fem','femm_24.csv','femm_96.csv','femm_192.csv']:shutil.copyfile(source/n,dest/n)","for n in ['initial_model.fem']+[q.name for q in source.glob('femm_*.csv')]:shutil.copyfile(source/n,dest/n)")
    s=s.replace("assert not c['lambda_recalibrated'] and load(ROOT/'verification/conditions_visual_qa.json')['accepted']","assert not c['lambda_recalibrated'] and load(ROOT/'verification/conditions_visual_qa.json')['accepted']\n    assert load(ROOT/'verification/initial_quadrature.json')['passed']")
    s=s.replace("initial_source='Exactly flat')","initial_source='Exactly flat',optimization_quadrature_n=load(ROOT/'study/numerical_settings.json')['optimization_n'])")
    (DEST/'run_h20.py').write_text(s,encoding='utf-8')
    s=adapt((SOURCE/'common_precision.py').read_text()).replace('C,40.)','C,20.)');(DEST/'common_precision.py').write_text(s,encoding='utf-8')
    s=adapt((SOURCE/'gradient_h40.py').read_text()).replace('default_rng(2540)','default_rng(3520)');(DEST/'gradient_h20.py').write_text(s,encoding='utf-8')
    (DEST/'study_d100.py').write_text("from shape_adjoint import Model\nfrom material_law import SteelLaw\nCASE='"+CASE+"';R=50.;H=20.;L=4.8;T=8.;BOX=4.5\ndef make_model(mat='sensors2024',**kw):return Model(case_name=CASE,L=L,steel_law=SteelLaw(mat),**kw)\n",encoding='utf-8')
    s=(SOURCE/'test_t8_parameterization.py').read_text().replace('H_mm=40','H_mm=20').replace("'H_mm':40","'H_mm':20").replace("data['z_mm']-40","data['z_mm']-20").replace('312.5*np.pi','612.5*np.pi');(DEST/'test_t8_parameterization.py').write_text(s,encoding='utf-8')
    s=adapt((SOURCE/'conditions_h40.py').read_text()).replace('Ellipse((0,40),25,3','Ellipse((0,20),35,3').replace('(11,40),(27,50)','(15,20),(30,35)').replace('(0,40),arrowprops','(0,20),arrowprops').replace('text(-3,22','text(-3,9').replace('ylim=(-32,58)','ylim=(-32,43)');(DEST/'conditions_h20.py').write_text(s,encoding='utf-8')
    for name in ['test_h20.py','preflight_h20.py']:shutil.copyfile(Path(__file__).parent/name,DEST/name)
    shutil.copyfile(Path(__file__),DEST/Path(__file__).name)
    write(DEST/'verification/preparation.json',{'wall_s':time.perf_counter()-start,'new_directory':str(DEST),'source':str(SOURCE),'protected_source_counts':[len(v['files']) for v in read(DEST/'verification/protected_sources_before.json')],'fixed_lambda':cond['fixed_lambda']})
    for p in DEST.glob('*.py'):compile(p.read_text(encoding='utf-8'),str(p),'exec')
    print(json.dumps({'project':str(DEST),'setup_s':time.perf_counter()-start}))
if __name__=='__main__':main()
