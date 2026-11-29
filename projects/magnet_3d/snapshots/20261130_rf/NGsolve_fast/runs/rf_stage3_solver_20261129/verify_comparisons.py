import copy,json,time,sys
from pathlib import Path
import numpy as np
import ngsolve as ng
ng.SetNumThreads(1)
from magnet_gui.rf_device_solver import solve_device
probe=Path(__file__).with_name('probe_device.py')
namespace={'__file__':str(probe)}
exec(probe.read_text(encoding='utf-8').split('report,state=')[0],namespace)
project,design=namespace['project'],namespace['design']
arguments=list(sys.argv[1:])
max_dofs=200000
if '--max-dofs' in arguments:
    position=arguments.index('--max-dofs')
    max_dofs=int(arguments[position+1])
    del arguments[position:position+2]
    if not 1<=max_dofs<=250000:raise ValueError('Representative verification is bounded to 250000 DOF')
kind='litz' if '--litz' in arguments else 'pcb'
if '--litz' in arguments:arguments.remove('--litz')
design['coil']['kind']=kind
if kind=='litz':design['litz'].update(strands=20,bundle_diameter_m=.0003,twist_pitch_m=.006)
design['materials']['FR4'].update(conductivity_S_m=0.,dielectric_loss_model='polarization_only')
out=Path(__file__).parent/('comparisons' if kind=='pcb' else 'litz_comparisons');out.mkdir(exist_ok=True)
cases=[('base',.004,.0005,.002,.006,0.,'all',None),
       ('mesh',.003,.0003,.0012,.006,0.,'all',None),
       ('domain',.003,.0003,.0012,.009,0.,'all',None),
       ('copper_all',.003,.0003,.0012,.009,20e-6,'all',None),
       ('copper_top',.003,.0003,.0012,.009,20e-6,'top',None),
       ('fine',.002,.00015,.0006,.009,0.,'all',.0001),
       ('finer',.002,.0001,.0006,.009,0.,'all',.0001),
       ('finest',.002,.000075,.0006,.009,0.,'all',.0001),
       ('finer_roi',.002,.0001,.0006,.009,0.,'all',.00005),
       ('fine_domain',.002,.00015,.0006,.012,0.,'all',.0001),
       ('copper_all_fine',.002,.00015,.0006,.009,20e-6,'all',.0001),
       ('copper_top_fine',.002,.00015,.0006,.009,20e-6,'top',.0001)]
if arguments:
    cases=[c for c in cases if c[0] in arguments]
results=[]
for name,ha,hc,hb,pad,cu,coverage,obs in cases:
    if (out/(name+'.json')).exists():
        print('SKIP existing evidence',name,flush=True)
        continue
    print('CASE',name,flush=True)
    d=copy.deepcopy(design)
    d['numerics']['max_complex_dofs']=max_dofs
    if cu:d['coatings']['additional_cu'].update(target='both',thickness_m=cu,coverage=coverage)
    started=time.perf_counter()
    try:
        report,state=solve_device(project,d,2e6,order=1,maxh_m=ha,conductor_maxh_m=hc,body_maxh_m=hb,
            domain_padding_m=pad,observation_maxh_m=obs,max_dofs=max_dofs,include_sample=False,progress=lambda r:print(json.dumps(r),flush=True))
        points=np.array([[0.,0.,.008],[.0003,0.,.008],[0.,.0003,.008]])
        field=state.sample(points)
        from scipy.stats import qmc
        unit=qmc.Sobol(3,scramble=False).random_base2(12)*2-1
        unit=unit[np.sum(unit*unit,axis=1)<1]
        roi_points=np.array(project['roi']['center_mm'])*.001+unit*np.array(project['roi']['full_dimensions_mm'])*.0005
        roi_b=state.sample(roi_points)['B_T']
        np.savez_compressed(out/(name+'_roi.npz'),points_m=roi_points,B1_T_A=roi_b)
        roi_mean=roi_b.mean(axis=0)
        # Common numerical sensitivity observable under an explicitly uniform
        # x-directed test bias; this is not the unknown DC field of the fixture.
        transverse=complex(np.mean((roi_b[:,1]+1j*roi_b[:,2])/2))
        record=dict(name=name,accepted=True,report=report,
                    points_m=points.tolist(),B1_real_T_A=field['B_T'].real.tolist(),B1_imag_T_A=field['B_T'].imag.tolist(),
                    roi_mean_B1_real_T_A=roi_mean.real.tolist(),roi_mean_B1_imag_T_A=roi_mean.imag.tolist(),
                    roi_mean_abs_B1_T_A=float(np.mean(np.linalg.norm(roi_b,axis=1))),roi_points=len(roi_points),
                    roi_circular_B1_xbias_T_A=dict(real=transverse.real,imag=transverse.imag),
                    sensitivity_over_sqrt_R=abs(transverse)/np.sqrt(report['resistance_ohm']),
                    sensitivity_bias='Uniform x direction, numerical convergence observable only',
                    clearance_comparison='same minimum finished clearance; coil follows increased coating height')
        state.save(out/(name+'_native'))
        del state
    except Exception as error:
        record=dict(name=name,accepted=False,error=str(error),seconds=time.perf_counter()-started)
        print('FAILED',name,repr(error),flush=True)
    (out/(name+'.json')).write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    results.append(record)
    print('RESULT',name,json.dumps({k:record['report'][k] for k in ['complex_dofs','impedance_ohm','true_relative_residual','power_balance_relative','total_seconds']} if record['accepted'] else record),flush=True)
    import gc;gc.collect()
