"""Plot saved final cold solution only; no state solve or optimizer invocation."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import tempfile
os.environ['MPLCONFIGDIR']=tempfile.mkdtemp(prefix='ngsolve-stage2-mpl-')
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

plt.rcParams.update({'font.size':10,'axes.titlesize':12,'axes.labelsize':11,'figure.facecolor':'white','savefig.facecolor':'white','figure.constrained_layout.w_pad':.16,'figure.constrained_layout.h_pad':.16})

def load(meshpath,solpath,cfg):
    mesh=ng.Mesh(str(meshpath));fes=ng.H1(mesh,order=cfg['numerics']['order'],dirichlet='outer');g=ng.GridFunction(fes);g.Load(str(solpath));return mesh,fes,g,B(g)

def grid(mesh,field,x,z,tag):
    cache=PointLocationCache(max_bytes=128*1024**2);p=cache.prepare(mesh,(x,z),tag,.001);values=cache.evaluate_prepared(field,p,mesh,tag);return np.linalg.norm(values,axis=-1)

def solids(ax,cfg,angles,labels=True):
    plan=layout(cfg,angles)
    for item in plan['solids']:
        pts=np.asarray(item['vertices_mm']);ax.add_patch(Polygon(pts,fill=False,edgecolor='white',linewidth=2.2,zorder=4));ax.add_patch(Polygon(pts,fill=False,edgecolor='#172232',linewidth=.9,zorder=5))
    centers=[(-25,5),(25,5)]+[(x,cfg['geometry_mm']['inner_center_z']) for x in cfg['geometry_mm']['inner_centers_x_mm']]
    directions=[90,-90]+angles
    for j,((x,z),a) in enumerate(zip(centers,directions)):
        r=np.deg2rad(a);length=4 if j<2 else (2.6 if j in (2,5) else 1.8);dx=length*np.cos(r);dz=length*np.sin(r)
        ax.arrow(x-dx/2,z-dz/2,dx,dz,head_width=.65,head_length=.75,length_includes_head=True,fc='white',ec='#172232',linewidth=.6,zorder=7)
        if labels and j>=2:ax.text(x,12.0,f'{j-1}',ha='center',va='bottom',color='#172232',fontsize=9,zorder=7)
    ax.add_patch(Ellipse((0,18),10,2,fill=False,color='white',lw=2.5,zorder=5));ax.add_patch(Ellipse((0,18),10,2,fill=False,color='#101820',lw=1,zorder=6));ax.plot(0,18,'k+',ms=6,zorder=7)

def main():
    policy=resource_policy()
    cfg=read_case();s=json.loads((ROOT/'results/final_summary.json').read_text());final=s['final_cold'];initial=s['initial'];theta=final['shape_angles_deg'];started=time.perf_counter();status(stage='drawing_saved_solutions')
    mesh,fes,g,field=load(ROOT/'evaluations'/final['tag']/'mesh.vol',ROOT/'evaluations'/final['tag']/'solution.sol',cfg)
    xx,zz=np.meshgrid(np.linspace(-35,35,901),np.linspace(-7,32,501));whole=grid(mesh,field,xx,zz,'whole_final')*1000
    rx,rz=np.meshgrid(np.linspace(-5.25,5.25,641),np.linspace(16.8,19.2,241));mask=(rx/5)**2+(rz-18)**2<=1;rf=grid(mesh,field,rx,rz,'ROI_final')*1000
    mi,fi,gi,bi=load(ROOT/'reference/initial_mesh.vol',ROOT/'reference/initial_solution.sol',cfg);ri=grid(mi,bi,rx,rz,'ROI_initial')*1000
    figures=[];names=[]
    fig,axs=plt.subplots(2,1,figsize=(11,9),constrained_layout=True)
    for ax,angles,label in zip(axs,[initial['shape_angles_deg'],theta],['Raised only: previous stage2 final angles','Raised and optimized: new stage2 angles']):
        ax.set_facecolor('#edf2f6');solids(ax,cfg,angles)
        ax.set(xlim=(-33,33),ylim=(-6,22),xlabel='x [mm]',ylabel='z [mm]',aspect='equal',title=label+' | all centers z=7 mm')
    figures.append(fig);names.append('initial_final_geometry')
    fig,ax=plt.subplots(figsize=(12,7),constrained_layout=True);im=ax.pcolormesh(xx,zz,whole,shading='auto',cmap='turbo',vmin=0,vmax=250,rasterized=True);solids(ax,cfg,theta)
    fig.colorbar(im,ax=ax,label='|B| [mT]; values above 250 mT clipped',extend='max',shrink=.84)
    ax.set(xlabel='x [mm]',ylabel='z [mm]',xlim=(-35,35),ylim=(-7,32),aspect='equal',title=f'Stage 2: body + magnetization rotation, fixed N40\nFinal cold solution: mean {final["mean_B_T"]*1000:.4f} mT, RMS {final["RMS_ppm"]:.2f} ppm')
    ax.text(.02,.02,'All centers z=7 mm. Outer squares 5 mm; inner 3 mm. Fixed ROI: 10 x 2 mm at (0,18).',transform=ax.transAxes,fontsize=9,bbox={'fc':'white','alpha':.9,'ec':'none'})
    figures.append(fig);names.append('field_norm_whole')
    fig,ax=plt.subplots(figsize=(12,4),constrained_layout=True);masked=np.where(mask,rf,np.nan);im=ax.pcolormesh(rx,rz,masked,shading='auto',cmap='viridis',rasterized=True);fig.colorbar(im,ax=ax,label='|B| [mT]')
    ax.add_patch(Ellipse((0,18),10,2,fill=False,ec='#101820',lw=1));ax.plot(0,18,'r+',ms=8);ax.set(xlabel='x [mm]',ylabel='z [mm]',aspect='equal',title=f'Final fixed ROI: absolute magnetic flux density |B|\nCenter {final["center_Bmag_T"]*1000:.6f} mT; mean {final["mean_B_T"]*1000:.6f} mT')
    figures.append(fig);names.append('field_norm_ROI')
    ip=(ri/(initial['center_Bmag_T']*1000)-1)*1e6;fp=(rf/(final['center_Bmag_T']*1000)-1)*1e6;vmax=max(float(np.max(abs(ip[mask]))),float(np.max(abs(fp[mask]))))
    fig,axs=plt.subplots(2,1,figsize=(12,7),constrained_layout=True)
    for ax,data,label,result in zip(axs,[ip,fp],['Initial','Final cold'],[initial,final]):
        im=ax.pcolormesh(rx,rz,np.where(mask,data,np.nan),shading='auto',cmap='RdBu_r',vmin=-vmax,vmax=vmax,rasterized=True);ax.add_patch(Ellipse((0,18),10,2,fill=False,ec='black',lw=1));ax.set(aspect='equal',xlabel='x [mm]',ylabel='z [mm]',title=f'{label}: mean-normalized RMS {result["RMS_ppm"]:.2f} ppm; slope retained')
    fig.colorbar(im,ax=axs,label='(|B| / |B at fixed center| - 1) [ppm]',shrink=.8)
    figures.append(fig);names.append('ROI_center_normalized_ppm_comparison')
    final_span=max(1.,float(np.ceil(np.max(abs(fp[mask]))/100)*100))
    fig,ax=plt.subplots(figsize=(11,4),constrained_layout=True)
    im=ax.pcolormesh(rx,rz,np.where(mask,fp,np.nan),shading='auto',cmap='RdBu_r',vmin=-final_span,vmax=final_span,rasterized=True)
    ax.add_patch(Ellipse((0,18),10,2,fill=False,ec='black',lw=1));ax.plot(0,18,'k+')
    ax.set(aspect='equal',xlabel='x [mm]',ylabel='z [mm]',title=f'Final stage2 z=7 mm | center-normalized ppm\nArea-mean RMS {final["RMS_ppm"]:.2f} ppm; no slope subtraction')
    fig.colorbar(im,ax=ax,label='(|B| / |B(center)| - 1) x 1e6 [ppm]')
    figures.append(fig);names.append('ROI_center_normalized_ppm_final')
    hist=[json.loads(l) for l in (ROOT/'results/iterations.jsonl').read_text().splitlines() if l.strip()] if (ROOT/'results/iterations.jsonl').exists() else []
    fig,axs=plt.subplots(2,1,figsize=(10,7),sharex=True,constrained_layout=True);its=[0]+[r['iteration'] for r in hist];rms=[initial['RMS_ppm']]+[r['RMS_ppm'] for r in hist];mean=[initial['mean_B_T']*1000]+[r['mean_B_T']*1000 for r in hist]
    axs[0].plot(its,rms,'o-',ms=3,lw=1.5);axs[0].set(ylabel='Mean-normalized RMS [ppm]',title='Accepted optimizer iterations (remesh jumps recorded separately)');axs[0].grid(alpha=.25)
    axs[1].plot(its,mean,'o-',ms=3,color='#d27018');axs[1].set(xlabel='Global accepted iteration',ylabel='ROI mean |B| [mT]');axs[1].grid(alpha=.25)
    figures.append(fig);names.append('optimization_history')
    fig,ax=plt.subplots(figsize=(11.7,8.3));ax.axis('off');opt=s['optimizer'];sens=s['sensitivity']
    rows=[['Magnet','center x [mm]','side [mm]','angle [deg]','N40 multiplier']]+[[str(i+1),f'{x:.9f}',str(size),f'{a:.8f}','1'] for i,(x,size,a) in enumerate(zip(cfg['geometry_mm']['inner_centers_x_mm'],cfg['geometry_mm']['inner_sizes_mm'],theta))]
    ax.text(.03,.98,'Stage 2 optimization: results and validation',fontsize=19,va='top',weight='bold');table=ax.table(cellText=rows,cellLoc='center',bbox=[.03,.64,.94,.22]);table.auto_set_font_size(False);table.set_fontsize(10)
    lines=[f'Initial -> final cold RMS: {initial["RMS_ppm"]:.6f} -> {final["RMS_ppm"]:.6f} ppm ({s["improvement_RMS_percent"]:.3f}% reduction)',f'Final center Bx/Bz: {final["center_Bx_Bz_T"][0]*1000:.7f} / {final["center_Bx_Bz_T"][1]*1000:.7f} mT',f'Final center norm / ROI mean: {final["center_Bmag_T"]*1000:.7f} / {final["mean_B_T"]*1000:.7f} mT',f'Accepted iterations: {opt["accepted_iterations"]}; objective/gradient evaluations: {opt["objective_and_gradient_evaluations"]}',f'Stop: {opt["stop_reason"]}',f'Cold final residual: {final["state_solve"]["final_relative_residual"]:.3g}',f'RMS changes: fine mesh {sens["fine_mesh"]["delta_RMS_ppm"]:+.4f} ppm; larger boundary {sens["expanded_boundary"]["delta_RMS_ppm"]:+.4f} ppm',f'ROI integration change: {s["ROI_high_quadrature"]["delta_RMS_ppm"]:+.5f} ppm',f'Steel sampled max: {s["steel"]["max_sampled_B_T"]:.6f} T; table endpoint {s["steel"]["table_endpoint_B_T"]:.2f} T',f'Steel samples above endpoint: {s["steel"]["samples_above_table_endpoint"]}/{s["steel"]["samples"]} (count fraction, not area)', '2D infinite-depth approximation; real 60 mm depth end effects are excluded.', 'Published provisional steel law; sharp-corner maxima are mesh dependent.', 'All angles rotate square bodies and magnetization together. No slope subtraction.']
    previous=json.loads((ROOT/'reference/previous_stage2_cold.json').read_text())
    lines.insert(0,f'Previous z=5 mm stage2 cold: RMS {previous["RMS_ppm"]:.3f} ppm; mean {previous["mean_B_T"]*1000:.6f} mT')
    lines.insert(1,'This case: all four centers z=7 mm; fixed sizes 5 / 3 / 3 / 5 mm; N40 factor 1.')
    ax.text(.03,.60,'\n'.join(lines),fontsize=9.5,va='top',linespacing=1.5)
    figures.append(fig);names.append('result_and_validation')
    with PdfPages(ROOT/'figures/stage2_optimization_report.pdf') as pdf:
        for fig,name in zip(figures,names):fig.savefig(ROOT/'figures'/f'{name}.png',dpi=180);fig.savefig(ROOT/'figures'/f'{name}.pdf');pdf.savefig(fig);plt.close(fig)
    record={'source':f'evaluations/{final["tag"]}/mesh.vol and solution.sol; reference initial files','whole_grid_shape':list(whole.shape),'ROI_grid_shape':list(rf.shape),'whole_color_scale_mT':[0,250],'whole_values_clipped_above_mT':250,'ROI_absolute_scale':'automatic from final ellipse values','ppm_scale':'same symmetric scale for initial and final; normalized to each fixed center |B|','body_angles_deg':theta,'plotting_s':time.perf_counter()-started,'solve_invoked':False,'figures':names}
    prior=ROOT/'results/figure_metadata.json';previous=json.loads(prior.read_text()) if prior.exists() else {}
    record.update(total_plotting_s=record['plotting_s']+previous.get('total_plotting_s',previous.get('plotting_s',0.)),resource_policy=policy,layout_padding_inches=.16)
    atomic_json(ROOT/'results/figure_metadata.json',record);status(stage='figures_saved_pending_visual_review');emit('figures_saved',**record)
if __name__=='__main__':main()
