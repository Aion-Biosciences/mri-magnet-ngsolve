import json,sys
from pathlib import Path
import ngsolve as ng
ng.SetNumThreads(1)
from magnet_gui.rf_device_solver import load_device_state,_spaces,_add_dielectric
root=Path(__file__).parent
kind=sys.argv[1] if len(sys.argv)>1 else 'pcb'
state=load_device_state(root/(kind+'_native'))
design=state.config['design']
design['materials']['FR4'].update(conductivity_S_m=0.,dielectric_loss_model='polarization_only')
_,ids,_=_spaces(state.mesh,state.config)
_add_dielectric(state,design,ids,progress=lambda r:print(json.dumps(r),flush=True))
(root/(kind+'_eqs_report.json')).write_text(json.dumps(state.report,indent=2,ensure_ascii=False),encoding='utf-8')
state.save(root/(kind+'_eqs_native'))
print(json.dumps(state.report['parasitic']),flush=True)
print(state.sample([[0.,0.,.008],[0.,0.,.0058]]),flush=True)
loaded=load_device_state(root/(kind+'_eqs_native'))
import numpy as np
before,after=state.sample([[0.,0.,.008]]),loaded.sample([[0.,0.,.008]])
print('native_errors', {k:float(np.max(abs(before[k]-after[k]))) for k in ('B_T','E_V_m','J_A_m2','loss_density_W_m3_per_A2')},flush=True)
