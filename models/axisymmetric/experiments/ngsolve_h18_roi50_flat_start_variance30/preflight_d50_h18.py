import time,json
import numpy as np
import axisym as a
from shape_adjoint import Model
from material_law import SteelLaw
from optimization_run import write_json
from run_d50_h18 import CASE,load,make_case
from run_regularized import shape_metrics,weights
def main():
    start=time.perf_counter();m=Model(case_name=CASE,L=4.8,h=1,order=3,n=24,tol=1e-11,steel_law=SteelLaw('sensors2024'));allrows={}
    params={'flat_initial':np.zeros(10),'previous_D45':np.asarray(load(a.BASE/'baseline/previous_D45.json')['p_mm'])}
    for label,p in params.items():
        make_case(label,p);base=m.solve(p,zero=True);rows=[]
        for n in [24,48,96,192,384]:
            d=np.genfromtxt(a.BASE/'inputs'/CASE/f'femm_{n}.csv',names=True,delimiter=',');points=m.mesh(d['r_mm']*.001,d['z_mm']*.001)
            assert np.max(abs(np.asarray(m.disp(points))))==0
            v=np.asarray(m.Bp(m.g)(points));fit,_=a.fit_metrics(d,v[:,0],v[:,1],base['center_T'],18.);rows.append({'n':n,**fit})
        for row in rows:row['minus_n384_RMS_ppm']=row['rms_ppm']-rows[-1]['rms_ppm']
        allrows[label]=rows
    selected=next((n for n in [96,192] if all(abs(next(r for r in rows if r['n']==n)['minus_n384_RMS_ppm'])<.01 for rows in allrows.values())),None)
    out={'rows':allrows['flat_initial'],'previous_D45_rows':allrows['previous_D45'],'selected_optimization_n':selected,'minimum_optimization_n':96,'tolerance_ppm':.01,'passed':selected is not None,'wall_s':time.perf_counter()-start,'scope':'Both flat and prior-D45 shapes on the new D50 optimization mesh, with fixed physical D50/T3/H18 sampling.'}
    write_json(a.BASE/'verification/initial_quadrature.json',out)
    if selected is None:raise RuntimeError('D50 quadrature not resolved before optimization')
    settings=load(a.BASE/'study/numerical_settings.json');settings.update(optimization_n=selected,preflight_passed=True);write_json(a.BASE/'study/numerical_settings.json',settings)
    cond=load(a.BASE/'study/conditions.json');cond['optimization_quadrature_n']=selected;write_json(a.BASE/'study/conditions.json',cond)
    prior=allrows['previous_D45'][-1];stats=shape_metrics(params['previous_D45']);prior.update(**stats,J_B=(prior['rms_ppm']/100)**2,J_regularization=weights()['30']*stats['J_t']);prior['J_total']=prior['J_B']+prior['J_regularization']
    write_json(a.BASE/'study/previous_D45_preliminary_D50.json',{'metrics':prior,'p_mm':params['previous_D45'],'note':'Coarse D50-mesh preliminary result; final comparison uses common fine precision.'})
    print(json.dumps(out,indent=2))
if __name__=='__main__':main()
