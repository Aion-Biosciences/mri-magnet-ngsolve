"""Same-D25-ROI comparisons, figures and a self-contained Japanese report."""
from pathlib import Path
import base64,csv,gc,html,json,time
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.patches import Rectangle,Ellipse
from matplotlib.tri import Triangulation
import axisym as a
from shape_adjoint import face_map
from run_roi25 import load
from optimization_run import write_json
from validate_roi25 import arrays,differences

ROOT=a.BASE;OUT=ROOT/'deliverables'
LABELS={'previous30':'D20-selected shape at D25 ROI','optimized':'Re-optimized at D25 ROI'}
COLORS={'previous30':'#3267a8','optimized':'#d9781e'}
def csvout(name,rows):
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
def save(fig,name):fig.savefig(OUT/name,dpi=180);plt.close(fig)
def table(rows):
    keys=list(rows[0]);return '<table><tr>'+''.join('<th>'+html.escape(k)+'</th>' for k in keys)+'</tr>'+''.join('<tr>'+''.join('<td>'+html.escape(f'{r[k]:.9g}' if isinstance(r[k],float) else str(r[k]))+'</td>' for k in keys)+'</tr>' for r in rows)+'</table>'
def picture(name):return '<img alt="'+name+'" src="data:image/png;base64,'+base64.b64encode((OUT/name).read_bytes()).decode()+'">'
def main():
    start=time.perf_counter();summary=load(ROOT/'study/final_summary.json');assert summary['validation_passed'];opt=summary['optimization']
    rows=summary['comparison_same_D25_ROI'];cases=list(LABELS);materials=['sensors2024','ma2015'];u,M=face_map();r=50*u
    params={'previous30':np.array(opt['initial_p_mm']),'optimized':np.array(opt['selected_p_mm'])}
    metrics={(row['case'],row['material']):row for row in rows}
    data={(c,m):arrays(f'common_{c}_{m}') for c in cases for m in materials}
    csvout('comparison_same_D25_ROI.csv',rows)
    convergence=[]
    for job in summary['independent_jobs']:
        v=job['result'];m=v['metrics']['192']
        convergence.append({'case':job['case'],'material':job['material'],'evaluation':job['name'],
                            'L_m':v['L_m'],'h_factor':v['h_factor'],'order':v['order'],'tol':v['tol'],'ndof':v['ndof'],
                            'rms_n24_ppm':v['metrics']['24']['rms_ppm'],'rms_n96_ppm':v['metrics']['96']['rms_ppm'],
                            'rms_n192_ppm':m['rms_ppm'],'center_T':m['center_T'],'gradient_T_m':m['gradient_T_m'],
                            'wall_s':v['times_s']['wall']})
    csvout('mesh_and_solver_convergence.csv',convergence)
    profiles=[{'case':c,'r_mm':float(x),'front_z_mm':float(z),'back_z_mm':-8.,'thickness_mm':float(z+8)} for c in cases for x,z in zip(r,M@params[c])]
    csvout('profiles_same_D25_ROI.csv',profiles)
    fielddiff=[]
    for mat in materials:
        d=differences(data['previous30',mat],data['optimized',mat]);fielddiff.append({'material':mat,**{k+'_weighted_RMS_difference':v for k,v in d.items()}})
    csvout('field_changes_same_D25_ROI.csv',fielddiff)
    history=load(ROOT/'study/optimization/result.json');sequence=[history['calls'][0]]+history['history']
    histrows=[{'iteration':i,**{k:v[k] for k in ['elapsed_s','J','J_B','J_t','J_regularization','rms_ppm','center_T','gradient_T_m','thickness_mean_mm','thickness_std_mm','min_thickness_mm','max_thickness_mm']}} for i,v in enumerate(sequence)]
    csvout('optimization_history.csv',histrows)
    plt.rcParams.update({'font.size':10,'axes.titlesize':12,'axes.labelsize':10,'figure.facecolor':'white','axes.spines.top':False,'axes.spines.right':False})
    fig,axs=plt.subplots(1,2,figsize=(13.4,4.7),layout='constrained')
    for c in cases:
        front=M@params[c];xx=np.r_[-r[::-1],r[1:]];zz=np.r_[front[::-1],front[1:]]
        axs[0].plot(xx,zz,lw=2,color=COLORS[c],label=LABELS[c]);axs[1].plot(r,front+8,lw=2,color=COLORS[c],label=f'{LABELS[c]}: SD {metrics[c,"sensors2024"]["thickness_std_mm"]:.3f} mm')
    axs[0].plot([-50,50],[-8,-8],color='.3');axs[0].add_patch(Rectangle((-50,-18),100,10,fc='#edb3ac',ec='#9c5e58',alpha=.7));axs[0].text(0,-13,'N40, +z magnetization',ha='center')
    for x in [-50,50]:axs[0].plot([x,x],[-8,0],color='.3')
    axs[0].add_patch(Ellipse((0,25),25,3,fill=False,ec='#ad8b20',lw=2));axs[0].text(15,25,'Fixed D25 / T3 ROI',va='center')
    axs[0].set(xlabel='Signed radius (mm)',ylabel='z (mm)',title='D100 / H25 / fixed back z = -8 mm',ylim=(-20,29));axs[0].set_aspect('equal');axs[0].legend(fontsize=8,loc='upper left')
    axs[1].axhline(8,color='.6',ls=':');axs[1].set(xlabel='Radius r (mm)',ylabel='Actual physical thickness (mm)',title='Uniform dr/R thickness variance',xlim=(0,50));axs[1].legend(fontsize=8)
    for ax in axs:ax.grid(alpha=.2)
    save(fig,'01_ROI25_shape_comparison.png')
    ref=data['previous30','sensors2024'];tri=Triangulation(ref['r_mm'],ref['z_mm']-25);theta=np.linspace(-np.pi/2,np.pi/2,400);ox=12.5*np.cos(theta);oz=1.5*np.sin(theta)
    fig,axs=plt.subplots(2,3,figsize=(13.8,7.1),layout='constrained')
    for j,key in enumerate(['Br_T','Bz_T','Bmag_T']):
        vals=np.concatenate([data[c,'sensors2024'][key]*1000 for c in cases]);levels=np.linspace(vals.min(),vals.max(),35)
        for i,c in enumerate(cases):
            ax=axs[i,j];cs=ax.tricontourf(tri,data[c,'sensors2024'][key]*1000,levels=levels,cmap='viridis');ax.plot(ox,oz,color='.5',lw=.4)
            ax.set(xlabel='r (mm)',ylabel='z - H (mm)',xlim=(0,12.5),ylim=(-1.5,1.5),title=LABELS[c]+'\n'+key.replace('_T',''))
        fig.colorbar(cs,ax=axs[:,j],label='mT; shared component scale',shrink=.85)
    fig.suptitle('Primary steel: identical D25 physical evaluation points and fine reference mesh')
    save(fig,'02_ROI25_fields.png')
    fig,axs=plt.subplots(2,3,figsize=(14.4,7.3),layout='constrained')
    limit=max(abs(data[c,m]['residual_ppm']).max() for c in cases for m in materials);diff_limit=max(abs(data['optimized',m]['residual_ppm']-data['previous30',m]['residual_ppm']).max() for m in materials)
    for i,mat in enumerate(materials):
        for j,c in enumerate(cases):
            cs=axs[i,j].tricontourf(tri,data[c,mat]['residual_ppm'],levels=np.linspace(-limit,limit,41),cmap='RdBu_r')
            axs[i,j].set_title(f'{LABELS[c]}\n{mat}: RMS {metrics[c,mat]["rms_ppm"]:.4f} ppm')
        delta=data['optimized',mat]['residual_ppm']-data['previous30',mat]['residual_ppm']
        cd=axs[i,2].tricontourf(tri,delta,levels=np.linspace(-diff_limit,diff_limit,41),cmap='RdBu_r');axs[i,2].set_title(f'New minus previous residual\n{mat}; individual center normalization')
    for ax in axs.ravel():ax.plot(ox,oz,color='.5',lw=.4);ax.set(xlabel='r (mm)',ylabel='z - H (mm)',xlim=(0,12.5),ylim=(-1.5,1.5))
    fig.colorbar(cs,ax=axs[:,:2],label='Signed residual (ppm)',shrink=.85);fig.colorbar(cd,ax=axs[:,2],label='Residual difference (ppm)',shrink=.85)
    fig.suptitle('Height-linear trend removed; all panels use the SAME D25/T3/H25 ROI')
    save(fig,'03_ROI25_residual_ppm.png')
    fig,axs=plt.subplots(2,2,figsize=(12.8,8),layout='constrained');x=np.arange(len(sequence))
    for key,label,style in [('J','Total','-'),('J_B','Magnetic','--'),('J_regularization','Thickness term',':')]:axs[0,0].plot(x,[v[key] for v in sequence],style,label=label,lw=2)
    axs[0,0].set_yscale('log');axs[0,0].set(title='Fixed inherited lambda; total-objective convergence',ylabel='Dimensionless objective');axs[0,0].legend(loc='upper left',bbox_to_anchor=(.10,.98),fontsize=9)
    inset=axs[0,0].inset_axes([.48,.38,.49,.38]);tail=max(0,len(sequence)-30);inset.plot(x[tail:],[v['J'] for v in sequence[tail:]],color='#3267a8');inset.set_title('Final 30 iterations: total',fontsize=8);inset.tick_params(labelsize=7);inset.ticklabel_format(axis='y',useOffset=False)
    axs[0,1].plot(x,[v['rms_ppm'] for v in sequence]);axs[0,1].axhline(100,color='.5',ls=':',label='100 ppm is not a stop rule');axs[0,1].set_yscale('log');axs[0,1].set(title='RMS during the complete run',ylabel='Residual RMS (ppm)');axs[0,1].legend(fontsize=8)
    for key,label in [('thickness_mean_mm','Mean'),('thickness_std_mm','SD'),('min_thickness_mm','Minimum')]:axs[1,0].plot(x,[v[key] for v in sequence],label=label)
    axs[1,0].set(title='Actual thickness moments and minimum',ylabel='mm');axs[1,0].legend(loc='center right',bbox_to_anchor=(.99,.25),fontsize=9)
    axs[1,1].plot(x,[v['elapsed_s'] for v in sequence]);axs[1,1].set(title=f'{opt["callback_iterations"]} iterations / {opt["stop_reason"]}',ylabel='Elapsed optimization time (s)')
    for ax in axs.ravel():ax.set_xlabel('SLSQP callback iteration');ax.grid(alpha=.2)
    if opt.get('optimization_stages'):
        cuts=np.cumsum([stage['iterations'] for stage in opt['optimization_stages']])[:-1]
        for cut in cuts:
            for index,ax in enumerate(axs.ravel()):ax.axvline(cut,ymax=.35 if index==0 else 1.,color='#8855aa',ls='--',lw=.9,alpha=.65)
            axs[1,1].text(cut+1,.04,'Restart after iteration limit',rotation=90,fontsize=7,color='#774499',transform=axs[1,1].get_xaxis_transform(),va='bottom')
    save(fig,'04_ROI25_history.png')
    fig,axs=plt.subplots(1,3,figsize=(14,4.5),layout='constrained')
    for j,mat in enumerate(materials):
        prefix='primary' if mat=='sensors2024' else 'sensitivity'
        for c in cases:
            reference=metrics[c,mat]['rms_ppm'];levels=['coarse','medium','fine'] if mat=='sensors2024' else ['medium','fine'];hh=[1.,.5,.25] if mat=='sensors2024' else [.5,.25]
            vals=[load(ROOT/'results'/f'{c}_{prefix}_{level}'/'result.json')['metrics']['192']['rms_ppm']-reference for level in levels]
            axs[j].plot(hh,vals,'o-',label=LABELS[c],color=COLORS[c])
        axs[j].set_yscale('symlog',linthresh=1e-5);axs[j].set_xticks(hh)
        xlabel='Independent mesh h: 1/p3, 0.5/p4, 0.25/p4' if mat=='sensors2024' else 'Independent mesh h (both order 4)'
        axs[j].axhline(0,color='.5',ls=':');axs[j].set(xlabel=xlabel,ylabel='RMS minus common fine result (ppm)',title=mat);axs[j].legend(fontsize=7)
    xp=np.arange(2);prim=[metrics[c,'sensors2024'] for c in cases]
    axs[2].bar(xp,[v['J_B'] for v in prim],label='J_B',color='#3267a8');axs[2].bar(xp,[v['J_regularization'] for v in prim],bottom=[v['J_B'] for v in prim],label='lambda J_t',color='#d9781e')
    axs[2].set(xticks=xp,xticklabels=['Previous at D25','Optimized D25'],ylabel='Dimensionless objective',title='Same D25 ROI and same fixed lambda');axs[2].legend()
    for ax in axs:ax.grid(axis='y',alpha=.2)
    save(fig,'05_ROI25_convergence.png')
    fig,axs=plt.subplots(1,2,figsize=(12,4.7),layout='constrained');xx=np.linspace(-75,75,301);zz=np.linspace(-23,67,241);X,Z=np.meshgrid(xx,zz)
    for ax,c in zip(axs,cases):
        folder=ROOT/'results'/f'{c}_primary_fine';mesh=a.ng.Mesh(str(folder/'mesh.vol'));fes=a.ng.H1(mesh,order=4,dirichlet='outer');g=a.ng.GridFunction(fes);g.Load(str(folder/'solution.sol'))
        val=np.asarray(a.B(g)(mesh(abs(X).ravel()*.001,Z.ravel()*.001)));bx=val[:,0].reshape(X.shape)*np.sign(X);bz=val[:,1].reshape(X.shape);mag=np.hypot(bx,bz)
        np.savez_compressed(OUT/f'{c}_overview_grid.npz',x_mm=xx,z_mm=zz,Bx_T=bx,Bz_T=bz,Bmag_T=mag)
        cs=ax.pcolormesh(X,Z,mag,norm=LogNorm(vmin=.003,vmax=3),cmap='viridis',shading='auto');ax.streamplot(xx,zz,bx,bz,color='white',linewidth=.35,density=.9,arrowsize=.55)
        front=M@params[c];ax.plot(np.r_[-r[::-1],r[1:]],np.r_[front[::-1],front[1:]],color='#ffbc44',lw=1.6);ax.plot([-50,50],[-8,-8],color='#ffbc44')
        for edge in [-50,50]:ax.plot([edge,edge],[-8,0],color='#ffbc44')
        ax.add_patch(Rectangle((-50,-18),100,10,fill=False,ec='#ff9da0'));ax.add_patch(Ellipse((0,25),25,3,fill=False,ec='#ffee88',lw=1.5))
        ax.set(xlabel='Signed radius (mm)',ylabel='z (mm)',title=LABELS[c],xlim=(-75,75),ylim=(-23,67));ax.set_aspect('equal');del mesh,fes,g;gc.collect()
    fig.colorbar(cs,ax=axs,label='|B| (T), shared logarithmic scale',shrink=.8);fig.suptitle('Primary material: independent physical fine meshes; fixed D25 ROI')
    save(fig,'06_ROI25_meridional_field.png')
    timings=[{'stage':k,'seconds':v} for k,v in opt['timing_s'].items()]+[{'stage':'independent_and_common_precision_validation','seconds':summary['timing_s']['validation']}]
    csvout('timing.csv',timings)
    image_names=['00_ROI25_conditions.png','01_ROI25_shape_comparison.png','02_ROI25_fields.png','03_ROI25_residual_ppm.png','04_ROI25_history.png','05_ROI25_convergence.png','06_ROI25_meridional_field.png']
    from report_content_roi25 import build_report
    body=build_report(summary,rows,fielddiff,timings,convergence,image_names,picture,table)
    (OUT/'ROI25_fixed_lambda30_report.html').write_text(body,encoding='utf-8')
    write_json(OUT/'report_manifest.json',{'images':image_names,'report':'ROI25_fixed_lambda30_report.html','report_generation_s':time.perf_counter()-start})
    print(json.dumps({'images':image_names,'wall_s':time.perf_counter()-start}),flush=True)
if __name__=='__main__':main()
