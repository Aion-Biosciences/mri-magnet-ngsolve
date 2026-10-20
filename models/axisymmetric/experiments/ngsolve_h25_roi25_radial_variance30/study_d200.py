"""D100/H25 isolated study. Flat 8mm initial face, +/-4.5mm coefficients, 45# provisional materials."""
from pathlib import Path
import json,shutil,time,sys,platform
import numpy as np
from numpy.polynomial.legendre import leggauss
import axisym as a
from shape_adjoint import Model,face_map
from material_law import SteelLaw,steel_statistics
from optimization_run import write_json
from optimize_small import run

ROOT=a.BASE/'study';CASE='D100_H25_T8_ROI25_flat';R=50.;H=25.;L=4.8;T=8.;BOX=4.5

def prepare():
    ROOT.mkdir(exist_ok=False);case=a.BASE/'inputs'/CASE;case.mkdir(exist_ok=False)
    source=a.BASE/'inputs/D80_H25_flat';shutil.copy2(source/'initial_model.fem',case/'initial_model.fem')
    write_json(case/'reference.json',{'name':CASE,'radius_mm':R,'H_mm':H,'near_air_m':.1125,'initial_pole_thickness_mm':T,'magnet_thickness_mm':10.,'provenance':'Generated flat 8mm D100/H25 geometry; copied FEM file is MATERIAL SOURCE ONLY, never geometry. Coordinate-only sampling CSVs do not contain FEMM results.'})
    for n in [24,96,192]:
        t,wt=leggauss(n);q,wq=leggauss(n);q=(q+1)/2;wq=wq/2;tt,qq=np.meshgrid(t,q,indexing='ij')
        r=5*np.sqrt((1-tt**2)*qq);z=H+1.5*tt;w=np.pi*25*1.5*(1-tt**2)*wt[:,None]*wq[None,:]
        np.savetxt(case/f'femm_{n}.csv',np.c_[r.ravel(),z.ravel(),w.ravel(),np.zeros((n*n,2))],delimiter=',',header='r_mm,z_mm,weight_mm3,Br_T,Bz_T',comments='',fmt='%.17g')
    u,M=face_map();np.savetxt(case/'profile.csv',np.c_[R*u,np.zeros(49)],delimiter=',',header='r_mm,front_z_mm',comments='')
    write_json(ROOT/'conditions.json',{'diameter_mm':100,'H_mm':H,'H_reference':'Outer front z=0, identical reference convention to D80/H25; fixed ROI does not move with the shape','magnet_z_mm':[-T-10,-T],'magnet_thickness_mm':10,'pole_back_z_mm':-T,'initial_pole_thickness_mm':T,'ROI_D_mm':10,'ROI_T_mm':3,'parameter_count':10,'render_vertices':49,'actual_face_segments':48,'initial_p_mm':[0.]*10,'coefficient_box_mm':[-BOX,BOX],'physical_min_thickness_mm':0,'zero_or_negative_thickness':'Fatal whole-run stop, never clipping or penalty continuation','center_field_lower_bound':None,'slope_magnitude_penalty':False,'slope_upper_bound_T_m':1e-10,'objective':'Weighted |B| height-linear residual RMS / own candidate center |B|, ppm; J=(RMS_ppm/100)^2','sampling_n':[24,96,192],'quadrature':'Gauss t in [-1,1], q in [0,1]; r=5sqrt((1-t^2)q), z=25+1.5t, w=pi*25*1.5*(1-t^2)*wt*wq','near_air_radius_m':.1125,'finite_air_L_m':[4.8,9.6],'mesh':'Absolute material/ROI sizes retained, near/outer air extents scaled 1.25 with diameter. ROI stays D20/T3. Geometry regenerated.','Kelvin_equivalence_claim':False,'materials':{n:SteelLaw(n).metadata for n in ['sensors2024','ma2015']},'heat_treatment':'Unknown; two public inputs are sensitivity cases, NOT bounds or matched-lot data','Python':platform.python_version(),'NGSolve':a.ng.__version__,'CAD_modified':False})

def make_model(mat='sensors2024',**kw):return Model(case_name=CASE,L=L,steel_law=SteelLaw(mat),**kw)

def validate():
    start=time.perf_counter();m=make_model();p=np.zeros(10);base=m.solve(p,zero=True);vec=m.g.vec.FV().NumPy().copy();gr,tm=m.adjoints();rows=[]
    rng=np.random.default_rng(10035);directions=[('coordinate_'+str(j),np.eye(10)[j],[.0025]) for j in range(10)]
    directions += [('random_'+str(j),d/np.linalg.norm(d),[.01,.005,.0025]) for j,d in enumerate(rng.normal(size=(2,10)))]
    for name,d,steps in directions:
        for eps in steps:
            m.g.vec.FV().NumPy()[:]=vec;plus=m.solve(p+eps*d);m.g.vec.FV().NumPy()[:]=vec;minus=m.solve(p-eps*d);row={'direction':name,'step_mm':eps,'vector':d.tolist()}
            for k in gr:
                ad=float(np.array(gr[k])@d);fd=(plus[k]-minus[k])/(2*eps);row[k]={'adjoint':ad,'central_difference':fd,'relative_error':abs(fd-ad)/max(abs(ad),1e-12),'taylor_remainder':abs(plus[k]-base[k]-eps*ad)}
            rows.append(row)
        print('GRADIENT CHECK',name,rows[-1]['J']['relative_error'],flush=True)
        write_json(ROOT/'gradient_validation.json',{'base':base,'gradient':gr,'rows':rows,'setup_s':m.setup_s,'adjoint_timing':tm,'wall_s':time.perf_counter()-start,'diameter_mm':100,'H_mm':H,'point_evaluator_error':m.evaluator_error})
    assert max(row['J']['relative_error'] for row in rows)<1e-3
    bound=1-BOX*np.sum(abs(m.det_basis),axis=-1)
    write_json(ROOT/'mesh_quality_box_audit.json',{'lower_bound_det_all_box45_combinations':float(bound.min()),'quality_floor':.2,'no_physical_thickness_bound_change':True})
    return base

