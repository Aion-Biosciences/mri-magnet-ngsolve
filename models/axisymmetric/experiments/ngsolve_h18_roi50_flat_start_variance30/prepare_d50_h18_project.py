from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,shutil,time
import numpy as np
from numpy.polynomial.legendre import leggauss
SOURCE=Path(r'C:\dev\ngsolve_h20_roi45_flat_start_variance30')
DEST=Path(r'C:\dev\ngsolve_h18_roi50_flat_start_variance30')
CASE='D100_H18_T8_ROI50_flat'
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2),encoding='utf-8')
def inventory(p):return {str(q.relative_to(p)):hashlib.sha256(q.read_bytes()).hexdigest() for q in p.rglob('*') if q.is_file()}
def adapt(s):
    for old,new in [('run_d45','run_d50_h18'),('gradient_d45','gradient_d50_h18'),('validate_d45','validate_d50_h18'),('preflight_d45','preflight_d50_h18'),('test_d45','test_d50_h18'),('conditions_d45','conditions_d50_h18')]:s=s.replace(old,new)
    s=s.replace('D45','D50').replace('D35','D45').replace('ROI45','ROI50').replace('H20','H18')
    for old,new in [("H_mm']==20","H_mm']==18"),('H_mm=20','H_mm=18'),('H_mm=20.','H_mm=18.'),("'H_mm':20","'H_mm':18"),('H=20.','H=18.'),('.020','.018'),(',20.)',',18.)'),("['z_mm']-20","['z_mm']-18"),('ROI_D_mm=45','ROI_D_mm=50'),("ROI_D_mm']==45","ROI_D_mm']==50")]:s=s.replace(old,new)
    return s
