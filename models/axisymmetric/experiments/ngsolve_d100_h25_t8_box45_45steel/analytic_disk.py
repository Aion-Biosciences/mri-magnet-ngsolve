"""Independent Biot-Savart sheet-current cylinder, mu_r=1, no steel."""
import numpy as np
from scipy.special import ellipk,ellipe
from numpy.polynomial.legendre import leggauss
MU0=4*np.pi*1e-7
def cylinder_field(r,z,n=64,R=.04,zlo=-.015,zhi=-.005,Hc=969969.):
    r,z=np.broadcast_arrays(np.asarray(r,float),np.asarray(z,float));br=np.zeros_like(r);bz=np.zeros_like(r)
    axis=r==0;rr=np.where(axis,1e-9,r);t,w=leggauss(n)
    for zz,ww in zip((zlo+zhi)/2+t*(zhi-zlo)/2,w*(zhi-zlo)/2):
        dz=z-zz;s=(R+rr)**2+dz**2;d=(R-rr)**2+dz**2;k=4*R*rr/s;K=ellipk(k);E=ellipe(k);c=MU0*Hc*ww/(2*np.pi*np.sqrt(s))
        br+=c*dz/rr*(-K+(R*R+rr*rr+dz*dz)/d*E)
        bz+=c*(K+(R*R-rr*rr-dz*dz)/d*E)
    br=np.where(axis,0,br);bz=np.where(axis,MU0*Hc/2*((z-zlo)/np.sqrt((z-zlo)**2+R*R)-(z-zhi)/np.sqrt((z-zhi)**2+R*R)),bz)
    return br,bz

if __name__=='__main__':
    import axisym as a,json
    d=np.genfromtxt(a.BASE/'inputs/D80_H40_flat/femm_192.csv',names=True,delimiter=',');r=d['r_mm']*.001;z=d['z_mm']*.001
    br,bz=cylinder_field(r,z);b2=cylinder_field(r,z,128);err=max(abs(br-b2[0]).max(),abs(bz-b2[1]).max());center=float(cylinder_field(0,.04)[1]);m,res=a.fit_metrics(d,br,bz,center,40)
    dest=a.BASE/'diagnosis/analytic_disk';dest.mkdir(exist_ok=True,parents=True);np.savez_compressed(dest/'field.npz',Br_T=br,Bz_T=bz,residual_ppm=res)
    out={'method':'Biot-Savart cylindrical sheet current; elliptic loop integration, 64-point Gauss-Legendre along magnet height','metrics':m,'quadrature_64_128_max_T':float(err)};(dest/'result.json').write_text(json.dumps(out,indent=2));print(out)
