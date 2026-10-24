"""Render saved initial/final states and summarize; does not solve the FEM."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
from pathlib import Path
import json,time,hashlib
R=Path(__file__).resolve().parents[1]
os.environ['MPLCONFIGDIR']=str(R/'.mplconfig')
import numpy as np
import ngsolve as ng
from netgen.meshing import Mesh as NGMesh
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Ellipse
from matplotlib.path import Path as PlotPath
from case_spec import layout
from matplotlib.colors import LogNorm
from matplotlib.backends.backend_pdf import PdfPages
from solve_initial import B
from native_backend import PointLocationCache
from stationary_fit import StationaryFit
from roi_evaluation import quadrature,metrics_from_vectors


def main():
    started=time.perf_counter();trial=json.loads((R/'config/trial.json').read_text());config=json.loads((R/'config/case.json').read_text())
    result=json.loads((R/'results/optimizer_result.json').read_text());best=json.loads((R/'checkpoints/best.json').read_text())
    base=json.loads((R/'results/final_validation_base.json').read_text());fine=json.loads((R/'results/final_validation_mesh_refined.json').read_text())
    initial=json.loads((R/'results/initial_objective.json').read_text());gradcheck=json.loads((R/'results/gradient_validation.json').read_text())
    raw=NGMesh(dim=2);raw.Load(str(R/'meshes/base/mesh.vol'));mesh=ng.Mesh(raw);fes=ng.H1(mesh,order=3,dirichlet='outer');gf=ng.GridFunction(fes);field=B(gf);cache=PointLocationCache()
    fit=StationaryFit(knot_step=.5);records=[initial,best];data=[]
    xx,zz=np.meshgrid(np.linspace(-46,46,629),np.linspace(-14,74,617));h=.2
    clear=zz>h
    plan=layout(config);polygons=[np.asarray(q['vertices_mm']) for q in plan['solids']]
    points=np.column_stack([xx.ravel(),zz.ravel()])
    for poly in polygons:
        path=PlotPath(poly);clear &= ~path.contains_points(points).reshape(xx.shape)
        for a,b in zip(poly,np.roll(poly,-1,axis=0)):
            d=b-a;u=np.clip(((xx-a[0])*d[0]+(zz-a[1])*d[1])/float(d@d),0,1)
            clear &= ((xx-a[0]-u*d[0])**2+(zz-a[1]-u*d[1])**2)>h*h
    for name,sol,rec in [('initial',R/'inputs/new_initial.sol',initial),('final',R/'results/final_cold_base.sol',best)]:
        gf.Load(str(sol));values=cache.evaluate(field,mesh,(xx,zz),'fixed',.001);mag=np.linalg.norm(values,axis=-1)*1000
        derivatives=[]
        for dx,dz in [(h,0),(0,h)]:
            a=cache.evaluate(field,mesh,(xx+dx,zz+dz),'fixed',.001);b=cache.evaluate(field,mesh,(xx-dx,zz-dz),'fixed',.001)
            derivatives.append((np.linalg.norm(a,axis=-1)-np.linalg.norm(b,axis=-1))/(2*h)*1000)
        gradient=np.sqrt(derivatives[0]**2+derivatives[1]**2);gradient[~clear]=np.nan
        fvals=cache.evaluate(field,mesh,(fit.xx,fit.zz),'fixed',.001);coeff,_=fit.field_coefficients(fvals)
        zs=np.linspace(10,71,2441);curve=np.array([[fit.evaluate(coeff,z)['B_fit_T'],*fit.evaluate(coeff,z)['gradient_T_per_mm']] for z in zs])
        cn=cache.evaluate(field,mesh,(np.zeros_like(zs),zs),'fixed',.001);nmag=np.linalg.norm(cn,axis=-1);native_der=[]
        hc=.05
        for dx,dz in [(hc,0),(0,hc)]:
            vp=cache.evaluate(field,mesh,(np.zeros_like(zs)+dx,zs+dz),'fixed',.001);vm=cache.evaluate(field,mesh,(np.zeros_like(zs)-dx,zs-dz),'fixed',.001)
            native_der.append((np.linalg.norm(vp,axis=-1)-np.linalg.norm(vm,axis=-1))/(2*hc))
        native_curve=np.column_stack([nmag,*native_der])
        roi=dict(config['ROI']);roi['center_mm']=[0,rec['z_mm']]
        rx,rz,w=quadrature(roi,nradius=100,nangle=400);rv=cache.evaluate(field,mesh,(rx,rz),'fixed',.001)
        center=np.asarray(field(mesh(0,rec['z_mm']*.001)));metrics,_=metrics_from_vectors(rv,w,center)
        if name=='initial':
            old_roi=dict(config['ROI']);old_roi['center_mm']=[0,trial['previous_z_mm']]
            ox,oz,ow=quadrature(old_roi,nradius=100,nangle=400)
            ov=cache.evaluate(field,mesh,(ox,oz),'fixed',.001)
            oc=np.asarray(field(mesh(0,trial['previous_z_mm']*.001)))
            om,_=metrics_from_vectors(ov,ow,oc)
            (R/'results/geometry_only_previous_height_ROI.json').write_text(json.dumps(om,indent=2))
        data.append(dict(mag=mag,gradient=gradient,curve=curve,native_curve=native_curve,ROI=metrics))
        np.savetxt(R/'results'/f'{name}_central_line_recovered.csv',np.column_stack([zs,curve,native_curve]),delimiter=',',header='z_mm,B_fit_T,gx_fit_T_per_mm,gz_fit_T_per_mm,B_native_T,gx_native_h0p05_T_per_mm,gz_native_h0p05_T_per_mm',comments='')
    figures=[]
    def decorate(ax,rec,solid_fill=False):
        for i,poly in enumerate(polygons):
            ax.add_patch(Polygon(poly,facecolor=('#737a82' if i==0 else '#f0b567') if solid_fill else 'none',edgecolor='black',lw=.9,zorder=4))
        centers=[tuple(polygons[1].mean(axis=0)),tuple(polygons[2].mean(axis=0))]+[tuple(p) for p in config['geometry_mm']['inner_centers_xz_mm']]
        angles=config['magnet']['main_magnetization_angles_deg']+rec['angles_deg']
        for (cx,cz),angle,strength in zip(centers,angles,[1.,1.]+rec['strengths']):
            if strength<1e-12:
                ax.text(cx,cz,'M=0',ha='center',va='center',fontsize=7,color='black',zorder=5)
                continue
            dx,dz=np.cos(np.deg2rad(angle)),np.sin(np.deg2rad(angle))
            ax.arrow(cx-dx,cz-dz,2*dx,2*dz,width=.08,head_width=.55,color='black',length_includes_head=True,zorder=5)
        ax.add_patch(Ellipse((0,rec['z_mm']),10,2,fill=False,edgecolor='#e0006c',lw=1.5,zorder=6))
        ax.plot(0,rec['z_mm'],'x',color='black',ms=6,zorder=7)
        ax.set(xlim=(-46,46),ylim=(-14,74),xlabel='x (mm)',ylabel='z (mm)');ax.set_aspect('equal')
    fig,axes=plt.subplots(1,2,figsize=(12,8.2),layout='constrained')
    for i,ax in enumerate(axes):
        decorate(ax,records[i],True);ax.set_title(('Initial','Final')[i]+f"; target z={records[i]['z_mm']:.4f} mm")
        for n,((x,z),ss) in enumerate(zip(config['geometry_mm']['inner_centers_xz_mm'],records[i]['strengths']),1):ax.text(x,z+1.6,str(n),ha='center',va='bottom',fontsize=5,zorder=8)
    stop=result['height_optimizer']['message'] if result.get('height_optimizer') else (result.get('failure') or {}).get('message','Unknown stop')
    extra='; separately recorded bound correction' if (R/'results/final_bound_projection.json').exists() else ''
    fig.suptitle('80 x 12 mm yoke + same-steel wedges; main bodies/source rotated outward15deg\n30 fixed3mm inner bodies in5 layers; ellipse is reference only\nStop: '+stop+extra)
    figures.append(('configuration_initial_final',fig))
    fig,axes=plt.subplots(2,1,figsize=(12,8.4),layout='constrained')
    for i,ax in enumerate(axes):
        decorate(ax,records[i],True);ax.set_ylim(-14,25)
        for n,(x,z) in enumerate(config['geometry_mm']['inner_centers_xz_mm'],1):
            ax.text(x,z+1.6,str(n),ha='center',va='bottom',fontsize=8,zorder=8)
        ax.set_title(('Initial','Final')[i]+f" magnetization; target z={records[i]['z_mm']:.4f} mm is above this detail view")
    fig.suptitle('Five rows; 30 numbered magnets; fixed bodies; left/right magnetic pairing only')
    figures.append(('configuration_magnets_detail',fig))
    fig,axes=plt.subplots(1,2,figsize=(12,8.2),layout='constrained')
    for i,ax in enumerate(axes):
        im=ax.pcolormesh(xx,zz,data[i]['mag'],shading='auto',vmin=0,vmax=150,cmap='turbo',rasterized=True);decorate(ax,records[i]);ax.set_title(('Initial','Final')[i])
    fig.colorbar(im,ax=axes,label='|B| (mT), values above 150 mT clipped',shrink=.8)
    fig.suptitle('Absolute flux-density norm; saved states, identical geometry and color scale')
    figures.append(('Bnorm_initial_final',fig))
    fig,axes=plt.subplots(1,2,figsize=(12,8.2),layout='constrained')
    for i,ax in enumerate(axes):
        im=ax.pcolormesh(xx,zz,data[i]['gradient'],shading='auto',norm=LogNorm(.001,10),cmap='viridis',rasterized=True);decorate(ax,records[i],True);ax.set_title(('Initial','Final')[i])
    fig.colorbar(im,ax=axes,label='|grad |B|| (mT/mm), log scale 0.001–10',shrink=.8)
    fig.suptitle('Air above yoke: central differences h=0.2 mm; interfaces excluded\nPoint constraints use the independently checked smooth recovery')
    figures.append(('spatial_gradient_initial_final',fig))
    fig,axes=plt.subplots(3,1,figsize=(8.5,8.5),sharex=True,layout='constrained')
    for i in range(2):
        for j,ax in enumerate(axes):
            ax.plot(zs,data[i]['native_curve'][:,j]*(1000 if j==0 else 1e6),color=f'C{i}',label=('Initial FEM','Final FEM')[i]);ax.plot(zs,data[i]['curve'][:,j]*(1000 if j==0 else 1e6),ls='--',color=f'C{i}',alpha=.65,label=('Initial fit','Final fit')[i]);ax.axvline(records[i]['z_mm'],ls=':',color=('C0','C1')[i]);ax.grid(alpha=.2)
    for ax,label in zip(axes,['|B| (mT)','d|B|/dx (µT/mm)','d|B|/dz (µT/mm)']):
        ax.set_ylabel(label);ax.axvspan(70,71,color='gray',alpha=.15,label='outside search window');ax.legend()
    axes[1].axhline(0,color='k',lw=.7);axes[2].axhline(0,color='k',lw=.7);axes[-1].set_xlabel('z at x=0 (mm)')
    fig.suptitle('Central line: native FEM (solid, differences h=0.05 mm) and recovered fit (dashed)\nOptimization window 10-70 mm; low-field cusp is not a certified stationary branch')
    figures.append(('central_line_comparison',fig))
    gf.Load(str(R/'results/final_cold_base.sol'));z0=best['z_mm']
    rx,rz=np.meshgrid(np.linspace(-5,5,501),np.linspace(z0-1,z0+1,161));mask=(rx/5)**2+((rz-z0)/1)**2<=1
    rv=cache.evaluate(field,mesh,(rx,rz),'fixed',.001);rm=np.linalg.norm(rv,axis=-1);center=np.linalg.norm(field(mesh(0,z0*.001)));ppm=(rm/center-1)*1e6;ppm[~mask]=np.nan
    fig,ax=plt.subplots(figsize=(11,3.8),layout='constrained');im=ax.pcolormesh(rx,rz,ppm,shading='auto',cmap='coolwarm',rasterized=True)
    ax.add_patch(Ellipse((0,z0),10,2,fill=False,color='k'));ax.set_aspect('equal');ax.set(xlabel='x (mm)',ylabel='z (mm)',title='Reference ellipse at final stationary height: center-normalized ppm\nROI uniformity was not optimized; no linear trend removed')
    fig.colorbar(im,ax=ax,label='(|B| / center |B| − 1) × 10⁶ ppm');figures.append(('final_ROI_center_ppm',fig))
    prior_history=[]
    current_history=[json.loads(l) for l in (R/'results/iterations.jsonl').read_text().splitlines()]
    history=prior_history+current_history
    for i,rec in enumerate(history,1):rec['display_iteration']=i;rec['recovery_knot_mm']=.5
    (R/'results/iterations_all_stages.json').write_text(json.dumps(history,indent=2))
    fig,axes=plt.subplots(2,1,figsize=(8.5,6.5),sharex=True,layout='constrained');its=[r['display_iteration'] for r in history]
    axes[0].plot(its,[r['z_mm'] for r in history],'o-');axes[0].set_ylabel('Candidate height (mm)')
    axes[1].semilogy(its,[max(abs(r['gradient_T_per_mm'][0])*1e6,1e-12) for r in history],'o-',label='|gx|')
    axes[1].semilogy(its,[max(abs(r['gradient_T_per_mm'][1])*1e6,1e-12) for r in history],'o-',label='|gz|')
    axes[1].set(xlabel='SLSQP callback (feasibility + height phases)',ylabel='Recovered |gradient| (µT/mm)');axes[1].legend()
    for ax in axes:
        ax.grid(alpha=.2)
    fig.suptitle('A80 geometry; 15 LR pairs; only gz constrained; gx monitored; 0.5 mm recovery knots\nFeasibility and height phases included; intermediate candidates may violate constraints');figures.append(('optimization_history',fig))
    with PdfPages(R/'stationary_height_trial_report.pdf') as pdf:
        for name,fig in figures:fig.savefig(R/'figures'/f'{name}.png',dpi=160,bbox_inches='tight',pad_inches=.12);pdf.savefig(fig,bbox_inches='tight',pad_inches=.12);plt.close(fig)
    physical=np.array([q['gradient_T_per_mm'] for q in fine['recovery_checks']]);spread=np.max(abs(physical),axis=0)
    summary=dict(initial=initial,final=best,cold_base=base['cold'],cold_refined=fine['cold'],
        initial_reference_ROI=data[0]['ROI'],final_reference_ROI=base['ROI_metrics'][1],refined_reference_ROI=fine['ROI_metrics'][1],
        recovered_root_height_base_mm=base['recovery_checks'][0]['vertical_roots_z_mm'],
        recovered_root_height_refined_mm=fine['recovery_checks'][0]['vertical_roots_z_mm'],
        final_refined_recovery_gradient_max_abs_T_per_mm=spread.tolist(),
        provisional_initial_gradient_tolerance_T_per_mm=trial['provisional_physical_gradient_tolerance_T_per_mm'],
        optimizer=result,height_gain_mm=best['z_mm']-initial['z_mm'],new_push=False,external_transfer=False,
        gradient_verification=gradcheck,figure_and_report_s=time.perf_counter()-started,
        limits=['Local trial, not global maximum proof','Recovered |B| derivatives have mesh/fit error; exact continuum feasibility not certified',
                'Finite10..70mm height window; any upper-bound candidate is censored','No field-strength lower bound; zero field rejected only as a nondifferentiable numerical condition',
                '2D infinite depth; reference ellipse statistics are not the objective','Optimization uses+/-960mm; a separate expanded+/-1920mm check is recorded'])
    (R/'results/summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    with (R/'results/render_history.jsonl').open('a',encoding='utf-8') as f:
        f.write(json.dumps({'elapsed_s':summary['figure_and_report_s'],'figures':len(figures),'zero_strength_arrows_suppressed':True})+'\n')
    print(json.dumps({'event':'figures_complete','figures':len(figures),'height_gain_mm':summary['height_gain_mm'],'elapsed_s':summary['figure_and_report_s']}),flush=True)


if __name__=='__main__':main()
