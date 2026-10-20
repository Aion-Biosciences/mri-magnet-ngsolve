"""Independent old-shape baselines while optimization proceeds elsewhere."""
import time
import axisym as a
from material_law import SteelLaw
from study_45steel import ROOT,OLD,make_case
from optimization_run import write_json

case=make_case('D80_H25_45steel_old_shape',OLD);rows=[];start=time.perf_counter()
for i,mat in enumerate(['sensors2024','ma2015']):
    tag=f'45steel_{i:02d}_{mat}_old_h0.5_p4_L3.84_vacuum_c1_d0.05_tol1e-11'
    row={'index':i,'material':mat,'shape':'old','tag':tag,'tail':'vacuum_c1','transition_T':.05,'concurrent_NG_optimization':True}
    row['result']=a.solve(case.name,L=3.84,h=.5,order=4,tol=1e-11,tag=tag,steel_law=SteelLaw(mat))
    rows.append(row);write_json(ROOT/'baseline_fine_validation.json',{'jobs':rows,'elapsed_s':time.perf_counter()-start,'concurrent_NG_optimization':True})
print('BASELINES COMPLETE',flush=True)
