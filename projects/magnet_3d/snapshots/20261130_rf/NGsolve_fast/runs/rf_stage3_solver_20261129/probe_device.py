import json, sys, time
from pathlib import Path
import ngsolve as ng
ng.SetNumThreads(1)
from magnet_gui.rf_schema import default_design
from magnet_gui.rf_device_solver import solve_device

project = dict(roi=dict(shape='ellipsoid', center_mm=[0.,0.,8.], full_dimensions_mm=[1.,1.,1.]),
    bodies=[dict(id='test_yoke',role='yoke',geometry=dict(kind='prism',
                 vertices_mm=[[-4.,-2.],[4.,-2.],[4.,0.],[-4.,0.]],y_interval_mm=[-4.,4.])),
            dict(id='test_magnet',role='magnet',geometry=dict(kind='prism',
                 vertices_mm=[[-2.,0.],[2.,0.],[2.,4.],[-2.,4.]],y_interval_mm=[-2.,2.]))])
design = default_design(project,{})
design['coil'].update(inner_diameter_m=.002, turns=1, lead_length_m=.001)
design['numerics'].update(order=1,allow_assumed_materials=True)
design['coatings'].update(contact='conductive',contact_resistance_ohm=0.,yoke_layers=[dict(material_id='Ni',thickness_m=10e-6,status='assumed')])
design['coatings']['magnet_layers']=[dict(material_id='Cu',thickness_m=5e-6,status='assumed'),dict(material_id='Ni',thickness_m=10e-6,status='assumed')]
for name,sigma,mur,loss in [('SS400',6e6,100.,10.),('Ni',14.3e6,100.,10.),('NdFeB',.667e6,1.05,0.)]:
    design['materials'][name].update(status='assumed',source='explicit numerical development specimen, not material characterization',conductivity_S_m=sigma,mu_r_real=mur,mu_r_loss=loss,magnetic_loss_model='intrinsic')
design['materials']['water'].update(status='assumed',source='numerical specimen',conductivity_S_m=.05,loss_tangent=0.,dielectric_loss_model='polarization_only')
kind=sys.argv[1] if len(sys.argv)>1 else 'pcb'
design['coil']['kind']=kind
if kind=='litz':
    design['litz'].update(strands=20,bundle_diameter_m=.0003,twist_pitch_m=.006)
out=Path(__file__).parent
def progress(x):print(json.dumps(x),flush=True)
report,state=solve_device(project,design,2e6,order=1,maxh_m=.004,conductor_maxh_m=.0005,
     body_maxh_m=.002,domain_padding_m=.006,max_dofs=200000,solve_dielectric=False,
     include_sample=False,progress=progress)
(out/(kind+'_report.json')).write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps({k:report[k] for k in ['impedance_ohm','true_relative_residual','power_balance_relative','complex_dofs','total_seconds']}),flush=True)
print(state.sample([[0,0,.008]]),flush=True)
state.save(out/(kind+'_native'))
