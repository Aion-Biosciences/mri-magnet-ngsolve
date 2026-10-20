"""H18 flat-start figures and a self-contained report with retained precision history."""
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
from run_d50_h18 import load
from optimization_run import write_json
from validate_d50_h18 import arrays,differences
ROOT=a.BASE;OUT=ROOT/'deliverables'
LABELS={'flat_initial':'Flat initial','previous_D45':'Previous D45 shape','optimized':'New D50 optimum'}
COLORS={'flat_initial':'#777777','previous_D45':'#3267a8','optimized':'#d9781e'}
IMAGES=['00_d50_h18_conditions.png','01_d50_h18_shapes.png','02_d50_h18_roi_fields.png','03_d50_h18_all_residuals.png','04_d50_h18_optimized_residuals.png','05_d50_h18_history.png','06_d50_h18_convergence.png','07_d50_h18_global_field.png','08_d50_h18_numerical_checks.png']
def csvout(name,rows):
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0]);writer.writeheader();writer.writerows(rows)
def save(fig,name):fig.savefig(OUT/name,dpi=180);plt.close(fig)
def table(rows):
    keys=list(rows[0]);return '<table><tr>'+''.join('<th>'+html.escape(k)+'</th>' for k in keys)+'</tr>'+''.join('<tr>'+''.join('<td>'+html.escape(f'{r[k]:.9g}' if isinstance(r[k],float) else str(r[k]))+'</td>' for k in keys)+'</tr>' for r in rows)+'</table>'
