import json,time
import axisym as a
from boundary_diagnosis import run_femm
ROOT=a.BASE/'H17_reevaluation';rows=[];ts=time.perf_counter()
for L,h in [(120,.5),(120,.25),(120,.125),(60,.25),(240,.25)]:
    r=run_femm('steel','iabc',L,h,7,17,1.,case_name='D50_H17_eval56',output_root=ROOT/'femm');rows.append(r)
    (ROOT/'femm_convergence.json').write_text(json.dumps({'runs':rows,'wall_s':time.perf_counter()-ts},indent=2))
print('H17 FEMM complete',time.perf_counter()-ts,flush=True)
