import numpy as np
import matplotlib.pyplot as plt
def make_figure(s,out):
    cases=['flat_initial','previous_D45','optimized'];materials=['sensors2024','ma2015'];pairs=[(c,m) for c in cases for m in materials]
    names={'flat_initial':'Flat','previous_D45':'Prev. D45','optimized':'New D50'};labels=[names[c]+'\n'+('Primary' if m=='sensors2024' else 'Ma2015') for c,m in pairs];colors=['#286b9d','#d17b34']*3;x=np.arange(6)
    fig,axs=plt.subplots(2,2,figsize=(13.8,9.2),layout='constrained')
    domain={(v['case'],v['material']):v for v in s['checks'] if v['kind']=='fine_air_domain_doubling'}
    vals=[abs(domain[k]['RMS_change_ppm']) for k in pairs];axs[0,0].bar(x,vals,color=colors);axs[0,0].axhline(.01,color='#a02030',ls='--',label='Acceptance: < 0.01 ppm');axs[0,0].set(ylabel='Absolute change in RMS (ppm)',title=f'Finite-air domain: {s["final_air_L_m"]:g} to {2*s["final_air_L_m"]:g} m',xticks=x,xticklabels=labels,ylim=(0,.012));axs[0,0].legend(fontsize=8)
    for i,val in enumerate(vals):axs[0,0].text(i,val+.00025,f'{val:.5g}',ha='center',fontsize=8)
    tol={(v['case'],v.get('material','sensors2024')):v for v in s['checks'] if v['kind'] in ['nonlinear_tolerance','nonlinear_tolerance_same_physical_mesh']}
    vals=[abs(tol[k].get('additional_fine_RMS_change_ppm',tol[k]['RMS_change_ppm'])) for k in pairs];axs[0,1].scatter(x,np.maximum(vals,1e-14),c=colors,s=55);axs[0,1].axhline(.001,color='#a02030',ls='--',label='Acceptance: < 0.001 ppm');axs[0,1].set(yscale='log',ylabel='Absolute change in RMS (ppm)',title='Nonlinear tolerance: 1e-11 to 1e-13',xticks=x,xticklabels=labels,ylim=(1e-15,.1));axs[0,1].legend(fontsize=8,loc='upper right');axs[0,1].text(.03,.2,'Exact zeros shown at the 1e-14 display floor',transform=axs[0,1].transAxes,fontsize=8)
    order={(v['case'],v['material']):v['evidence'][-1] for v in s['checks'] if v['kind']=='accepted_common_order_evidence'}
    vals=[order[k]['weighted_field_difference_RMS']['residual_ppm'] for k in pairs];axs[1,0].bar(x,vals,color=colors);axs[1,0].axhline(.02,color='#a02030',ls='--',label='Acceptance: < 0.02 ppm');axs[1,0].set(ylabel='Weighted RMS of residual-map difference (ppm)',title='Residual-map change: accepted order comparison',xticks=x,xticklabels=labels,ylim=(0,.024));axs[1,0].legend(fontsize=8)
    for i,val in enumerate(vals):axs[1,0].text(i,val+.0004,f'{val:.4g}',ha='center',fontsize=8)
    g=s['final_gradient_validation']
    for scheme,color,label in [('central_free','#286b9d','Central / free direction'),('second_order_inward','#d17b34','Second order / inward direction')]:
        rows=[v for v in g['rows'] if v['scheme']==scheme]
        if not rows:continue
        steps=[v['step_mm'] for v in rows];err=[v['absolute_error'] for v in rows];limit=2e-7+1e-3*abs(rows[0]['adjoint_J']);axs[1,1].loglog(steps,np.maximum(err,1e-16),'o-',color=color,label=label);axs[1,1].axhline(limit,color=color,ls='--',lw=1,label=label+' limit')
    axs[1,1].invert_xaxis();axs[1,1].set(xlabel='Finite-difference step (mm), finer to the right',ylabel='Absolute error in dJ / d(step in mm)',title='Final-shape adjoint: step-size study');axs[1,1].legend(fontsize=8)
    for ax in axs.ravel():ax.grid(axis='y',alpha=.2);ax.tick_params(axis='x',labelsize=8)
    fig.suptitle('D50 / H18 numerical checks: all gates evaluated on saved data')
    fig.savefig(out/'08_d50_h18_numerical_checks.png',dpi=180);plt.close(fig)