def main():
    start=time.perf_counter();assert load(SOURCE/'study/final_summary.json')['validation_passed']
    if DEST.exists():raise FileExistsError(DEST)
    DEST.mkdir()
    for n in ['inputs','baseline','calibration','sources','study','verification','results','deliverables','logs']:(DEST/n).mkdir()
    protected=[SOURCE]+[Path(v['source']) for v in load(SOURCE/'verification/protected_sources_before.json')]
    write(DEST/'verification/protected_sources_before.json',[{'source':str(p),'files':inventory(p)} for p in protected])
    for n in ['axisym.py','shape_adjoint.py','shape_safety.py','material_law.py','optimization_run.py','optimize_small.py','radial_regularization.py','test_optimization_stop.py','test_material_law.py','test_radial_regularization.py','requirements-lock.txt']:shutil.copyfile(SOURCE/n,DEST/n)
    for n in ['calibration','sources','adjoint']:shutil.copytree(SOURCE/n,DEST/n,dirs_exist_ok=True)
    shape=load(SOURCE/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json');shape['parameterization']['physical_geometry']=shape['parameterization']['physical_geometry'].replace('D45/T3','D50/T3').replace('z=20 mm','z=18 mm');write(DEST/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json',shape)
    write(DEST/'baseline/selected_candidate.json',{'p_mm':[0.]*10,'source':'Exactly flat t=8 mm; prior D45/H20 optimum is comparison only.'})
    prior=load(SOURCE/'study/optimization_summary.json')
    write(DEST/'baseline/previous_D45.json',{'p_mm':prior['selected_p_mm'],'source_project':str(SOURCE),'source_ROI_D_mm':45,'source_H_mm':20,'evaluation_ROI_D_mm':50,'evaluation_H_mm':18,'source_summary_sha256':hashlib.sha256((SOURCE/'study/final_summary.json').read_bytes()).hexdigest(),'role':'Frozen D45/H20 optimum reevaluated at D50/H18; never an initial guess.'})
    old=SOURCE/'inputs/D100_H20_T8_ROI45_flat';case=DEST/'inputs'/CASE;case.mkdir()
    for n in ['initial_model.fem','profile.csv']:shutil.copyfile(old/n,case/n)
    ref=load(old/'reference.json');ref.update(name=CASE,H_mm=18.,ROI_D_mm=50.,roi_refinement_radius_m=.0255,provenance='Fixed D50/T3/H18 volume quadrature; refinement radius25.5 mm z14..22 mm. FEM supplies N40 material only; zero Br/Bz CSV columns are placeholders, not FEMM solutions.');write(case/'reference.json',ref)
    for n in [24,48,96,192,384]:
        t,wt=leggauss(n);q,wq=leggauss(n);q=(q+1)/2;wq/=2;tt,qq=np.meshgrid(t,q,indexing='ij')
        r=25*np.sqrt((1-tt**2)*qq);z=18+1.5*tt;w=np.pi*625*1.5*(1-tt**2)*wt[:,None]*wq[None,:]
        assert abs(w.sum()-1250*np.pi)<6e-10
        np.savetxt(case/f'femm_{n}.csv',np.c_[r.ravel(),z.ravel(),w.ravel(),np.zeros((n*n,2))],delimiter=',',header='r_mm,z_mm,weight_mm3,Br_T,Bz_T',comments='',fmt='%.17g')
    c=load(SOURCE/'study/conditions.json');c.update(H_mm=18.,ROI_D_mm=50.,initial_p_mm=[0.]*10,baseline_flat_initial_p_mm=[0.]*10,quadrature='Gauss t,q: r=25sqrt((1-t^2)q), z=18+1.5t; w=pi*625*1.5*(1-t^2)*wt*wq',mesh='ROI air cylinder r<=25.5 mm, z=14..22 mm; fixed physical ROI displacement exactly zero.',comparison='Flat, frozen D45/H20 optimum, new D50/H18 optimum, all at identical D50/T3/H18 points and common final mesh/order/domain.',comparison_reference_ROI_D_mm=45,comparison_reference_H_mm=20,preparation_utc=datetime.now(timezone.utc).isoformat(),resource_policy={'heavy_solver_processes_max':1,'NGSolve_threads':1,'BLAS_threads':1,'Windows_priority_class':'BELOW_NORMAL_PRIORITY_CLASS','priority_reason':'Shim power supply review has priority; do not modify other processes.'})
    assert c['fixed_lambda']==.003692780068052225 and not c['lambda_recalibrated'];write(DEST/'study/conditions.json',c)
    write(DEST/'study/numerical_settings.json',{'optimization_n':96,'minimum_optimization_n':96,'preflight_required':True,'quadrature_RMS_tolerance_ppm':.01,'fine_n':192,'reference_n':384})
    for name in ['run_regularized.py','run_d45.py','gradient_d45.py','common_precision.py','study_d100.py','preflight_d45.py','test_d45.py','test_t8_parameterization.py','conditions_d45.py']:
        s=adapt((SOURCE/name).read_text(encoding='utf-8'));target=name.replace('d45','d50_h18')
        if name=='gradient_d45.py':s=s.replace('default_rng(4520)','default_rng(5018)')
        if name=='test_d45.py':
            s=s.replace('22.1<r.max()<22.5','24.5<r.max()<25.').replace('(r/22.5)','(r/25.)').replace('1012.5*np.pi','1250*np.pi').replace('202.5,rel','250.,rel').replace('[.001,.015,.02249,.02299]','[.001,.015,.02499,.02549]').replace('.02301','.02551').replace('m.H_mm==20','m.H_mm==18').replace("source_ROI_D_mm']==35","source_ROI_D_mm']==45").replace("evaluation_ROI_D_mm']==45","evaluation_ROI_D_mm']==50")
        if name=='test_t8_parameterization.py':s=s.replace('1012.5*np.pi','1250*np.pi')
        if name=='conditions_d45.py':
            s=s.replace('Ellipse((0,20),45,3','Ellipse((0,18),50,3').replace('(20,20),(31,35)','(22,18),(31,35)').replace('(0,20)','(0,18)').replace('00_d45_h20_conditions.png','00_d50_h18_conditions.png')
        (DEST/target).write_text(s,encoding='utf-8')
    shutil.copyfile(Path(__file__),DEST/Path(__file__).name)
    write(DEST/'verification/preparation.json',{'wall_s':time.perf_counter()-start,'source':str(SOURCE),'new_directory':str(DEST),'measured_scope':'Input generation, copies and preservation hashes only; not total manual setup time.','protected_source_counts':[len(v['files']) for v in load(DEST/'verification/protected_sources_before.json')]})
    for p in DEST.glob('*.py'):compile(p.read_text(encoding='utf-8'),str(p),'exec')
    print(json.dumps({'project':str(DEST),'preparation_s':time.perf_counter()-start}))
if __name__=='__main__':main()
