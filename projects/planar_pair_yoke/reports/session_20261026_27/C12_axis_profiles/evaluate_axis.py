"""Evaluate the saved C12 gridfunction; no assembly, solve or optimization."""
import os
for key in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS']: os.environ[key]='1'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
from pathlib import Path
import json, hashlib, csv
import numpy as np
import ngsolve as ng
from netgen.meshing import Mesh as NGMesh
from matplotlib.path import Path as MPath
OUT=Path(__file__).resolve().parent
CAT=OUT.parent/'catalog_main20x20_20261027'
case=next(c for c in json.loads((CAT/'catalog_metrics.json').read_text(encoding='utf-8')) if c['id']=='C12')
data=CAT/'data'/'C12'
geometry=json.loads((data/'geometry.json').read_text(encoding='utf-8'))
roi=geometry['ROI']; zc=roi['center_mm'][1]
assert case['id']=='C12' and zc==60 and case['inner_count']==32 and case['tilt_deg']==10
sourcepaths=[CAT/'catalog_metrics.json',data/'geometry.json',data/'ROI_quadrature.npz',data/'field_map.npz',Path(case['mesh_path']),Path(case['solution_path']),Path(case['validation_path']),Path(case['config_path'])]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
hashes={str(p):sha(p) for p in sourcepaths}
ng.SetNumThreads(1)
nm=NGMesh(dim=2);nm.Load(case['mesh_path']);mesh=ng.Mesh(nm)
space=ng.H1(mesh,order=3,dirichlet='outer');state=ng.GridFunction(space);state.Load(case['solution_path'])
assert space.ndof==case['ndof']
grad=ng.grad(state);B=ng.CoefficientFunction((-grad[1],grad[0]))
def field(z):
    z=np.asarray(z);return np.asarray(B(mesh(np.zeros(z.size),z.ravel()*.001))).reshape(z.shape+(2,))
polygons=[np.array(geometry[k]) for k in ['steel_polygon','main_left_polygon','main_right_polygon']]
h=geometry['inner_size_mm']/2
polygons += [np.array(c)+np.array([[-h,-h],[h,-h],[h,h],[-h,h]]) for c in geometry['inner_centers_xz_mm']]
def air(z):
    z=np.asarray(z);pts=np.column_stack((np.zeros(z.size),z.ravel()));inside=np.zeros(len(pts),bool);distance=np.full(len(pts),np.inf)
    for p in polygons:
        inside|=MPath(np.vstack((p,p[0]))).contains_points(pts)
        for a,b in zip(p,np.roll(p,-1,axis=0)):
            v=b-a;t=np.clip((pts-a)@v/(v@v),0,1)
            distance=np.minimum(distance,np.linalg.norm(pts-a-t[:,None]*v,axis=1))
    return ((~inside)&(distance>1e-6)).reshape(z.shape)
z=np.round(np.arange(.25,76.00001,.025),6)
assert np.all(air(z))
b=field(z);mag=np.linalg.norm(b,axis=1)
steps=np.array([.2,.1,.05,.025,.0125])
derivs=[]
for step in steps:
    valid=(z-step>=.0)&(z+step<=76)&air(z-step)&air(z+step)
    for a in np.linspace(-step,step,9): valid &= air(z+a)
    derivative=np.full(z.shape,np.nan)
    derivative[valid]=(np.linalg.norm(field(z[valid]+step),axis=1)-np.linalg.norm(field(z[valid]-step),axis=1))/(2*step*.001)
    derivs.append(derivative)
derivs=np.array(derivs)
with np.load(data/'ROI_quadrature.npz') as q:
    qx=q['x_mm'];qz=q['z_mm'];qw=q['weights'];qb=q['B']
