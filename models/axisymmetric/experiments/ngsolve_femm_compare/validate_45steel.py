"""Independent remesh, material sensitivity, tolerance and tail checks."""
import json,sys,time
from pathlib import Path
import numpy as np
import axisym as a
from material_law import SteelLaw
from study_45steel import ROOT,OLD,make_case
from optimization_run import write_json

result=json.loads(Path(sys.argv[1]).read_text());p=np.array(result['p_mm'])
case_names={'old':'D80_H25_45steel_old_shape','new':'D80_H25_45steel_new_shape'}
for key,pp in [('old',OLD),('new',p)]:
    case=a.BASE/'inputs'/case_names[key]
    if case.exists():
        assert key=='old' and (ROOT/'baseline_fine_validation.json').exists()
        np.testing.assert_array_equal(json.loads((case/'native_coefficients.json').read_text())['p_mm'],pp)
    else:make_case(case_names[key],pp)
write_json(ROOT/'selected_candidate.json',{'p_mm':p,'source_run':str(Path(sys.argv[1]).resolve()),'source_optimizer_success':result['optimizer_success'],'selection':'Final returned candidate, checked against best feasible checkpoint. Material = Sensors2024 provisional input.','CAD_replaced':False})
jobs=[
 ('sensors2024','old',.5,4,3.84,1e-11,'vacuum_c1',.05),
 ('ma2015','old',.5,4,3.84,1e-11,'vacuum_c1',.05),
 ('sensors2024','new',1,3,3.84,1e-11,'vacuum_c1',.05),
 ('sensors2024','new',.5,4,3.84,1e-11,'vacuum_c1',.05),
 ('sensors2024','new',.25,4,3.84,1e-11,'vacuum_c1',.05),
 ('sensors2024','new',.5,4,7.68,1e-11,'vacuum_c1',.05),
 ('ma2015','new',.5,4,3.84,1e-11,'vacuum_c1',.05),
 ('ma2015','new',.25,4,3.84,1e-11,'vacuum_c1',.05),
 ('sensors2024','new',.5,4,3.84,1e-13,'vacuum_c1',.05),
 ('sensors2024','new',.5,4,3.84,1e-11,'endpoint_linear',.05),
 ('sensors2024','new',.5,4,3.84,1e-11,'vacuum_c1',.1),
 ('ma2015','new',.5,4,3.84,1e-11,'endpoint_linear',.05),
 ('ma2015','new',.5,4,3.84,1e-11,'vacuum_c1',.1)]
start=time.perf_counter();previous=json.loads((ROOT/'baseline_fine_validation.json').read_text()) if (ROOT/'baseline_fine_validation.json').exists() else {'jobs':[],'elapsed_s':0.};rows=previous['jobs'].copy()
for i,(mat,shape,h,order,L,tol,tail,transition) in enumerate(jobs):
    if any(row['index']==i for row in rows):continue
    tag=f'45steel_{i:02d}_{mat}_{shape}_h{h}_p{order}_L{L}_{tail}_d{transition}_tol{tol}'
    row={'index':i,'material':mat,'shape':shape,'tag':tag,'tail':tail,'transition_T':transition}
    row['result']=a.solve(case_names[shape],L=L,h=h,order=order,tol=tol,tag=tag,steel_law=SteelLaw(mat,tail,transition))
    rows.append(row);write_json(ROOT/'independent_validation.json',{'jobs':rows,'elapsed_s':previous['elapsed_s']+time.perf_counter()-start,'elapsed_definition':'Sum of baseline phase wall time and post-optimization phase wall time; any separate baseline phase overlapped optimization. Not end-to-end elapsed task time.','post_optimization_phase_s':time.perf_counter()-start,'baseline_phase_s':previous['elapsed_s'],'concurrent_NG_optimization':'Jobs 0,1 only; candidate verification starts after optimization finishes.' if previous['jobs'] else False})
    print('VALIDATED',i,mat,shape,row['result']['metrics']['192']['rms_ppm'],flush=True)
print('VALIDATION COMPLETE',time.perf_counter()-start,flush=True)
