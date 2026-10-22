"""Initial/final stage-1 diagrams, identical-scale ROI maps and optimization history."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
from pathlib import Path
R=Path(__file__).resolve().parents[1];os.environ['MPLCONFIGDIR']=str(R/'.mplconfig')
import json,time
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Ellipse
from matplotlib.colors import TwoSlopeNorm
from matplotlib.backends.backend_pdf import PdfPages
import ngsolve as ng
from netgen.meshing import Mesh as NGMesh
from case_spec import read_case,layout
from solve_initial import B
from native_backend import PointLocationCache

def main():
    start=time.perf_counter();config=read_case()
    settings=json.loads((R/'config/optimization.json').read_text())
    previous=json.loads((R/'reference/previous_cold_verification.json').read_text())['cold']
    initial=json.loads((R/'results/initial.json').read_text())
    cold_verification=json.loads((R/'results/cold_verification.json').read_text())
    final=cold_verification['cold']
    opt=json.loads((R/'results/optimizer_result.json').read_text())
    validation=json.loads((R/'results/accuracy_validation.json').read_text())
    theta=np.array(opt['best']['theta_deg']);strength=np.array(opt['best']['strengths'])
    plan=layout(config);out=R/'figures';out.mkdir(exist_ok=True)
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,
        'figure.constrained_layout.h_pad':.15,'figure.constrained_layout.w_pad':.10})
    figures=[]
    fig,axes=plt.subplots(2,1,figsize=(10,8),layout='constrained')
    for ax,angles,factors,title in zip(axes,[initial['theta_deg'],theta],[initial['strengths'],strength],
        ['z = 7.5 mm: previous magnetization','z = 7.5 mm: optimized magnetization; fixed bodies']):
        for solid in plan['solids']:
            name=solid['name'];color='#526375' if name=='steel' else '#df813f' if name.startswith('mag_inner') else '#8fbad1'
            ax.add_patch(Polygon(solid['vertices_mm'],closed=True,facecolor=color,edgecolor='#26354a',lw=1))
            if name=='steel':continue
            center=np.mean(solid['vertices_mm'],axis=0)
            if name=='mag_left':direction=np.array([0.,2.3])
            elif name=='mag_right':direction=np.array([0.,-2.3])
            else:
                i=int(name.rsplit('_',1)[1]);a=np.deg2rad(angles[i]);direction=1.7*np.array([np.cos(a),np.sin(a)])
                ax.text(center[0],1.2,f'{angles[i]:.2f} deg\ns = {factors[i]:.3f}',ha='center',fontsize=8)
            ax.annotate('',xy=center+direction/2,xytext=center-direction/2,
                        arrowprops=dict(arrowstyle='-|>',lw=1.5,color='#182a3b'))
        ax.add_patch(Ellipse((0,18),10,2,facecolor='#40af8360',edgecolor='#178260'))
        ax.set(xlim=(-33,33),ylim=(-6,21),xlabel='x [mm]',ylabel='z [mm]',title=title)
        ax.set_aspect('equal');ax.grid(alpha=.1)
    figures.append(('01_initial_final_magnetization',fig))
    # Both maps use the same mesh, quadrature-independent display grid and scale.
    x=np.linspace(-5,5,801);z=np.linspace(17,19,161);xx,zz=np.meshgrid(x,z)
    mask=(xx/5)**2+(zz-18)**2<=1+1e-14
    raw=NGMesh(dim=2);raw.Load(str(R/'results/base_mesh/mesh.vol'));mesh=ng.Mesh(raw)
    fes=ng.H1(mesh,order=3,dirichlet='outer');g=ng.GridFunction(fes);field=B(g)
    cache=PointLocationCache();points=cache.prepare(mesh,(xx[mask],zz[mask]),'same_mesh_960',.001)
    maps=[]
    cases=[('z = 7.5 mm: previous magnetization',R/'results/initial.sol',initial),
        ('z = 7.5 mm: optimized result',R/'results/final_cold.sol',final)]
    for _,solution,metric in cases:
        g.Load(str(solution));values=cache.evaluate_prepared(field,points,mesh,'same_mesh_960')
        ppm=np.full(xx.shape,np.nan);ppm[mask]=(np.linalg.norm(values,axis=-1)/metric['center_Bmag_T']-1)*1e6
        maps.append(ppm)
    span=np.ceil(max(np.nanmax(abs(q)) for q in maps)/500)*500
    fig,axes=plt.subplots(1,2,figsize=(11,4.2),layout='constrained')
    for ax,data,(label,_,metric) in zip(axes,maps,cases):
        im=ax.pcolormesh(x,z,np.ma.masked_invalid(data),cmap='RdBu_r',norm=TwoSlopeNorm(0,-span,span),shading='auto',rasterized=True)
        ax.add_patch(Ellipse((0,18),10,2,fill=False,lw=1,color='#253448'));ax.plot(0,18,'k+',ms=5)
        ax.set(xlabel='x [mm]',ylabel='z [mm]',title=f"{label}\nRMS {metric['RMS_ppm']:.2f} ppm | mean {metric['mean_B_T']*1000:.5f} mT")
        ax.set_aspect('equal')
    fig.colorbar(im,ax=axes,label='ppm relative to each ROI CENTER; reported RMS uses AREA MEAN; no detrending',orientation='horizontal',shrink=.8,pad=.08)
    figures.append(('02_initial_final_ROI_center_ppm',fig))
    # Preserve the common-scale comparison above, and expose the final residual
    # pattern on its own un-clipped scale without another field evaluation.
    final_span=max(1.,np.ceil(np.nanmax(abs(maps[-1]))/100)*100)
    fig,ax=plt.subplots(figsize=(10,4.8),layout='constrained')
    im=ax.pcolormesh(x,z,np.ma.masked_invalid(maps[-1]),cmap='RdBu_r',
        norm=TwoSlopeNorm(0,-final_span,final_span),shading='auto',rasterized=True)
    ax.add_patch(Ellipse((0,18),10,2,fill=False,lw=1,color='#253448'));ax.plot(0,18,'k+',ms=5)
    ax.set(xlabel='x [mm]',ylabel='z [mm]',title=f"Optimized z = 7.5 mm | fixed ROI, center-normalized ppm\nArea-mean RMS {final['RMS_ppm']:.2f} ppm | center {final['center_Bmag_T']*1000:.6f} mT")
    ax.set_aspect('equal')
    fig.colorbar(im,ax=ax,label='(|B| / |B(center)| - 1) x 1e6 [ppm]',shrink=.8)
    fig.supxlabel('No linear slope removal. Color range covers every displayed ROI value.',fontsize=9)
    figures.append(('05_final_ROI_center_ppm',fig))
    history=[json.loads(s) for s in (R/'results/iterations.jsonl').read_text().splitlines()]
    its=[0]+[q['iteration'] for q in history]
    fig,axes=plt.subplots(2,1,figsize=(9,6),sharex=True,layout='constrained')
    axes[0].plot(its,[initial['RMS_ppm']]+[q['RMS_ppm'] for q in history],'o-',ms=3,color='#277ca6')
    axes[1].plot(its,[initial['mean_B_T']*1000]+[q['mean_B_T']*1000 for q in history],'o-',ms=3,color='#d87a36')
    axes[0].set(ylabel='ROI RMS [ppm]',title='Accepted optimizer iterations | 4 angles and 4 strength factors')
    rms=[initial['RMS_ppm']]+[q['RMS_ppm'] for q in history]
    if min(rms)>0 and max(rms)/min(rms)>10:axes[0].set_yscale('log')
    axes[1].set(ylabel='ROI mean |B| [mT]',xlabel='Optimizer iteration at the new fixed positions (max 30)')
    for ax in axes:ax.grid(alpha=.2)
    figures.append(('03_optimization_history',fig))
    fig,ax=plt.subplots(figsize=(10,6));ax.axis('off')
    rows=[['Previous z=5 mm best',f"{previous['mean_B_T']*1000:.6f}",f"{previous['RMS_ppm']:.4f}"],
          ['Raised only, L960',f"{initial['mean_B_T']*1000:.6f}",f"{initial['RMS_ppm']:.4f}"],
          ['Raised + optimized, L960',f"{final['mean_B_T']*1000:.6f}",f"{final['RMS_ppm']:.4f}"]]
    for name,q in validation['cases'].items():
        rows.append([f"{name}, L{q['L_m']*1000:.0f}",f"{q['mean_B_T']*1000:.6f}",f"{q['RMS_ppm']:.4f}"])
    table=ax.table(cellText=rows,colLabels=['Case','Mean |B| [mT]','RMS [ppm]'],bbox=[.02,.45,.96,.4])
    table.auto_set_font_size(False);table.set_fontsize(11)
    ax.set_title('Validation at the retained best angles and strengths',fontsize=16)
    steel_records=[validation['baseline_steel_statistics']]+[q['steel_statistics'] for q in validation['cases'].values()]
    steel_max=max(q['max_sampled_B_T'] for q in steel_records)
    steel_counts='; '.join(f"{q['samples_above_table_endpoint']}/{q['samples']}" for q in steel_records)
    text=(f"New-position optimizer iterations: {opt['actual_iterations']} / 30\n"
          f"Objective / gradient calls: {opt['scipy_objective_calls']} / {opt['scipy_gradient_calls']}\n"
          f"Termination: {('USER_REQUESTED_STOP (budget reduced)' if opt.get('user_requested_stop') else opt['message'])} | success: {opt['success']}\n"
          f"Raw projected gradient: {cold_verification['raw_projected_gradient_inf']:.3e} | criterion: {opt['raw_gtol']:.1e}\n"
          f"Inner strength factors: {np.round(strength,5).tolist()} | bounds [0.00, 3.00]\n\n"
          "No mean-field lower bound. No symmetry constraint. No slope subtraction.\n"
          "Fixed square geometry; s=0 keeps magnet material, mur=1.05.\n"
          "Planar infinite-depth approximation; physical depth 60 mm is not modelled.\n"
          "Variable remanence is a virtual model; manufacturable N40 grades are not asserted.\n"
          f"Sampled steel maximum: {steel_max:.5f} T; B-H table ends at 1.91 T (fixed tail extension).\n"
          f"Samples above table / total (base; fine; large boundary): {steel_counts}. Not area fractions.")
    ax.text(.03,.40,text,va='top',fontsize=9.0,linespacing=1.3)
    figures.append(('04_validation',fig))
    with PdfPages(R/'z7p5_optimization_core.pdf') as pdf:
        for name,fig in figures:
            fig.savefig(out/(name+'.png'),dpi=180);pdf.savefig(fig);plt.close(fig)
    current=time.perf_counter()-start
    previous=json.loads((R/'results/figure_timing.json').read_text()) if (R/'results/figure_timing.json').exists() else {}
    record=dict(elapsed_s=previous.get('elapsed_s',0)+current,current_pass_s=current,passes=previous.get('passes',1 if previous else 0)+1,
        png_files=[name+'.png' for name,_ in figures],PDF_pages=len(figures))
    (R/'results/figure_timing.json').write_text(json.dumps(record,indent=2))
    print(json.dumps(record))
if __name__=='__main__':main()
