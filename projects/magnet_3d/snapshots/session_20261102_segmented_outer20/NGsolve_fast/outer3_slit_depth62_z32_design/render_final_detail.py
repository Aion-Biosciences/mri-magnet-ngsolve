"""Show final ROI variations with their own scales; use saved samples only."""
import json,time
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
R=Path(__file__).resolve().parents[1]/'runs/opt_outer3_slit_depth62_z32_20261102_v1';O=R/'output'
start=time.perf_counter();started=datetime.now(timezone.utc).isoformat();center=np.array([0.,0.,32.])
views=[]
planes=[('x-z at y=0',0,2,7.5,1.5),('x-y at z=32 mm',0,1,7.5,5.),('y-z at x=0',1,2,5.,1.5)]
for title,i,j,u,v in planes:
 a,b=np.meshgrid(np.linspace(-u,u,181),np.linspace(-v,v,141));mask=(a/u)**2+(b/v)**2<=1
 data=np.load(O/f'slice_depth62_final_{i}{j}.npz');pts=np.tile(center,(mask.sum(),1));pts[:,i]+=a[mask];pts[:,j]+=b[mask]
 assert np.allclose(pts,data['points_mm'],rtol=0,atol=1e-12)
 mag=np.full(a.shape,np.nan);res=mag.copy();mag[mask]=np.linalg.norm(data['B_T'],axis=1)*1000;res[mask]=data['detrended_ppm']
 views.append((a,b,mag,res))
fig,axes=plt.subplots(2,3,figsize=(13,7),layout='constrained')
for row,index,cmap,unit in [(0,2,'viridis','|B| [mT]'),(1,3,'coolwarm','Detrended residual [ppm]')]:
 low=min(np.nanmin(v[index]) for v in views);high=max(np.nanmax(v[index]) for v in views)
 if row:high=max(abs(low),abs(high));low=-high
 for col,(plane,view) in enumerate(zip(planes,views)):
  a,b=view[:2];ax=axes[row,col];im=ax.pcolormesh(a,b,view[index],vmin=low,vmax=high,cmap=cmap,shading='auto')
  ax.set_title(plane[0]);ax.set_xlabel('xyz'[plane[1]]+' [mm]');ax.set_ylabel(('z - 32' if plane[2]==2 else 'xyz'[plane[2]])+' [mm]');ax.set_aspect('equal')
  cs=ax.contour(a,b,view[index],levels=np.linspace(low,high,7)[1:-1],colors='k',linewidths=.45,alpha=.6)
  ax.clabel(cs,fontsize=7,fmt='%.1f' if row==0 else '%.0f')
 fig.colorbar(im,ax=axes[row,:].tolist(),label=unit,shrink=.85)
metrics=json.loads((R/'results/endpoint_cold/endpoint.json').read_text())
fig.suptitle(f'Final trial30 | depth62, ROI z32, ellipsoid15x10x3 mm | row-wise final-only scales\nMean {metrics["mean_mT"]:.5f} mT; raw RMS {metrics["total_RMS_ppm"]:.1f} ppm; detrended {metrics["residual_RMS_ppm"]:.1f} ppm')
fig.savefig(O/'field_final_detail.png',dpi=180);plt.close(fig)
clock=json.loads((R/'task_timing.json').read_text());clock['stages'].append(dict(stage='render_final_detail',attempt=1,started_utc=started,
 finished_utc=datetime.now(timezone.utc).isoformat(),wall_s=time.perf_counter()-start,exit_code=0,status='completed',new_field_solves=0))
(R/'task_timing.json').write_text(json.dumps(clock,indent=2)+'\n')
print(json.dumps({'figure':str(O/'field_final_detail.png'),'new_field_solves':0}))
