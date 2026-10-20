"""Independent axis-regular harmonic recovery from FEMM nodal flux.

This is a diagnostic, NOT a silent replacement of the native FEMM objective.
No NGSolve fields enter the fit. SI psi=2*pi*r*Aphi=2*pi*r**2*u.
Air equation u_rr+3/r*u_r+u_zz=0 gives the regular polynomial basis.
"""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
from pathlib import Path
import json,math,time
import numpy as np
from numpy.polynomial.legendre import leggauss
import axisym as a
from analytic_disk import cylinder_field
BASE=a.BASE; OUT=BASE/'recovery'

def basis(r,z,H,degree,scale=.01):
    r,z=np.broadcast_arrays(np.asarray(r),np.asarray(z));x=r/scale;y=(z-H)/scale
    us=[];bsr=[];bsz=[]
    for n in range(degree+1):
        u=np.zeros_like(x);rr=u.copy();zz=u.copy()
        for k in range(n//2+1):
            j=n-2*k;c=(-1)**k*math.factorial(n)/math.factorial(j)/(4**k*math.factorial(k)*math.factorial(k+1))
            t=c*x**(2*k)*y**j;u+=t;zz+=(2+2*k)*t
            if j:rr-=c*j*x**(2*k+1)*y**(j-1)
        us.append(u);bsr.append(rr);bsz.append(zz)
    return np.array(us).T,np.array(bsr).T,np.array(bsz).T

def nodes(path,H,cache_dir=None):
    dest=Path(cache_dir) if cache_dir is not None else OUT/path.parent.name;dest.mkdir(parents=True,exist_ok=True);cache=dest/'roi_nodes.npz'
    if cache.exists():return np.load(cache)['nodes']
    with path.open() as f:
        for line in f:
            if line.strip()=='[Solution]':break
        n=int(next(f));data=np.fromstring(' '.join(next(f) for _ in range(n)),sep=' ').reshape(n,4)
    data[:,:2]*=.001
    data=data[(data[:,0]<=.014)&(abs(data[:,1]-H)<=.008)]
    np.savez_compressed(cache,nodes=data);return data

def recover(data,H,r,z,degree=6,R=.008,Z=.004,weight='u'):
    mask=(data[:,0]>.0001)&(data[:,0]<=R)&(abs(data[:,1]-H)<=Z)
    d=data[mask];U,_,_=basis(d[:,0],d[:,1],H,degree)
    val=d[:,2]/(2*np.pi*d[:,0]**2)
    w=np.ones(len(d)) if weight=='u' else d[:,0]**2
    c,_,_,s=np.linalg.lstsq(U*w[:,None],val*w,rcond=None)
    _,br,bz=basis(r,z,H,degree)
    _,_,bc=basis(0.,H,H,degree)
    return br@c,bz@c,float(bc@c),{'n_nodes':len(d),'cond':float(s[0]/s[-1]),'coeff':c.tolist(),'u_fit_rms_T':float(np.sqrt(np.mean((U@c-val)**2)))}

def analytic_psi(r,z,nr=24,nz=64):
    t,w=leggauss(nr);s=(t+1)/2;w=w/2
    r,z=np.asarray(r),np.asarray(z);psi=np.zeros_like(r)
    for si,wi in zip(s,w):psi+=wi*si*cylinder_field(r*si,z,nz)[1]
    return 2*np.pi*r*r*psi

def main():
    OUT.mkdir(exist_ok=True);rows=[];start=time.perf_counter()
    tags=['femm_steel_graded_L3840_h0.25_n7_H40','femm_steel_graded_L3840_h0.125_n7_H40','femm_steel_iabc_L192_h0.25_n7_H40','femm_steel_iabc_L192_h0.125_n7_H40_air0.5','femm_steel_iabc_L192_h0.25_n7_H25','femm_disk_graded_L3840_h0.25_n7_H40','femm_disk_iabc_L192_h0.25_n7_H40']
    for tag in tags:
        folder=BASE/'diagnosis'/tag
        if not (folder/'model.ans').exists() and not (OUT/tag/'roi_nodes.npz').exists():continue
        H=25 if tag.endswith('H25') else 40
        case=f'D80_H{H}_flat';d=np.genfromtxt(BASE/f'inputs/{case}/femm_192.csv',names=True,delimiter=',');r=d['r_mm']*.001;z=d['z_mm']*.001;w=d['weight_mm3'];w/=w.sum()
        if 'disk' in tag:
            ref=np.load(BASE/'diagnosis/analytic_disk/field.npz');refm=json.loads((BASE/'diagnosis/analytic_disk/result.json').read_text())['metrics']
        else:
            refpath=BASE/'results'/('D80_H40_flat_finite_L3.84_h0.25' if H==40 else 'D80_H25_flat_corrected_baseline_h0.25')
            ref=np.load(refpath/'field_192.npz');refm=json.loads((refpath/'result.json').read_text())['metrics']['192']
        nd=nodes(folder/'model.ans',H*.001)
        for R,Z in [(.006,.003),(.008,.004),(.010,.006),(.012,.007)]:
            for degree in [4,6,8,10]:
                for wt in ['u','psi']:
                    br,bz,C,info=recover(nd,H*.001,r,z,degree,R,Z,wt);metrics,res=a.fit_metrics(d,br,bz,C,H)
                    row={'tag':tag,'degree':degree,'R_mm':R*1000,'Z_mm':Z*1000,'weight':wt,**metrics,**info,'center_diff_ppm':(C/refm['center_T']-1)*1e6,'metric_diff_ppm':metrics['rms_ppm']-refm['rms_ppm'],'residual_diff_rms_ppm':float(np.sqrt(w@((res-ref['residual_ppm'])**2))),'Br_diff_rms_uT':float(np.sqrt(w@(br-ref['Br_T'])**2)*1e6),'Bz_diff_rms_uT':float(np.sqrt(w@(bz-ref['Bz_T'])**2)*1e6)}
                    rows.append(row)
                    if degree==6 and R==.008 and wt=='u':
                        np.savez_compressed(OUT/tag/'recovered_192.npz',Br_T=br,Bz_T=bz,residual_ppm=res)
                        (OUT/tag/'result.json').write_text(json.dumps(row,indent=2));print(json.dumps({k:row[k] for k in ['tag','center_diff_ppm','metric_diff_ppm','residual_diff_rms_ppm']}),flush=True)
    (OUT/'sweep.json').write_text(json.dumps(rows,indent=2));print('elapsed',time.perf_counter()-start)

if __name__=='__main__':main()
