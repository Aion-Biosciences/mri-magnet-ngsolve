"""Annotate the supplied design's saved field with proton +/-20 kHz contours. No solve."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
import csv,hashlib,json,sys,time
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
from matplotlib.path import Path as MPath
from matplotlib.colors import LogNorm,TwoSlopeNorm
from matplotlib.patches import Polygon,Ellipse,Rectangle
from matplotlib.lines import Line2D
from scipy.optimize import brentq
import ngsolve as ng
P=Path(__file__).resolve().parents[2];O=Path(__file__).resolve().parent
R=P/'runs/opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v1'
F=R/'results/endpoint_cold';sys.path.insert(0,str(R/'code'))
from forward3d import field
from material_inverse import InverseSteel
ng.SetNumThreads(1);start=time.monotonic()
read=lambda p:json.loads(p.read_text(encoding='utf8'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
cfg=read(F/'case3d.json');metrics=read(F/'endpoint.json')
assert metrics['accepted'] and read(R/'independent_checks/results.json')['accepted']
assert cfg['ROI']['center_xyz_mm']==[0.,0.,38.] and cfg['ROI']['full_dimensions_xyz_mm']==[15.,15.,3.]
source_files=[F/n for n in ('mesh.vol','potential.sol','case3d.json','endpoint.json')]
source_files += [R/'output/global_field_streamlines_v2.npz',R/'output/global_field_streamlines_v2.png']
source_hashes={str(p.relative_to(P)):sha(p) for p in source_files}
for rel,h in read(R/'output/global_field_streamlines_v2.json')['source_hashes'].items():assert sha(P/rel)==h
gamma_MHz_T=42.577478461 # CODATA 2022, free proton gamma/(2*pi), not angular gamma.
gamma_kHz_T=gamma_MHz_T*1000
band_kHz=20.;delta_T=band_kHz/gamma_kHz_T
saved=np.load(R/'output/global_field_streamlines_v2.npz')
x,z,B=saved['x_mm'],saved['z_mm'],saved['B_T'];mag=np.linalg.norm(B,axis=-1)
center=np.array([0.,0.,38.]);load_records={}
def load(tag):
 folder=R/'results'/('endpoint_'+tag);m=read(folder/'endpoint.json');assert m['accepted'] and m['nonlinear_residual']<1e-12
 mesh=ng.Mesh(str(folder/'mesh.vol'));fes=ng.H1(mesh,order=m['order'],dirichlet='outer');phi=ng.GridFunction(fes);phi.Load(str(folder/'potential.sol'))
 assert fes.ndof==m['DOF'];bc=field(mesh,phi,read(folder/'case3d.json'),InverseSteel())
 def evaluate(xyz):
  xyz=np.asarray(xyz).reshape(-1,3);parts=[]
  for i in range(0,len(xyz),30000):
   mp=mesh(*(xyz[i:i+30000]*.001).T);assert np.all(mp['nr']>=0)
   parts.append(np.asarray(bc(mp)).reshape(-1,3))
  out=np.concatenate(parts);assert np.isfinite(out).all();return out
 load_records[tag]=dict(order=m['order'],nonlinear_residual=m['nonlinear_residual'],source_hashes={n:sha(folder/n) for n in ('mesh.vol','potential.sol','case3d.json','endpoint.json')})
 return mesh,fes,phi,bc,evaluate
def sample_xz(fn,xx,zz):
 X,Z=np.meshgrid(xx,zz);xyz=np.c_[X.ravel(),np.zeros(X.size),Z.ravel()];return fn(xyz).reshape(len(zz),len(xx),3)
def air_mask(xx,zz):
 X,Z=np.meshgrid(xx,zz);pts=np.c_[X.ravel(),Z.ravel()];out=np.ones(len(pts),bool)
 for s in cfg['layout']['solids']:
  if s['y_interval_mm'][0]<0<s['y_interval_mm'][1]:out &= ~MPath(s['vertices_mm']).contains_points(pts,radius=1e-8)
 return out.reshape(X.shape)
with ng.TaskManager():
 mesh,fes,phi,bc,evaluate=load('cold')
 B0vec=evaluate([center])[0];B0=float(np.linalg.norm(B0vec));f0=gamma_MHz_T*B0
 assert abs(B0*1000-read(P/'artifacts/axis_depth104_z38_xy15_h100_20261104_v1/axis_evaluation.json')['datasets']['cold']['center']['B_mT'])<1e-8
 fine_x=np.linspace(-15,15,601);fine_z=np.linspace(31,45,281)
 fine_B=sample_xz(evaluate,fine_x,fine_z);fine_df=(np.linalg.norm(fine_B,axis=-1)-B0)*gamma_kHz_T
 roots={}
 for label,target,bracket in [('plus20',20.,(36.,38.)),('minus20',-20.,(38.,42.))]:
  root=brentq(lambda zz:(np.linalg.norm(evaluate([[0,0,zz]])[0])-B0)*gamma_kHz_T-target,*bracket,xtol=1e-8)
  roots[label]=float(root)
 # Independent p5 saved field cross-check in the air-only enlarged ROI neighborhood.
 m5,fs5,p5,b5,ev5=load('p5');B05=float(np.linalg.norm(ev5([center])[0]))
 tx=np.linspace(-15,15,151);tz=np.linspace(31,45,71)
 fine5=sample_xz(ev5,tx,tz);df5=(np.linalg.norm(fine5,axis=-1)-B05)*gamma_kHz_T
 df4=fine_df[::4,::4];assert df5.shape==df4.shape
 checkmask=np.abs(df4)<=22
 p5check=dict(center_B_mT=B05*1000,center_delta_mT=(B05-B0)*1000,near_band_points=int(checkmask.sum()),max_frequency_difference_kHz=float(abs(df5-df4)[checkmask].max()),comparison='Each order uses its own exact center reference; same saved designs, no solve')
 print(json.dumps(dict(stage='sampled',B0_mT=B0*1000,f0_MHz=f0,delta_mT=delta_T*1000,axis_bounds_mm=roots,p5=p5check)),flush=True)

df=(mag-B0)*gamma_kHz_T;air=air_mask(x,z);fine_air=air_mask(fine_x,fine_z);assert fine_air.all()
np.savez_compressed(O/'proton_frequency_data.npz',x_mm=x,z_mm=z,frequency_offset_kHz=df,air_mask=air,fine_x_mm=fine_x,fine_z_mm=fine_z,fine_B_T=fine_B,fine_frequency_offset_kHz=fine_df,B0_T=B0,gamma_MHz_T=gamma_MHz_T,band_kHz=band_kHz)
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.titlesize':13,'axes.labelsize':12,'figure.facecolor':'#f7f9fc','axes.facecolor':'#edf2f7','axes.edgecolor':'#64748b','text.color':'#152438','axes.labelcolor':'#152438','xtick.color':'#334155','ytick.color':'#334155'})
fig=plt.figure(figsize=(16,10.6));ax=fig.add_axes([.055,.18,.63,.68]);zoom=fig.add_axes([.745,.565,.23,.255]);notes=fig.add_axes([.745,.19,.23,.265]);notes.axis('off')
im=ax.pcolormesh(x,z,mag*1000,shading='auto',cmap='magma',norm=LogNorm(.05,2500),rasterized=True)
stream=ax.streamplot(x,z,B[:,:,0],B[:,:,2],density=3.7,color='#a6dff7',linewidth=.57,arrowsize=.9,arrowstyle='->',minlength=.08,maxlength=8.,integration_direction='both',zorder=4);stream.lines.set_alpha(.65)
for s in cfg['layout']['solids']:
 if s['y_interval_mm'][0]<0<s['y_interval_mm'][1]:
  p=Polygon(s['vertices_mm'],closed=True,facecolor='none',edgecolor='#66e0ff' if s['name']=='steel' else 'white',linewidth=1.35,zorder=7)
  p.set_path_effects([pe.Stroke(linewidth=2.4,foreground='#111827'),pe.Normal()]);ax.add_patch(p)
colors=['#23e8ff','#fff000'];contour_rows=[]
def contours(a,xx,zz,ff,mask,label):
 cs=a.contour(xx,zz,np.ma.array(ff,mask=~mask),levels=[-20,20],colors=colors,linewidths=1.8,linestyles=':',zorder=9)
 cs.set_path_effects([pe.Stroke(linewidth=3.2,foreground='#102034',alpha=.9),pe.Normal()])
 for level,segs in zip(cs.levels,cs.allsegs):
  for i,seg in enumerate(segs):
   for j,(vx,vz) in enumerate(seg):contour_rows.append(dict(view=label,offset_kHz=float(level),path=i,point=j,x_mm=float(vx),y_mm=0.,z_mm=float(vz)))
 return cs
coarse_cs=contours(ax,x,z,df,air,'main')
for a in (ax,zoom):
 a.add_patch(Ellipse((0,38),15,3,facecolor='none',edgecolor='#68ffa2',linewidth=1.8,zorder=10))
 a.plot(0,38,'+',color='#152438' if a==zoom else 'white',ms=7,mew=1.3,zorder=11)
 a.set_aspect('equal');a.set_xlabel('x [mm]');a.set_ylabel('z [mm]')
ax.set(xlim=(-85,85),ylim=(-45,90));ax.set_title('Assembly and surrounding air | central section y = 0 mm',loc='left',pad=10)
ax.annotate('ROI center\nz = 38 mm',xy=(0,38),xytext=(29,60),color='#c0ffd6',fontsize=11,arrowprops=dict(arrowstyle='-',color='#68ffa2',lw=1.3),bbox=dict(boxstyle='round,pad=.35',facecolor='#152438',edgecolor='none',alpha=.88),zorder=12)
zm=zoom.pcolormesh(fine_x,fine_z,fine_df,shading='auto',cmap='RdBu_r',norm=TwoSlopeNorm(vmin=-60,vcenter=0,vmax=60))
fine_cs=contours(zoom,fine_x,fine_z,fine_df,fine_air,'ROI_detail');zoom.set(xlim=(-15,15),ylim=(31,45));zoom.set_title('ROI detail: proton frequency offset',fontsize=12,pad=9);zoom.tick_params(labelsize=9)
zcax=fig.add_axes([.752,.51,.215,.014]);zb=fig.colorbar(zm,cax=zcax,orientation='horizontal',extend='both',ticks=[-60,-20,0,20,60]);zb.ax.tick_params(labelsize=9);zb.set_label('f - f(center) [kHz]',fontsize=10,labelpad=2)
handles=[Line2D([0],[0],color=c,lw=2,ls=':',path_effects=[pe.Stroke(linewidth=3.2,foreground='#102034'),pe.Normal()],label=l) for c,l in zip(colors,['-20 kHz boundary','+20 kHz boundary'])]
handles += [Line2D([0],[0],color='#14a256',lw=1.8,label='ROI (15 x 3 mm section)')]
notes.legend(handles=handles,loc='upper left',frameon=False,fontsize=10.5,borderaxespad=0,handlelength=2.7,labelspacing=.9)
notes.text(0,.55,'REFERENCE AT ROI CENTER',fontsize=11,fontweight='bold',transform=notes.transAxes)
notes.text(0,.46,f'|B(center)| = {B0*1000:.6f} mT\nf(center) = {f0:.6f} MHz\n\nAllowed field: {1000*(B0-delta_T):.6f}\n                  to {1000*(B0+delta_T):.6f} mT\n\nBand: |f - f(center)| <= 20 kHz\nDotted boundaries shown in air.',fontsize=10.4,linespacing=1.38,va='top',transform=notes.transAxes)
cax=fig.add_axes([.075,.105,.59,.018]);bar=fig.colorbar(im,cax=cax,orientation='horizontal',extend='both',ticks=[.05,.1,.5,1,5,10,40,100,500,1000,2500]);bar.ax.set_xticklabels(['0.05','0.1','0.5','1','5','10','40','100','500','1000','2500']);bar.ax.tick_params(labelsize=9);bar.set_label('Magnetic flux density |B| [mT] - logarithmic color scale',fontsize=11)
fig.text(.055,.95,'104 mm magnet design',fontsize=25,fontweight='bold');fig.text(.055,.911,'Full-field distribution with magnetic flux lines and proton +/-20 kHz boundaries',fontsize=17,color='#475569')
fig.text(.055,.020,'Reference: exact |B| at (x,y,z) = (0,0,38) mm, not the ROI mean. Proton gamma/(2 pi) = 42.577478461 MHz/T (CODATA 2022).\n'
 'Dotted lines mark frequency-band edges in this 2D slice; they do not represent a 3D volume boundary. Material regions are excluded.\n'
 'Saved p4 field matching the supplied image (eval_0180); no new solve. Fine near-magnet structures remain mesh/order dependent.',fontsize=9.1,color='#475569',linespacing=1.4)
fig.savefig(O/'field_proton_pm20kHz.png',dpi=220,facecolor=fig.get_facecolor());plt.close(fig)
with (O/'frequency_contours.csv').open('w',newline='',encoding='utf8') as f:
 w=csv.DictWriter(f,fieldnames=['view','offset_kHz','path','point','x_mm','y_mm','z_mm']);w.writeheader();w.writerows(contour_rows)
with ng.TaskManager():
 # Check plotted fine contour vertices against the saved FE field itself.
 q=[r for r in contour_rows if r['view']=='ROI_detail'];xyz=np.array([[r['x_mm'],0,r['z_mm']] for r in q]);actual=(np.linalg.norm(evaluate(xyz),axis=1)-B0)*gamma_kHz_T
 err=np.abs(actual-np.array([r['offset_kHz'] for r in q]));contour_check=dict(points=len(q),max_abs_error_kHz=float(err.max()),p99_abs_error_kHz=float(np.quantile(err,.99)),fine_grid_spacing_mm=.05)
 assert np.quantile(err,.99)<.1,'Fine contour evaluation needs refinement'
assert source_hashes=={str(p.relative_to(P)):sha(p) for p in source_files}
record=dict(complete=True,utc=datetime.now(timezone.utc).isoformat(),source_run=R.name,selected_evaluation='eval_0180_7da5ab2fc2d7e54f_linesearch',source_matches_user_supplied_image=True,source_hashes=source_hashes,source_unchanged=True,new_FEM_solves=0,new_optimizations=0,threads=1,
 gamma_over_2pi_MHz_T=gamma_MHz_T,constant_source='https://physics.nist.gov/cgi-bin/cuu/Value?gammapbar',chemical_shielding_not_modelled=True,reference_xyz_mm=center.tolist(),reference_Bxyz_T=B0vec.tolist(),reference_B_mT=B0*1000,reference_frequency_MHz=f0,frequency_half_width_kHz=20.,field_half_width_mT=delta_T*1000,field_limits_mT=[(B0-delta_T)*1000,(B0+delta_T)*1000],center_axis_air_band_z_mm=[roots['plus20'],roots['minus20']],definition='abs(gamma_bar*(norm(B(x,0,z))-norm(B(0,0,38)))) <= 20 kHz; contour -20/+20, air only; no detrending',p5_consistency=p5check,fine_contour_validation=contour_check,source_field_records=load_records,wall_s=time.monotonic()-start,figure='field_proton_pm20kHz.png',figure_sha256=sha(O/'field_proton_pm20kHz.png'),visual_QA_pending=True)
(O/'method_and_results.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf8');print(json.dumps(record),flush=True)
