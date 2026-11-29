import json,time,sys
from pathlib import Path
import ngsolve as ng
ng.SetNumThreads(1)
from magnet_gui.repository import Repository
from magnet_gui.rf_service import RfService
from magnet_gui.rf_scenarios import apply_scenario
from magnet_gui.rf_bias_reader import RfBiasReader
from magnet_gui.rf_device_solver import solve_device
from magnet_gui.nmr_physics import GAMMA_HZ_T
import numpy as np
root=Path(__file__).parents[2]
identifier='gui_20261129_132523_f5bd074e'
service=RfService(root,Repository(root))
source,project,provenance=service._context(identifier)
design=apply_scenario(service.context(identifier)['design'])
design['coatings'].update(contact='conductive',contact_resistance_ohm=0.)
design['coatings']['additional_cu'].update(target='none',thickness_m=0.,coverage='all')
design['coil'].update(kind='pcb',turns=1)
design['numerics'].update(order=1,maxh_m=.012,body_maxh_m=.002,domain_padding_m=.057)
run=Path(__file__).parent
(run/'latest_project.json').write_text(json.dumps(project,ensure_ascii=False,indent=2),encoding='utf-8')
(run/'latest_design.json').write_text(json.dumps(design,ensure_ascii=False,indent=2),encoding='utf-8')
reader=RfBiasReader(source)
try:
    center=np.asarray(project['roi']['center_mm'])
    frequency=float(GAMMA_HZ_T*np.linalg.norm(reader.evaluate(center[None,:])['B_T'][0]))
    report,state=solve_device(project,design,frequency,bias_reader=reader,order=1,max_dofs=180000,
        maxh_m=.012,body_maxh_m=.002,domain_padding_m=.057,
        progress=lambda x:print(json.dumps(x,ensure_ascii=False),flush=True))
    (run/'latest_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    state.save(run/'latest_native')
    print(json.dumps({k:report[k] for k in ['impedance_ohm','true_relative_residual','power_balance_relative','parasitic','complex_dofs','total_seconds']},ensure_ascii=False),flush=True)
finally:reader.close()