def optimize(name,maxiter,initial=None):
    return run('adjoint',maxiter=maxiter,initial_p=np.zeros(10) if initial is None else initial,output_dir=ROOT/name,model_factory=make_model,trust_box=(-BOX,BOX),validation_path=ROOT/'gradient_validation.json',radius_mm=R,H_mm=H,initial_thickness_mm=T)

def candidate_case(p):
    name='D100_H25_T8_candidate';case=a.BASE/'inputs'/name;case.mkdir(exist_ok=False);source=a.BASE/'inputs'/CASE
    for f in ['initial_model.fem','femm_24.csv','femm_96.csv','femm_192.csv']:shutil.copy2(source/f,case/f)
    ref=json.loads((source/'reference.json').read_text());ref['name']=name;ref['provenance']='Independent remesh of the D100/H25 candidate; FEM file only supplies unchanged N40 parameters. Steel explicitly overridden.';write_json(case/'reference.json',ref)
    u,M=face_map();np.savetxt(case/'profile.csv',np.c_[R*u,M@p],delimiter=',',header='r_mm,front_z_mm',comments='',fmt='%.17g');write_json(case/'coefficients.json',{'p_mm':p})
    return name

def previous_shape_case():
    name='D100_H25_T8_previous_H30_shape';case=a.BASE/'inputs'/name;case.mkdir(exist_ok=False);source=a.BASE/'inputs'/CASE
    for f in ['initial_model.fem','femm_24.csv','femm_96.csv','femm_192.csv']:shutil.copy2(source/f,case/f)
    ref=json.loads((source/'reference.json').read_text());ref['name']=name;ref['provenance']='Unchanged H30 optimized physical shape, independently meshed and evaluated on fixed H25 ROI.';write_json(case/'reference.json',ref)
    profile=np.genfromtxt(a.BASE/'fixtures/previous_H30_profile.csv',names=True,delimiter=',')
    np.savetxt(case/'profile.csv',np.c_[profile['r_mm'],profile['front_z_mm']],delimiter=',',header='r_mm,front_z_mm',comments='',fmt='%.17g')
    return name

def verify(path):
    opt=json.loads(Path(path).read_text());p=np.array(opt['p_mm']);name=candidate_case(p);write_json(ROOT/'selected_candidate.json',{'p_mm':p,'source_run':str(Path(path).resolve()),'final_case':name,'optimizer_success':opt['optimizer_success']})
    jobs=[('sensors2024',CASE,.5,4,L,1e-11,'vacuum_c1',.05),('ma2015',CASE,.5,4,L,1e-11,'vacuum_c1',.05),('sensors2024',name,1,3,L,1e-11,'vacuum_c1',.05),('sensors2024',name,.5,4,L,1e-11,'vacuum_c1',.05),('sensors2024',name,.25,4,L,1e-11,'vacuum_c1',.05),('sensors2024',name,.5,4,2*L,1e-11,'vacuum_c1',.05),('ma2015',name,.5,4,L,1e-11,'vacuum_c1',.05),('ma2015',name,.25,4,L,1e-11,'vacuum_c1',.05),('sensors2024',name,.5,4,L,1e-13,'vacuum_c1',.05),('sensors2024',name,.5,4,L,1e-11,'endpoint_linear',.05),('sensors2024',name,.5,4,L,1e-11,'vacuum_c1',.1),('ma2015',name,.5,4,L,1e-11,'endpoint_linear',.05),('ma2015',name,.5,4,L,1e-11,'vacuum_c1',.1)]
    previous=previous_shape_case()
    jobs.extend([(mat,previous,.25,4,L,1e-11,'vacuum_c1',.05) for mat in ['sensors2024','ma2015']])
    start=time.perf_counter();rows=[]
    for i,(mat,case,h,order,outer,tol,tail,delta) in enumerate(jobs):
        shape='flat' if case==CASE else ('candidate' if case==name else 'previous_H30_shape_at_H25')
        tag=f'D100_H25_T8_{i:02d}_{mat}_'+shape;row={'index':i,'material':mat,'shape':shape,'tag':tag,'tail':tail,'transition_T':delta}
        row['result']=a.solve(case,L=outer,h=h,order=order,tol=tol,tag=tag,steel_law=SteelLaw(mat,tail,delta));rows.append(row);write_json(ROOT/'independent_validation.json',{'jobs':rows,'elapsed_s':time.perf_counter()-start});print('VALIDATED',i,mat,row['result']['metrics']['192']['rms_ppm'],flush=True)

if __name__=='__main__':
    command=sys.argv[1]
    if command=='prepare':prepare()
    elif command=='validate':validate()
    elif command=='optimize':optimize(sys.argv[2],int(sys.argv[3]),None if len(sys.argv)==4 else np.array(json.loads(Path(sys.argv[4]).read_text())['p_mm']))
    elif command=='verify':verify(sys.argv[2])