summary=[]
def roi_archive(name):
    path=out/(name+'_roi.npz')
    if not path.exists():
        from magnet_gui.rf_device_solver import load_device_state
        from scipy.stats import qmc
        saved=load_device_state(out/(name+'_native'))
        unit=qmc.Sobol(3,scramble=False).random_base2(12)*2-1
        unit=unit[np.sum(unit*unit,axis=1)<1]
        positions=np.array(project['roi']['center_mm'])*.001+unit*np.array(project['roi']['full_dimensions_mm'])*.0005
        np.savez_compressed(path,points_m=positions,B1_T_A=saved.sample(positions)['B_T'])
        del saved
    return np.load(path)
for a,b in [('base','mesh'),('mesh','domain'),('domain','copper_all'),('domain','copper_top'),
            ('fine','finer'),('finer','finest'),('finer','finer_roi'),('fine','fine_domain'),('fine','copper_all_fine'),('fine','copper_top_fine')]:
    if not (out/(a+'.json')).exists() or not (out/(b+'.json')).exists():continue
    ra=json.loads((out/(a+'.json')).read_text(encoding='utf-8'));rb=json.loads((out/(b+'.json')).read_text(encoding='utf-8'))
    if not ra['accepted'] or not rb['accepted']:continue
    za=complex(**ra['report']['impedance_ohm']);zb=complex(**rb['report']['impedance_ohm'])
    ba=np.array(ra['B1_real_T_A'])+1j*np.array(ra['B1_imag_T_A']);bb=np.array(rb['B1_real_T_A'])+1j*np.array(rb['B1_imag_T_A'])
    row=dict(before=a,after=b,R_change_relative=(zb.real-za.real)/za.real,
                        L_change_relative=(zb.imag-za.imag)/za.imag,
                        Qcoil_change_relative=rb['report']['q_coil']/ra['report']['q_coil']-1,
                        B1_change_relative=float(np.linalg.norm(bb-ba)/np.linalg.norm(ba)))
    if 'roi_mean_B1_real_T_A' in ra and 'roi_mean_B1_real_T_A' in rb:
        va=np.array(ra['roi_mean_B1_real_T_A'])+1j*np.array(ra['roi_mean_B1_imag_T_A'])
        vb=np.array(rb['roi_mean_B1_real_T_A'])+1j*np.array(rb['roi_mean_B1_imag_T_A'])
        row['ROI_mean_B1_change_relative']=float(np.linalg.norm(vb-va)/np.linalg.norm(va))
        row['sensitivity_change_relative']=rb['sensitivity_over_sqrt_R']/ra['sensitivity_over_sqrt_R']-1
        with roi_archive(a) as aa,roi_archive(b) as bb:
            if not np.array_equal(aa['points_m'],bb['points_m']):raise ValueError('ROI convergence samples differ')
            row['ROI_weighted_L2_B1_change_relative']=float(np.linalg.norm(bb['B1_T_A']-aa['B1_T_A'])/np.linalg.norm(aa['B1_T_A']))
    summary.append(row)
(out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
print('SUMMARY',json.dumps(summary),flush=True)
