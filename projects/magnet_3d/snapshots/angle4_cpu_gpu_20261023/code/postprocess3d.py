"""Area and volume quadrature with fixed global center reference; no slice renormalization of deviations."""
import json,csv,math
import numpy as np
from numpy.polynomial.legendre import leggauss
def quadrature(nr=20,na=96):
    t,w=leggauss(nr);r=np.sqrt((t+1)/2);a=2*np.pi*np.arange(na)/na
    x=5*r[:,None]*np.cos(a);z=18+r[:,None]*np.sin(a)
    weights=np.broadcast_to((w/2/na)[:,None],x.shape).ravel()
    return x.ravel(),z.ravel(),weights
def stats(B,w,center):
    b=np.linalg.norm(B,axis=1);w=w/w.sum();mean=float(w@b)
    delta=(b/np.linalg.norm(center)-1)*1e6
    direction=center/np.linalg.norm(center);angle=np.degrees(np.arctan2(np.linalg.norm(np.cross(B,direction),axis=1),B@direction))
    return {'mean_T':mean,'CV_ppm':float(np.sqrt(w@((b-mean)**2))/mean*1e6),
      'fixed_center_RMS_ppm':float(np.sqrt(w@(delta**2))),'fixed_center_max_abs_ppm_sampled':float(abs(delta).max()),
      'fixed_center_min_ppm_sampled':float(delta.min()),'fixed_center_max_ppm_sampled':float(delta.max()),
      'p2p_mean_ppm_sampled':float(np.ptp(b)/mean*1e6),'p2p_fixed_center_ppm_sampled':float(np.ptp(delta)),
      'mean_drift_from_fixed_center_ppm':float((mean/np.linalg.norm(center)-1)*1e6),
      'By_max_abs_T_sampled':float(abs(B[:,1]).max()),'angle_from_fixed_center_max_deg_sampled':float(angle.max()),
      'proton_5kHz_volume_fraction':float(w@(abs(b-np.linalg.norm(center))<=5000/42.57747892e6))}
def analytic_unit(xyz,Br,depth,n=48):
    # Surface magnetic charge of a uniform mu_r=1 cuboid, magnetized +x.
    t,w=leggauss(n);y=t*depth/2*.001;z=(5+5*t)*.001
    Y,Z=np.meshgrid(y,z,indexing='ij');W=np.outer(w*depth/2*.001,w*5*.001).ravel()
    points=np.array(xyz)*.001;result=np.zeros_like(points)
    for side in [-1,1]:
        surf=np.c_[np.full(Y.size,side*.005),Y.ravel(),Z.ravel()]
        d=points[:,None,:]-surf[None,:,:];result+=side*Br/(4*np.pi)*np.sum(d/np.linalg.norm(d,axis=-1)[:,:,None]**3*W[None,:,None],axis=1)
    return result
def evaluate(run):
    center=run.values([[0,0,18]])[0];bc=np.linalg.norm(center)
    if run.args.unit:
        pts=np.array([[0,0,18],[0,10,18],[0,-10,18],[10,0,18],[-10,0,18],[0,0,25],[20,0,5]])
        field=run.values(pts);ref=analytic_unit(pts,run.config['Br_T'],run.geo['depth_mm'])
        err=np.linalg.norm(field-ref,axis=1)/np.linalg.norm(ref,axis=1)
        result={'center_Bxyz_T':center.tolist(),'center_Bmag_T':float(bc),'analytical_comparison':{'points_mm':pts.tolist(),'FEM_B_T':field.tolist(),'analytic_B_T':ref.tolist(),'relative_vector_errors':err.tolist(),'max_relative_error':float(err.max()),'scope':'Only unit verification uses mur=1; full model always uses original mur=1.05'}}
        with run.timed('diagnostic_output'):(run.out/'metrics.json').write_text(json.dumps(result,indent=2)+'\n')
        return result
    x,z,w=quadrature();central=run.values(np.c_[x,np.zeros_like(x),z]);centralstats=stats(central,w,center)
    nr2,na2=30,144;xx,zz,ww=quadrature(nr2,na2);finer=stats(run.values(np.c_[xx,np.zeros_like(xx),zz]),ww,center)
    ygrid=np.linspace(-45,45,91);sections=[];axis=run.values(np.c_[np.zeros_like(ygrid),ygrid,np.full_like(ygrid,18.)])
    for y in ygrid:
        B=run.values(np.c_[x,np.full_like(x,y),z]);ss=stats(B,w,center);ss['y_mm']=float(y);sections.append(ss)
    # Odd/even symmetry test includes all 3 field components on identical reflected points.
    sample=np.array([[2,3,17.5],[-3,11,18.3],[1,25,18],[-2,35,18.7],[0,0,18]])
    bp=run.values(sample);sm=sample.copy();sm[:,1]*=-1;bm=run.values(sm);bm[:,1]*=-1
    symmetry={'max_reflection_B_difference_T':np.max(abs(bp-bm),axis=0).tolist(),'relative_vector_L2':float(np.linalg.norm(bp-bm)/np.linalg.norm(bp)),'center_By_T':float(center[1]),'note':'Finite mesh is not forced symmetric; differences estimate discretization asymmetry.'}
    volumes=[]
    ty,wy=leggauss(25);wy=wy/2
    for length in [2,5,10,15,20,30,40,50,60]:
        xyz=np.array([np.c_[x,np.full_like(x,y),z] for y in ty*length/2]).reshape(-1,3)
        BB=run.values(xyz);weights=(wy[:,None]*w).ravel();ss=stats(BB,weights,center)
        ss.update(length_mm=length,volume_mm3=float(np.pi*5*1*length),band_volume_mm3=float(ss['proton_5kHz_volume_fraction']*np.pi*5*length),band_volume_note='Total in-band quadrature volume; connectedness not asserted')
        volumes.append(ss)
    result={'center_Bxyz_T':center.tolist(),'center_Bmag_T':float(bc),'central_section':centralstats,'central_quadrature_refined':finer,
      'central_ROI_quadrature_RMS_change_ppm':finer['CV_ppm']-centralstats['CV_ppm'],'section_profiles':sections,'volume_scan':volumes,
      'symmetry':symmetry,'normalization':'One fixed B(0,0,18mm) for all center ppm and direction metrics. CV computed using each reported domain mean; no slope removed.',
      'area_mm2':float(5*np.pi),'quadrature':'Gauss on r^2, uniform azimuth, Gauss along depth; physical area/volume weights; nr20 na96 ny25. Central check nr30 na144.',
      'thresholds_are_not_acceptance_requirements':True}
    with run.timed('diagnostic_output'):
        np.savez_compressed(run.out/'ROI_data.npz',x_mm=x,z_mm=z,weights=w,B_y0=central,y_profile_mm=ygrid,axis_B=axis)
        with (run.out/'depth_profiles.csv').open('w',newline='') as f:
            wr=csv.DictWriter(f,fieldnames=list(sections[0]));wr.writeheader();wr.writerows(sections)
        with (run.out/'volume_scan.csv').open('w',newline='') as f:
            wr=csv.DictWriter(f,fieldnames=list(volumes[0]));wr.writeheader();wr.writerows(volumes)
        (run.out/'metrics.json').write_text(json.dumps(result,indent=2)+'\n')
    return result

