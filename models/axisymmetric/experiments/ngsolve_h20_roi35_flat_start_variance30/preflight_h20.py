import time,json
import numpy as np
import axisym as a
from shape_adjoint import Model
from material_law import SteelLaw
from optimization_run import write_json
from run_h20 import CASE,load
def main():
    start=time.perf_counter();m=Model(case_name=CASE,L=4.8,h=1,order=3,n=24,tol=1e-11,steel_law=SteelLaw('sensors2024'));base=m.solve(np.zeros(10),zero=True);rows=[]
    for n in [24,48,96,192,384]:
        d=np.genfromtxt(a.BASE/'inputs'/CASE/f'femm_{n}.csv',names=True,delimiter=',');v=np.asarray(a.B(m.g)(m.mesh(d['r_mm']*.001,d['z_mm']*.001)));fit,res=a.fit_metrics(d,v[:,0],v[:,1],base['center_T'],20.)
        rows.append({'n':n,**fit})
    reference=rows[-1]['rms_ppm'];selected=None
    for r in rows:r['minus_n384_RMS_ppm']=r['rms_ppm']-reference
    for r in rows:
        if r['n']>=96 and r['n']<384 and abs(r['minus_n384_RMS_ppm'])<.01:selected=r['n'];break
    if selected is None:
        write_json(a.BASE/'verification/initial_quadrature.json',{'rows':rows,'selected_optimization_n':None,'passed':False,'wall_s':time.perf_counter()-start})
        raise RuntimeError('Initial ROI quadrature unresolved; retain diagnosis before optimization')
    settings=load(a.BASE/'study/numerical_settings.json');settings.update(optimization_n=selected,preflight_passed=True);write_json(a.BASE/'study/numerical_settings.json',settings)
    cond=load(a.BASE/'study/conditions.json');cond['optimization_quadrature_n']=selected;write_json(a.BASE/'study/conditions.json',cond)
    out={'rows':rows,'selected_optimization_n':selected,'minimum_optimization_n':96,'tolerance_ppm':.01,'passed':True,'wall_s':time.perf_counter()-start,'scope':'Exactly flat initial shape on the optimization mesh. Final shape and fine meshes require separate quadrature checks.'};write_json(a.BASE/'verification/initial_quadrature.json',out);print(json.dumps(out,indent=2))
if __name__=='__main__':main()
