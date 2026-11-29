import json
from pathlib import Path
import numpy as np
from magnet_gui.rf_solver import solve_round_wire,load_rf_state

root=Path(__file__).parent
s=solve_round_wire(mu_r_real=2,mu_r_loss=.1,magnetic_loss_model='intrinsic')
s.save(root/'fields_native_binary')
r=load_rf_state(root/'fields_native_binary')
points=[[.000025,0,.00012],[.000055,.000025,.0002],[.000079,0,.00031],[.00015,.00012,.00015],[.0003,0,.0002]]
a=s.sample(points);b=r.sample(points)
errors={}
for key in ('B_T','E_V_m','J_A_m2'):
    valid=np.isfinite(a[key])
    errors[key]=float(np.linalg.norm(a[key][valid]-b[key][valid])/np.linalg.norm(a[key][valid]))
print('errors',errors,flush=True)
report={'report':s.report,'roundtrip_relative_errors':errors}
(root/'native_binary_verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report,indent=2),flush=True)
assert max(errors.values())<1e-12
