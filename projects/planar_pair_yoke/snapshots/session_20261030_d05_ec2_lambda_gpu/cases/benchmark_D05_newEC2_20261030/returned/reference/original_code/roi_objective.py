import numpy as np
def analyze(B,w,points_mm,slope_weight=.4):
 B=np.asarray(B);w=np.asarray(w,dtype=float);w=w/w.sum();p=np.asarray(points_mm)[:,[0,2]]*.001;p-=w@p
 mag=np.linalg.norm(B,axis=1);mu=float(w@mag);assert mu>0 and np.isfinite(mag).all()
 v=mag-mu;g=np.linalg.solve(p.T@(w[:,None]*p),p.T@(w*v));s=p@g;r=v-s
 vr=float(w@(r*r));vs=float(w@(s*s));vt=float(w@(v*v));J=(vr+slope_weight*vs)/mu**2
 assert abs(vr+vs-vt)<1e-14
 out={'J':J,'weighted_RMS_ppm':J**.5*1e6,'mean_mT':mu*1000,'gx_T_m':float(g[0]),'gz_T_m':float(g[1]),'slope_weight':slope_weight,'ROI_definition':'areaweighted central y0 plane ellipse15x3mm at saved quadrature center; no volumeROI','mean_floor_T':None}
 for n,var in [('residual',vr),('slope',vs),('total',vt)]:out[n+'_RMS_ppm']=var**.5/mu*1e6;out[n+'_RMS_mT']=var**.5*1000
 return out
