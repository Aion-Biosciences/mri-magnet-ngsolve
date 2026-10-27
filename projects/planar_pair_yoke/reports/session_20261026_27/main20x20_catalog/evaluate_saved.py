"""Read saved H1 GridFunctions; evaluate only. Never assemble or solve a PDE."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
from pathlib import Path
import json, sys, time
import numpy as np
import ngsolve as ng
from netgen.meshing import Mesh as NGMesh
ROOT=Path(__file__).resolve().parent
def main(caseid):
 s=next(v for v in json.loads((ROOT/'cases.json').read_text(encoding='utf-8')) if v['id']==caseid)
 d=ROOT/'data'/caseid;g=json.loads((d/'geometry.json').read_text(encoding='utf-8'));r=g['ROI']
 ng.SetNumThreads(1);t=time.monotonic()
 nm=NGMesh(dim=2);nm.Load(s['mesh_path']);mesh=ng.Mesh(nm)
 fes=ng.H1(mesh,order=3,dirichlet='outer');state=ng.GridFunction(fes);state.Load(s['solution_path'])
 grad=ng.grad(state);b=ng.CoefficientFunction((-grad[1],grad[0]))
 def field(x,z):
  xx,zz=np.broadcast_arrays(x,z);flatx=xx.ravel();flatz=zz.ravel();out=np.empty((flatx.size,2))
  for k in range(0,len(flatx),100000):out[k:k+100000]=np.asarray(b(mesh(flatx[k:k+100000]*.001,flatz[k:k+100000]*.001))).reshape(-1,2)
  return out.reshape(xx.shape+(2,))
 center=field(*r['center_mm']);center_error=abs(np.linalg.norm(center)-s['center_saved_T'])
 assert center_error<1e-9,(caseid,center_error)
 if (d/'original_ROI_quadrature.npz').exists():
  with np.load(d/'original_ROI_quadrature.npz') as q:x=q['x_mm'];z=q['z_mm'];w=q['weights'];bv=q['B']
  checked=field(x,z);original_error=float(np.max(abs(bv-checked)));assert original_error<1e-9,original_error
 else:
  tt,ww=np.polynomial.legendre.leggauss(100);tt=(tt+1)/2;ww=ww/2;phi=2*np.pi*np.arange(400)/400
  x=r['center_mm'][0]+r['width_mm']/2*np.sqrt(tt)[:,None]*np.cos(phi)[None,:]
  z=r['center_mm'][1]+r['thickness_mm']/2*np.sqrt(tt)[:,None]*np.sin(phi)[None,:]
  w=np.broadcast_to(ww[:,None]/400,x.shape);bv=field(x,z);original_error=None
 np.savez_compressed(d/'ROI_quadrature.npz',x_mm=x,z_mm=z,weights=w,B=bv)
 mag=np.linalg.norm(bv,axis=-1);mean=float(np.sum(w*mag));total=np.sqrt(np.sum(w*(mag-mean)**2))
 X=np.column_stack([np.ones(x.size),(x.ravel()-r['center_mm'][0])*.001,(z.ravel()-r['center_mm'][1])*.001]);ww=w.ravel()
 beta=np.linalg.lstsq(X*np.sqrt(ww[:,None]),mag.ravel()*np.sqrt(ww),rcond=None)[0]
 fitted=X@beta;res=mag.ravel()-fitted;slope=fitted-beta[0]
 residual=np.sqrt(np.sum(ww*res**2));slope_rms=np.sqrt(np.sum(ww*slope**2))
 assert abs(total**2-residual**2-slope_rms**2)<1e-16
 assert abs(mean-s['mean_saved_T'])<1e-8
 assert abs(total/mean*1e6-s['total_RMS_saved_ppm'])<.1
 xx,zz=np.meshgrid(np.linspace(-46,46,461),np.arange(-14,s['axis_zmax_mm']+.01,.2));bb=field(xx,zz)
 assert np.all(np.isfinite(bb))
 np.savez_compressed(d/'field_map.npz',x_mm=xx,z_mm=zz,B=bb)
 out={'id':caseid,'center_B_mT':float(np.linalg.norm(center)*1000),'mean_B_mT':mean*1000,
 'gx_T_per_m':float(beta[1]),'gz_T_per_m':float(beta[2]),'slope_norm_T_per_m':float(np.linalg.norm(beta[1:])),
 'detrended_RMS_ppm':float(residual/mean*1e6),'raw_RMS_ppm':float(total/mean*1e6),
 'detrended_RMS_mT':float(residual*1000),'raw_RMS_mT':float(total*1000),'slope_RMS_ppm':float(slope_rms/mean*1e6),
 'center_error_T':float(center_error),'mean_error_T':mean-s['mean_saved_T'],
 'raw_RMS_error_ppm':float(total/mean*1e6-s['total_RMS_saved_ppm']),
 'ROI_vector_error_against_saved_T':original_error,'ndof':fes.ndof,
 'quadrature':'uniform physical area; 100 Gauss points in r^2 x 400 angles; exactly same nodes/weights as original validation',
 'method':'Load saved final gridfunction on original saved mesh; no Newton/linear solve, no optimization; planar2D B=(-dA/dz,dA/dx)',
 'ngsolve':ng.__version__,'time_s':time.monotonic()-t}
 v=json.loads((d/'original_validation.json').read_text(encoding='utf-8-sig'))
 if 'residual_RMS_ppm' in v:
  out['detrended_RMS_error_ppm']=out['detrended_RMS_ppm']-v['residual_RMS_ppm'];assert abs(out['detrended_RMS_error_ppm'])<.1
 (d/'metrics.json').write_text(json.dumps(out,indent=2),encoding='utf-8');print(json.dumps(out),flush=True)
if __name__=='__main__':main(sys.argv[1])