def picture(name):return '<img alt="'+name+'" src="data:image/png;base64,'+base64.b64encode((OUT/name).read_bytes()).decode()+'">'
def main():
    start=time.perf_counter();summary=load(ROOT/'study/final_summary.json');assert summary['validation_passed'];opt=summary['optimization'];rows=summary['comparison_same_D50_H18_ROI']
    cases=list(LABELS);materials=['sensors2024','ma2015'];u,M=face_map();r=50*u
    params={'flat_initial':np.zeros(10),'previous_D45':np.array(load(ROOT/'baseline/previous_D45.json')['p_mm']),'optimized':np.array(opt['selected_p_mm'])}
    metrics={(v['case'],v['material']):v for v in rows};data={(c,m):arrays(summary.get('final_common_field_tags',{}).get(c+'_'+m,f'common_{c}_{m}')) for c in cases for m in materials}
    # Full physical evaluation-point data, with native volume weights and each candidate's residual normalization.
    reference=data['flat_initial','sensors2024'];pointkeys=['r_mm','z_mm','weight_mm3'];fieldkeys=['Br_T','Bz_T','Bmag_T','residual_ppm']
    for d in data.values():
        for key in pointkeys:np.testing.assert_array_equal(d[key],reference[key])
    columns=pointkeys+[c+'_'+m+'_'+key for c in cases for m in materials for key in fieldkeys]
    with (OUT/'all_physical_evaluation_points.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f);writer.writerow(columns)
        for i in range(len(reference['r_mm'])):writer.writerow([reference[key][i] for key in pointkeys]+[data[c,m][key][i] for c in cases for m in materials for key in fieldkeys])
    csvout('comparison_same_D50_H18_ROI.csv',rows)
    csvout('profiles_same_D50_H18_ROI.csv',[{'case':c,'r_mm':float(x),'front_z_mm':float(z),'back_z_mm':-8.,'thickness_mm':float(z+8)} for c in cases for x,z in zip(r,M@params[c])])
    csvout('coefficients_and_bounds.csv',[{'case':c,'coefficient_index_zero_based':i,'p_mm':float(v),'lower_bound_mm':-4.5,'upper_bound_mm':4.5,'at_lower':bool(v<-4.5+1e-9),'at_upper':bool(v>4.5-1e-9)} for c in cases for i,v in enumerate(params[c])])
    convergence=[]
    for job in summary['independent_jobs']:
        v=job['result'];m=v['metrics']['192'];convergence.append({'case':job['case'],'material':job['material'],'evaluation':job['name'],'reused_previous_study':job.get('reused_previous_study',False),'evaluation_ROI_D_mm':50,'evaluation_H_mm':18,'mesh_refinement_H_mm':v.get('mesh_refinement_H_mm',18),'mesh_ROI_D_mm':v.get('mesh_ROI_D_mm',50),
            'L_m':v['L_m'],'h_factor':v['h_factor'],'order':v['order'],'tol':v['tol'],'ndof':v['ndof'],'rms_n24_ppm':v['metrics']['24']['rms_ppm'],'rms_n96_ppm':v['metrics']['96']['rms_ppm'],
            'rms_n192_ppm':m['rms_ppm'],'center_T':m['center_T'],'gradient_T_m':m['gradient_T_m'],'original_solve_wall_s':v['times_s']['wall'],'current_reuse_wall_s':v.get('current_reuse_wall_s',0.)})
    csvout('mesh_and_solver_convergence.csv',convergence)
    steel_rows=[]
    for job in summary['independent_jobs']:
        b=job['result'].get('steel_B_statistics')
        if b:steel_rows.append({'case':job['case'],'material':job['material'],'tag':job['tag'],'max_sampled_B_T':b['max_sampled_B_T'],'percentile_95_T':b['percentiles_T']['95'],'percentile_99_T':b['percentiles_T']['99'],'table_endpoint_B_T':b['table_endpoint_B_T'],'fraction_samples_above_table_endpoint':b['fraction_samples_above_table_endpoint'],'samples':b['samples']})
    csvout('steel_B_statistics.csv',steel_rows)
    fielddiff=[{'reference_case':refcase,'new_case':'optimized','material':m,**{k+'_weighted_RMS_difference':v for k,v in differences(data[refcase,m],data['optimized',m]).items()}} for refcase in ['flat_initial','previous_D45'] for m in materials]
    csvout('optimized_field_differences.csv',fielddiff)
    hist=load(ROOT/'study/optimization/result.json');sequence=[hist['calls'][0]]+hist['history'];x=np.arange(len(sequence))
    csvout('optimization_history.csv',[{'iteration':i,**{k:v[k] for k in ['elapsed_s','J','J_B','J_t','J_regularization','rms_ppm','center_T','gradient_T_m','thickness_mean_mm','thickness_std_mm','min_thickness_mm','max_thickness_mm']}} for i,v in enumerate(sequence)])
    plt.rcParams.update({'font.size':10,'axes.titlesize':12,'axes.labelsize':10,'figure.facecolor':'white','axes.spines.top':False,'axes.spines.right':False})
    fig,axs=plt.subplots(1,2,figsize=(13.4,4.7),layout='constrained')
    for c in cases:
        front=M@params[c];axs[0].plot(np.r_[-r[::-1],r[1:]],np.r_[front[::-1],front[1:]],lw=2,color=COLORS[c],label=LABELS[c]);axs[1].plot(r,front+8,lw=2,color=COLORS[c],label=f'{LABELS[c]}: SD {metrics[c,"sensors2024"]["thickness_std_mm"]:.3f} mm')
    axs[0].plot([-50,50],[-8,-8],color='.3');axs[0].add_patch(Rectangle((-50,-18),100,10,fc='#edb3ac',ec='#9c5e58',alpha=.7));axs[0].text(0,-13,'N40, +z magnetization',ha='center')
    for edge in [-50,50]:axs[0].plot([edge,edge],[-8,0],color='.3')
    axs[0].add_patch(Ellipse((0,18),50,3,fill=False,ec='#ad8b20',lw=2));axs[0].text(28,18,'Fixed D50 / T3 ROI',va='center')
    axs[0].set(xlabel='Signed radius (mm)',ylabel='z (mm)',title='D100 / H18 / fixed back z=-8 mm',ylim=(-20,30));axs[0].set_aspect('equal');axs[0].legend(fontsize=8,loc='upper left')
    axs[1].set(xlabel='Radius r (mm)',ylabel='Actual physical thickness (mm)',title='Uniform dr/R thickness variance',xlim=(0,50));axs[1].legend(fontsize=8)
    for ax in axs:ax.grid(alpha=.2)
    save(fig,IMAGES[1])
    ref=data['flat_initial','sensors2024'];tri=Triangulation(ref['r_mm'],ref['z_mm']-18);theta=np.linspace(-np.pi/2,np.pi/2,400);ox=25.*np.cos(theta);oz=1.5*np.sin(theta)
    fig,axs=plt.subplots(4,3,figsize=(14,13.2),layout='constrained')
    for j,key in enumerate(['Br_T','Bz_T','Bmag_T']):
        vals=np.concatenate([data[c,'sensors2024'][key]*1000 for c in cases]);levels=np.linspace(vals.min(),vals.max(),35)
        for i,c in enumerate(cases):
            cs=axs[i,j].tricontourf(tri,data[c,'sensors2024'][key]*1000,levels=levels,cmap='viridis');axs[i,j].plot(ox,oz,color='.5',lw=.4)
            axs[i,j].set(xlabel='r (mm)',ylabel='z-H (mm)',xlim=(0,25.),ylim=(-1.5,1.5),title=LABELS[c]+' / '+key.replace('_T',''))
        fig.colorbar(cs,ax=axs[:3,j],label='mT; shared component scale',shrink=.85)
        delta=1000*(data['optimized','sensors2024'][key]-data['previous_D45','sensors2024'][key]);dl=max(abs(delta).max(),1e-12)
        cd=axs[3,j].tricontourf(tri,delta,levels=np.linspace(-dl,dl,41),cmap='RdBu_r');axs[3,j].plot(ox,oz,color='.5',lw=.4)
        axs[3,j].set(xlabel='r (mm)',ylabel='z-H (mm)',xlim=(0,25.),ylim=(-1.5,1.5),title='New D50 minus previous D45 / '+key.replace('_T',''))
        fig.colorbar(cd,ax=axs[3,j],label='Difference (mT)',shrink=.85)
    fig.suptitle('Primary material: same D50/T3/H18 points and same fine reference mesh');save(fig,IMAGES[2])
    fig,axs=plt.subplots(3,2,figsize=(11.5,10.2),layout='constrained');limit=max(abs(data[c,m]['residual_ppm']).max() for c in cases for m in materials)
    for i,c in enumerate(cases):
        for j,m in enumerate(materials):
            cs=axs[i,j].tricontourf(tri,data[c,m]['residual_ppm'],levels=np.linspace(-limit,limit,41),cmap='RdBu_r');axs[i,j].plot(ox,oz,color='.5',lw=.4)
            axs[i,j].set(xlabel='r (mm)',ylabel='z-H (mm)',xlim=(0,25.),ylim=(-1.5,1.5),title=f'{LABELS[c]} / {m}\nRMS {metrics[c,m]["rms_ppm"]:.4f} ppm')
    fig.colorbar(cs,ax=axs,label='Signed residual ppm; shared scale including flat initial',shrink=.8)
    fig.suptitle('All three shapes; optimized-detail comparison is shown separately');save(fig,IMAGES[3])
    fig,axs=plt.subplots(3,2,figsize=(12.5,10.4),layout='constrained')
    for i,label in enumerate(['previous_D45','optimized','difference']):
        vals={m:(data['optimized',m]['residual_ppm']-data['previous_D45',m]['residual_ppm'] if label=='difference' else data[label,m]['residual_ppm']) for m in materials}
        limit=max(abs(v).max() for v in vals.values())
        for j,m in enumerate(materials):
            cs=axs[i,j].tricontourf(tri,vals[m],levels=np.linspace(-limit,limit,41),cmap='RdBu_r')
            title=('New D50 minus previous D45' if label=='difference' else LABELS[label]+f"; RMS {metrics[label,m]['rms_ppm']:.4f} ppm")
            axs[i,j].set_title(title+' / '+m)
        fig.colorbar(cs,ax=axs[i,:],label='Residual difference (ppm)' if label=='difference' else 'Residual (ppm)',shrink=.85)
    for ax in axs.ravel():ax.plot(ox,oz,color='.5',lw=.4);ax.set(xlabel='r (mm)',ylabel='z-H (mm)',xlim=(0,25.),ylim=(-1.5,1.5))
    fig.suptitle('Same D50/T3/H18 ROI; each shape normalized by its own center field');save(fig,IMAGES[4])
    fig,axs=plt.subplots(2,2,figsize=(12.8,8),layout='constrained')
    for key,label,style in [('J','Total','-'),('J_B','Magnetic','--'),('J_regularization','Thickness term',':')]:axs[0,0].plot(x,[v[key] for v in sequence],style,label=label,lw=2)
    axs[0,0].set_yscale('log');axs[0,0].set(title='Fixed lambda; total-objective convergence',ylabel='Dimensionless objective');axs[0,0].legend(loc='upper left',bbox_to_anchor=(.1,.98),fontsize=9)
    inset=axs[0,0].inset_axes([.54,.62,.43,.30]);tail=max(0,len(sequence)-30);inset.plot(x[tail:],np.minimum.accumulate([v['J'] for v in sequence])[tail:],color='#3267a8');inset.set_title('Final 30: best callback total',fontsize=8);inset.tick_params(labelsize=7);inset.ticklabel_format(axis='y',useOffset=False)
    axs[0,1].plot(x,[v['rms_ppm'] for v in sequence]);axs[0,1].axhline(100,color='.5',ls=':',label='100 ppm is not a stop rule');axs[0,1].set_yscale('log');axs[0,1].set(title='RMS during complete flat-start run',ylabel='Residual RMS (ppm)');axs[0,1].legend(fontsize=8)
    for key,label in [('thickness_mean_mm','Mean'),('thickness_std_mm','SD'),('min_thickness_mm','Minimum')]:axs[1,0].plot(x,[v[key] for v in sequence],label=label)
    axs[1,0].set(title='Actual thickness statistics',ylabel='mm');axs[1,0].legend(loc='upper left',fontsize=9)
    axs[1,1].plot(x,[v['elapsed_s'] for v in sequence]);axs[1,1].set(title=f'{opt["callback_iterations"]} iterations / {opt["stop_reason"]}',ylabel='Elapsed optimization time (s)')
    for ax in axs.ravel():ax.set_xlabel('SLSQP callback iteration');ax.grid(alpha=.2)
    if opt.get('optimization_stages'):
        for cut in np.cumsum([v['iterations'] for v in opt['optimization_stages']])[:-1]:
            for i,ax in enumerate(axs.ravel()):ax.axvline(cut,ymax=.35 if i==0 else 1.,color='#8855aa',ls='--',lw=.9,alpha=.65)
            axs[1,1].text(cut+1,.04,'Restart after iteration limit',rotation=90,fontsize=7,color='#774499',transform=axs[1,1].get_xaxis_transform())
    save(fig,IMAGES[5])
    fig,axs=plt.subplots(2,2,figsize=(13.2,8),layout='constrained');axs=axs.ravel()
    for j,m in enumerate(materials):
        prefix='primary' if m=='sensors2024' else 'sensitivity'
        for c in cases:
            vals=[load(ROOT/'results'/f'{c}_{prefix}_{level}'/'result.json')['metrics']['192']['rms_ppm']-metrics[c,m]['rms_ppm'] for level in ['medium','fine']]
            axs[j].plot([.5,.25],vals,'o-',label=LABELS[c],color=COLORS[c])
        for job in summary['independent_jobs']:
            if job['material']==m and job['name']==prefix+f"_order{job['result']['order']}" and job['result']['order']>4:
                c=job['case'];order=job['result']['order'];val=job['result']['metrics']['192']['rms_ppm']-metrics[c,m]['rms_ppm']
                axs[j].scatter([.25],[val],marker={5:'*',6:'x',7:'D',8:'s'}.get(order,'+'),s=90,color=COLORS[c],label=LABELS[c]+f': p{order}',zorder=5)
        axs[j].set_yscale('symlog',linthresh=1e-5);axs[j].set_xticks([.5,.25]);axs[j].axhline(0,color='.5',ls=':')
        axs[j].set(xlabel='h (lines: order 4)',ylabel='RMS minus final common result (ppm)',title=m+'; scans: flat L4.8; other shapes L9.6 (m)');axs[j].legend(fontsize=6)
    prim=[metrics[c,'sensors2024'] for c in cases];xx=np.arange(len(cases));axs[2].bar(xx,[v['J_B'] for v in prim],label='J_B',color='#3267a8');axs[2].bar(xx,[v['J_regularization'] for v in prim],bottom=[v['J_B'] for v in prim],label='lambda J_t',color='#d9781e');axs[2].set_yscale('log');axs[2].set(xticks=xx,xticklabels=['Flat','Previous D45','New D50'],ylabel='Total objective (log scale)',title='Same ROI / same fixed lambda');axs[2].legend()
    axs[2].set_ylim(1e-3,max(v['J_total'] for v in prim)*3)
    for i,v in enumerate(prim):axs[2].text(i,v['J_total']*1.2,f'{v["J_total"]:.9g}',ha='center',va='bottom',fontsize=8)
    qr=next(v['rows'] for v in summary['checks'] if v['kind']=='final_optimization_quadrature_vs_384');initial_q=summary['initial_quadrature']['rows']
    for values,label,color in [(initial_q,'Flat initial',COLORS['flat_initial']),(summary['initial_quadrature']['previous_D45_rows'],'Previous D45',COLORS['previous_D45']),(qr,'New D50',COLORS['optimized'])]:
        axs[3].plot([v['n'] for v in values],[v['rms_ppm']-values[-1]['rms_ppm'] for v in values],'o-',color=color,label=label)
    axs[3].axhline(.01,color='.55',ls=':');axs[3].axhline(-.01,color='.55',ls=':')
    nq=summary['conditions']['optimization_quadrature_n'];axs[3].axvline(nq,color='#6d6d9b',ls='--',lw=.8,label=f'Search n={nq}')
    axs[3].set_xscale('log',base=2);axs[3].set_yscale('symlog',linthresh=1e-5);axs[3].set_xticks([24,48,96,192,384],labels=['24','48','96','192','384'])
    axs[3].set(title='Expanded ROI quadrature on optimization mesh',xlabel='Gauss points per dimension n',ylabel='RMS minus n=384 (ppm)');axs[3].legend(fontsize=8)
    for ax in axs:ax.grid(axis='y',alpha=.2)
    save(fig,IMAGES[6])
    fig,axs=plt.subplots(1,3,figsize=(17.2,4.5),layout='constrained');xx=np.linspace(-75,75,301);zz=np.linspace(-23,47,241);X,Z=np.meshgrid(xx,zz)
    for ax,c in zip(axs,cases):
        folder=ROOT/'results'/summary.get('final_physical_field_tags',{}).get(c+'_sensors2024',f'{c}_primary_fine');mesh=a.ng.Mesh(str(folder/'mesh.vol'));fes=a.ng.H1(mesh,order=load(folder/'result.json')['order'],dirichlet='outer');g=a.ng.GridFunction(fes);g.Load(str(folder/'solution.sol'))
        v=np.asarray(a.B(g)(mesh(abs(X).ravel()*.001,Z.ravel()*.001)));bx=v[:,0].reshape(X.shape)*np.sign(X);bz=v[:,1].reshape(X.shape);mag=np.hypot(bx,bz)
        np.savez_compressed(OUT/f'{c}_overview_grid.npz',x_mm=xx,z_mm=zz,Bx_T=bx,Bz_T=bz,Bmag_T=mag)
        cs=ax.pcolormesh(X,Z,mag,norm=LogNorm(vmin=.003,vmax=3),cmap='viridis',shading='auto');ax.streamplot(xx,zz,bx,bz,color='white',linewidth=.35,density=.9,arrowsize=.55)
        front=M@params[c];ax.plot(np.r_[-r[::-1],r[1:]],np.r_[front[::-1],front[1:]],color='#ffbc44',lw=1.6);ax.plot([-50,50],[-8,-8],color='#ffbc44')
        for edge in [-50,50]:ax.plot([edge,edge],[-8,0],color='#ffbc44')
        ax.add_patch(Rectangle((-50,-18),100,10,fill=False,ec='#ff9da0'));ax.add_patch(Ellipse((0,18),50,3,fill=False,ec='#ffee88',lw=1.5));ax.set(xlabel='Signed radius (mm)',ylabel='z (mm)',title=LABELS[c],xlim=(-75,75),ylim=(-23,47));ax.set_aspect('equal');del mesh,fes,g;gc.collect()
    fig.colorbar(cs,ax=axs,label='|B| (T), shared logarithmic scale',shrink=.8);fig.suptitle('Primary material: physical fine meshes, same fixed D50/H18 ROI');save(fig,IMAGES[7])
    timings=[{'stage':'initial_project_preparation_measured','seconds':summary['timing_s']['initial_project_preparation']}]+[{'stage':k,'seconds':v} for k,v in opt['timing_s'].items()]+[{'stage':'validation_sequential','seconds':summary['timing_s']['validation_current_run']}]
    if 'additional_order_and_gradient_refinement' in summary['timing_s']:
        timings.append({'stage':'additional_order_and_gradient_refinement_included_in_validation','seconds':summary['timing_s']['additional_order_and_gradient_refinement']})
    for material in materials:
        entries=[v for v in summary['common_precision'] if v['material']==material]
        timings.append({'stage':f"common_order{summary['final_comparison_order']}_model_setup_"+material,'seconds':entries[0]['result']['setup_s']})
        timings.append({'stage':'common_order3_seed_model_setup_'+material,'seconds':entries[0]['result'].get('seed_setup_s',0.)})
        for entry in entries:timings.append({'stage':f"common_order{summary['final_comparison_order']}_solve_"+entry['case']+'_'+material,'seconds':entry['result']['wall_s']})
    timings.append({'stage':'initial_expanded_ROI_quadrature_check','seconds':summary['timing_s']['initial_quadrature']})
    for name in ['elapsed_from_execution_start_to_validation_complete']:
        timings.append({'stage':name,'seconds':summary['timing_s'][name]})
    timings.append({'stage':'final_gradient_step_study_all_attempts','seconds':summary['final_gradient_validation']['wall_s']})
    import xml.etree.ElementTree as ET
    suites=list(ET.parse(ROOT/'verification/tests.xml').getroot().iter('testsuite'))
    timings.append({'stage':'unit_tests_measured','seconds':sum(float(v.get('time',0)) for v in suites)})
    extra=ROOT/'study/optimized_common_precompute_complete.json'
    if extra.exists():
        pre=load(extra);timings.append({'stage':'optimized_common_precompute_overlapping_independent_validation','seconds':pre['wall_s']})
        for result in pre['results']:
            timings.append({'stage':'additional_optimized_common_model_setup_'+result['material'],'seconds':result['setup_s']})
            timings.append({'stage':'additional_optimized_common_seed_setup_'+result['material'],'seconds':result.get('seed_setup_s',0.)})
    failed=ROOT/'verification/known_order_metadata_failure.json'
    if failed.exists():timings.append({'stage':'failed_metadata_save_attempt_log_elapsed_estimate_overlapping_optimization','seconds':load(failed)['failed_attempt_log_elapsed_estimate_s']})
    if 'additional_material_tolerance_validation' in summary['timing_s']:timings.append({'stage':'additional_material_tolerance_validation_included_in_validation','seconds':summary['timing_s']['additional_material_tolerance_validation']})
    csvout('timing.csv',timings)
    from plot_d50_numerical_checks import make_figure
    make_figure(summary,OUT)
    from report_content_d50_h18 import build_report
    body=build_report(summary,rows,fielddiff,timings,convergence,IMAGES,picture,table)
    (OUT/'D50_H18_flat_start_comparison.html').write_text(body,encoding='utf-8')
    write_json(OUT/'report_manifest.json',{'images':IMAGES,'report':'D50_H18_flat_start_comparison.html','report_generation_s':time.perf_counter()-start})
    print(json.dumps({'images':IMAGES,'wall_s':time.perf_counter()-start}),flush=True)
if __name__=='__main__':main()
