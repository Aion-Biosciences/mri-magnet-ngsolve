"""Scientific figures from saved native physical solutions; never solves FEM."""
import os,tempfile
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
os.environ['MPLCONFIGDIR']=tempfile.mkdtemp(prefix='ngsolve-xh12-mpl-')
import json,time
import numpy as np
import ngsolve as ng
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Ellipse
from matplotlib.backends.backend_pdf import PdfPages
from case_spec import read_case,layout
from mesh_kernel import B
from native_backend import PointLocationCache
from evaluate_stage2 import resource_policy
from telemetry import ROOT,atomic_json,emit,status
from stop_control import check_stop
plt.rcParams.update({'font.size':10,'axes.titlesize':12,'figure.facecolor':'white','savefig.facecolor':'white','figure.constrained_layout.w_pad':.16,'figure.constrained_layout.h_pad':.16})

def load(mp,sp):
    mesh=ng.Mesh(str(mp));fes=ng.H1(mesh,order=3,dirichlet='outer');g=ng.GridFunction(fes);g.Load(str(sp));return mesh,fes,g,B(g)
def field_grid(mesh,field,x,z,key):
    cache=PointLocationCache();p=cache.prepare(mesh,(x,z),key,.001);return np.linalg.norm(cache.evaluate_prepared(field,p,mesh,key),axis=-1)*1000
def solids(ax,cfg,angles,heights,xs):
    plan=layout(cfg,angles,heights,xs)
    for item in plan['solids']:
        ax.add_patch(Polygon(item['vertices_mm'],fill=False,edgecolor='white',lw=2.2,zorder=4));ax.add_patch(Polygon(item['vertices_mm'],fill=False,edgecolor='#172232',lw=.9,zorder=5))
    centers=[(-25,5),(25,5)]+list(zip(xs,heights))
    for j,((x,z),a) in enumerate(zip(centers,[90,-90]+list(angles))):
        length=4 if j<2 else (2.6 if j in (2,5) else 1.8);dx=length*np.cos(np.deg2rad(a));dz=length*np.sin(np.deg2rad(a))
        ax.arrow(x-dx/2,z-dz/2,dx,dz,head_width=.55,head_length=.65,length_includes_head=True,fc='white',ec='#172232',lw=.6,zorder=7)
        if j>=2:ax.text(x,11.5,str(j-1),ha='center',fontsize=9,zorder=8)
    ax.add_patch(Ellipse((0,18),10,2,fill=False,ec='white',lw=2.5,zorder=5));ax.add_patch(Ellipse((0,18),10,2,fill=False,ec='#101820',lw=1,zorder=6));ax.plot(0,18,'k+',ms=6)