qmag=np.linalg.norm(qb,axis=-1);mean=float(np.sum(qw*qmag))
X=np.column_stack((np.ones(qx.size),qx.ravel()*.001,(qz.ravel()-zc)*.001))
beta=np.linalg.lstsq(X*np.sqrt(qw.ravel()[:,None]),qmag.ravel()*np.sqrt(qw.ravel()),rcond=None)[0]
assert abs(beta[2]-case['gz_T_per_m'])<1e-12
center=float(np.linalg.norm(field(np.array([zc]))[0]));assert abs(center-case['center_saved_T'])<1e-12
with np.load(data/'field_map.npz') as q:
    ix=np.argmin(abs(q['x_mm'][0])); assert abs(q['x_mm'][0,ix])<1e-10
    mz=q['z_mm'][:,ix];mb=q['B'][:,ix]
valid=(mz>.25)&(mz<=76)
maperr=float(np.max(abs(field(mz[valid])-mb[valid])))
assert maperr<1e-11
roi_mask=(z>=59)&(z<=61)
center_index=np.argmin(abs(z-zc))
stability=[]
for i in range(len(steps)-1):
    diff=derivs[i]-derivs[i+1];valid=np.isfinite(diff)
    stability.append({'h1_mm':float(steps[i]),'h2_mm':float(steps[i+1]),'roi_max_abs_change_T_per_m':float(np.max(abs(diff[roi_mask]))),'roi_rms_change_T_per_m':float(np.sqrt(np.mean(diff[roi_mask]**2))),'full_max_abs_change_T_per_m':float(np.max(abs(diff[valid]))),'full_median_abs_change_T_per_m':float(np.median(abs(diff[valid])))})
mins=[]
for k in np.flatnonzero((mag[1:-1]<mag[:-2])&(mag[1:-1]<mag[2:]))+1:
    if z[k]>1: mins.append({'z_sample_mm':float(z[k]),'B_sample_mT':float(mag[k]*1000),'Bx_sample_mT':float(b[k,0]*1000),'Bz_sample_mT':float(b[k,1]*1000)})
info={'case':case,'method':'Saved final p3 finite-element state, evaluated locally only; no PDE solve. Signed centered differences of un-detrended |B|. No smoothing or material-crossing stencils.','z_reference':'central yoke top z=0 mm','profile_range_mm':[float(z[0]),float(z[-1])],'sample_step_mm':.025,'difference_half_steps_mm':steps.tolist(),'center_B_mT':center*1000,'ROI_mean_B_mT':mean*1000,'ROI_fit_intercept_mT':float(beta[0]*1000),'ROI_fit_gx_T_per_m':float(beta[1]),'ROI_fit_gz_T_per_m':float(beta[2]),'center_derivatives_T_per_m':{str(s):float(derivs[i,center_index]) for i,s in enumerate(steps)},'center_error_T':center-case['center_saved_T'],'saved_map_max_vector_component_difference_T':maperr,'fit_gz_error_T_per_m':float(beta[2]-case['gz_T_per_m']),'stability':stability,'sampled_local_minima':mins,'sources_sha256':hashes,'originals_unchanged':all(sha(Path(p))==v for p,v in hashes.items()),'ngsolve':ng.__version__}
assert info['originals_unchanged']
np.savez_compressed(OUT/'axis_data.npz',z_mm=z,B_T=b,magnitude_T=mag,derivative_T_per_m=derivs,half_steps_mm=steps,fit_coefficients_SI=beta,roi_center_z_mm=zc,roi_width_mm=10,roi_height_mm=2)
with (OUT/'C12_axis_profile.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f);w.writerow(['z_above_yoke_mm','Bx_mT','Bz_mT','B_magnitude_mT',*[f'd_absB_dz_T_per_m_h{s:g}mm' for s in steps],'ROI_area_fit_mT_within_z59to61','within_ROI_z_extent'])
    for k in range(len(z)):
        fit=1000*(beta[0]+beta[2]*(z[k]-zc)*.001) if roi_mask[k] else ''
        w.writerow([z[k],b[k,0]*1000,b[k,1]*1000,mag[k]*1000,*derivs[:,k],fit,int(roi_mask[k])])
(OUT/'verification.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in info.items() if k not in ['case','sources_sha256']},ensure_ascii=False,indent=2))