def main():
    check_stop();resource_policy();cfg=read_case();s=json.loads((ROOT/'results/final_summary.json').read_text());f=s['final_cold'];i=s['initial'];opt=s['optimizer'];t=time.perf_counter();status(stage='drawing_saved_solutions')
    m,fs,g,b=load(ROOT/'evaluations/final_cold/mesh.vol',ROOT/'evaluations/final_cold/solution.sol')
    xx,zz=np.meshgrid(np.linspace(-35,35,901),np.linspace(-7,32,501));whole=field_grid(m,b,xx,zz,'final_whole')
    rx,rz=np.meshgrid(np.linspace(-5.25,5.25,641),np.linspace(16.8,19.2,241));mask=(rx/5)**2+(rz-18)**2<=1;rf=field_grid(m,b,rx,rz,'final_roi')
    mi,fi,gi,bi=load(ROOT/'reference/initial_mesh.vol',ROOT/'reference/initial_solution.sol');ri=field_grid(mi,bi,rx,rz,'initial_roi')
    figures=[]
    def add(fig,name):figures.append((fig,name))
    fig,axs=plt.subplots(2,1,figsize=(11,9),constrained_layout=True)
    for ax,r,z,title in zip(axs,[i,f],[i['heights_mm'],f['heights_mm']],['Initial: saved eight-variable optimum','Final: twelve independent variables']):
        ax.set_facecolor('#edf2f6');solids(ax,cfg,r['shape_angles_deg'],z,r.get('xs_mm',cfg['geometry_mm']['initial_centers_x_mm']));ax.set(xlim=(-33,33),ylim=(-6,22),xlabel='x [mm]',ylabel='z [mm]',aspect='equal',title=title+' | sizes 5 / 3 / 3 / 5 mm; N40 x1')
    add(fig,'initial_final_geometry')
    fig,ax=plt.subplots(figsize=(12,7),constrained_layout=True);im=ax.pcolormesh(xx,zz,whole,shading='auto',cmap='turbo',vmin=0,vmax=250,rasterized=True);solids(ax,cfg,f['shape_angles_deg'],f['heights_mm'],f['xs_mm']);fig.colorbar(im,ax=ax,label='|B| [mT]; values above 250 mT clipped',extend='max',shrink=.84)
    ax.set(xlim=(-35,35),ylim=(-7,32),xlabel='x [mm]',ylabel='z [mm]',aspect='equal',title=f'Stage 2: four angles + four heights + four horizontal positions\nFinal cold: mean {f["mean_B_T"]*1000:.5f} mT, RMS {f["RMS_ppm"]:.3f} ppm')
    ax.text(.015,.015,'Fixed sizes; all N40 factors 1. Fixed 10 x 2 mm ellipse at (0,18).',transform=ax.transAxes,bbox={'fc':'white','alpha':.9,'ec':'none'},fontsize=9);add(fig,'field_norm_whole')
    fig,ax=plt.subplots(figsize=(12,4),constrained_layout=True);im=ax.pcolormesh(rx,rz,np.where(mask,rf,np.nan),shading='auto',cmap='viridis',rasterized=True);fig.colorbar(im,ax=ax,label='|B| [mT]');ax.add_patch(Ellipse((0,18),10,2,fill=False,ec='black'));ax.plot(0,18,'r+');ax.set(aspect='equal',xlabel='x [mm]',ylabel='z [mm]',title=f'Final fixed ROI: absolute |B|\nCenter {f["center_Bmag_T"]*1000:.6f} mT; mean {f["mean_B_T"]*1000:.6f} mT');add(fig,'field_norm_ROI')
    ip=(ri/(i['center_Bmag_T']*1000)-1)*1e6;fp=(rf/(f['center_Bmag_T']*1000)-1)*1e6;vmax=max(abs(ip[mask]).max(),abs(fp[mask]).max())
    fig,axs=plt.subplots(2,1,figsize=(12,7),constrained_layout=True)
    for ax,data,title,r in zip(axs,[ip,fp],['Initial eight variables','Final twelve variables'],[i,f]):
        im=ax.pcolormesh(rx,rz,np.where(mask,data,np.nan),shading='auto',cmap='RdBu_r',vmin=-vmax,vmax=vmax,rasterized=True);ax.add_patch(Ellipse((0,18),10,2,fill=False,ec='black'));ax.set(aspect='equal',xlabel='x [mm]',ylabel='z [mm]',title=f'{title}: area-mean RMS {r["RMS_ppm"]:.3f} ppm, slope retained')
    fig.colorbar(im,ax=axs,label='(|B| / |B at fixed center| - 1) x 1e6 [ppm]',shrink=.8);add(fig,'ROI_center_normalized_ppm_comparison')
    fig,ax=plt.subplots(figsize=(12,4),constrained_layout=True);span=max(1,float(np.ceil(abs(fp[mask]).max()/100)*100));im=ax.pcolormesh(rx,rz,np.where(mask,fp,np.nan),shading='auto',cmap='RdBu_r',vmin=-span,vmax=span,rasterized=True);ax.add_patch(Ellipse((0,18),10,2,fill=False,ec='black'));ax.plot(0,18,'k+');ax.set(aspect='equal',xlabel='x [mm]',ylabel='z [mm]',title=f'Final center-normalized ppm; area-mean RMS {f["RMS_ppm"]:.3f} ppm\nNo linear slope subtraction');fig.colorbar(im,ax=ax,label='(|B| / |B(center)| - 1) x 1e6 [ppm]');add(fig,'ROI_center_normalized_ppm_final')
    hist=[json.loads(q) for q in (ROOT/'results/iterations.jsonl').read_text().splitlines() if q.strip()];it=[0]+[q['iteration'] for q in hist]
    fig,axs=plt.subplots(4,1,figsize=(10,12),sharex=True,constrained_layout=True);axs[0].plot(it,[i['RMS_ppm']]+[q['RMS_ppm'] for q in hist],'o-',ms=3);axs[0].set(ylabel='Mean-normalized RMS [ppm]',title='Accepted optimizer iterations; remesh jumps logged separately');axs[1].plot(it,[i['mean_B_T']*1000]+[q['mean_B_T']*1000 for q in hist],'o-',color='#c16a17',ms=3);axs[1].set(ylabel='ROI mean |B| [mT]')
    for j in range(4):axs[2].plot(it,[i['heights_mm'][j]]+[q['heights_mm'][j] for q in hist],label=f'Magnet {j+1}')
    axs[2].set(ylabel='Center height [mm]',ylim=(2.8,7.2));axs[2].legend(ncol=4)
    for j in range(4):axs[3].plot(it,[0.]+[q['xs_mm'][j]-cfg['geometry_mm']['initial_centers_x_mm'][j] for q in hist],label=f'Magnet {j+1}')
    axs[3].set(xlabel='Accepted iteration',ylabel='Horizontal shift [mm]',ylim=(-2.1,2.1));axs[3].legend(ncol=4)
    for ax in axs:ax.grid(alpha=.25)
    add(fig,'optimization_history')
    fig,ax=plt.subplots(figsize=(11.7,8.3));ax.axis('off');ax.text(.03,.98,'Stage 2: angle, height and x optimization',va='top',fontsize=19,weight='bold')
    rows=[['Magnet','x [mm]','z [mm]','side [mm]','angle [deg]','N40 factor']]+[[str(j+1),f'{x:.8f}',f'{z:.8f}',str(side),f'{a:.8f}','1'] for j,(x,z,side,a) in enumerate(zip(f['xs_mm'],f['heights_mm'],cfg['geometry_mm']['inner_sizes_mm'],f['shape_angles_deg']))]
    table=ax.table(cellText=rows,cellLoc='center',bbox=[.03,.64,.94,.22]);table.auto_set_font_size(False);table.set_fontsize(10)
    sens=s['sensitivity'];steel=s['steel'];lines=[f'Initial -> final cold RMS: {i["RMS_ppm"]:.6f} -> {f["RMS_ppm"]:.6f} ppm ({s["improvement_RMS_percent"]:.3f}% lower)',f'Final mean / center |B|: {f["mean_B_T"]*1000:.7f} / {f["center_Bmag_T"]*1000:.7f} mT',f'Sampled p2p/mean: {i["sampled_p2p_mean_ppm"]:.3f} -> {f["sampled_p2p_mean_ppm"]:.3f} ppm (not the RMS objective)',f'Center Bx/Bz: {f["center_Bx_Bz_T"][0]*1000:.7f} / {f["center_Bx_Bz_T"][1]*1000:.7f} mT',f'Iterations / objective-gradient evaluations: {opt["accepted_iterations"]} / {opt["objective_and_gradient_evaluations"]}',f'Stop: {opt["stop_reason"]}',f'Cold nonlinear relative residual: {f["state_solve"]["final_relative_residual"]:.3g}',f'Minimum solid distance: {f["minimum_clearance_mm"]:.6f} mm; numerical clearance 0.020 mm',f'RMS changes: fine mesh {sens["fine_mesh"]["delta_RMS_ppm"]:+.5f} ppm; boundary {sens["expanded_boundary"]["delta_RMS_ppm"]:+.5f} ppm',f'ROI integration change: {s["ROI_high_quadrature"]["delta_RMS_ppm"]:+.5f} ppm',f'Steel max sample {steel["max_sampled_B_T"]:.6f} T; table endpoint {steel["table_endpoint_B_T"]:.2f} T',f'Above table endpoint: {steel["samples_above_table_endpoint"]}/{steel["samples"]} samples (not area fraction)', '2D infinite depth; physical 60 mm depth end effects excluded.', 'Provisional steel B-H curve; point maxima near corners depend on mesh.', 'Body and magnetization rotate together. x/z independent. No slope subtraction.']
    ax.text(.03,.60,'\n'.join(lines),fontsize=9.5,va='top',linespacing=1.5);add(fig,'result_and_validation')
    check_stop()
    with PdfPages(ROOT/'figures/angle_x_height12_report.pdf') as pdf:
        for fig,name in figures:fig.savefig(ROOT/'figures'/f'{name}.png',dpi=180);fig.savefig(ROOT/'figures'/f'{name}.pdf');pdf.savefig(fig);plt.close(fig)
    record=dict(figures=[n for _,n in figures],plotting_s=time.perf_counter()-t,source='evaluations/final_cold/mesh.vol + solution.sol',whole_grid_shape=list(whole.shape),ROI_grid_shape=list(rf.shape),color_scale_mT=[0,250],clipped_above_mT=250,angles_deg=f['shape_angles_deg'],heights_mm=f['heights_mm'],xs_mm=f['xs_mm'],solves_invoked=False)
    atomic_json(ROOT/'results/figure_metadata.json',record);status(stage='figures_saved_pending_visual_review');emit('figures_saved',**record)
if __name__=='__main__':main()
