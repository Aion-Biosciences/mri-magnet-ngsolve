"""Explicit single-frequency mesh tests on the managed 100-strand DC fixture.

Never starts from test discovery. The full managed baseline must be completed.
Same saved B0, sample positions, weights, excitation mask and physical design
are retained. Only specified RF mesh controls change; no frequency sweep is
claimed by these diagnostic target-frequency runs.
"""
import copy
import json
from pathlib import Path
import sys
import time
import numpy as np
import ngsolve as ng
ng.SetNumThreads(1)
from magnet_gui.rf_device_solver import solve_device
from magnet_gui.rf_bias_reader import RfBiasReader
from magnet_gui.rf_nmr import evaluate_rf_nmr

root=Path(__file__).resolve().parents[2]
baseline=root/'runs/rf_20261129_200821_2090566b'
project=json.loads((baseline/'rf_project.json').read_text(encoding='utf-8'))
design=json.loads((baseline/'rf_design.json').read_text(encoding='utf-8'))['design']
complete=json.loads((baseline/'output/rf_device/result.json').read_text(encoding='utf-8'))
f0=complete['em']['frequency_hz']
center_B=np.asarray(complete['nmr']['center_B0_T'])
out=Path(__file__).parent/'actual_litz100_convergence';out.mkdir(exist_ok=True)
with np.load(baseline/'output/rf_device/roi_samples.npz') as saved:
    points=saved['points_m'];b0=saved['B0_T'];weights=saved['weights_m3'];baseline_b1=saved['B1_per_A_T']

def observation(em,b1):
    nmr=evaluate_rf_nmr(b0,b1,weights,center_B,design,em['losses_per_A2'],
        frequency_hz=f0,expected_resistance_ohm=em['resistance_ohm'])
    return dict(nmr_winding_basis=nmr,
        normalization='1 A RMS winding current, same ideal-90 source basis for every mesh; no new full resonance sweep',
        mean_B1_real_T_A=np.mean(b1,axis=0).real.tolist(),
        mean_B1_imag_T_A=np.mean(b1,axis=0).imag.tolist())

base_record=dict(name='base',accepted=True,source_run=baseline.name,report=complete['em'],
    **observation(complete['em'],baseline_b1))
source_snr=complete['nmr']['snr_terminal_ideal_t0']
winding_snr=base_record['nmr_winding_basis']['snr_terminal_ideal_t0']
snr_reference_error=abs(winding_snr-source_snr)/max(abs(source_snr),1e-300)
if snr_reference_error>1e-10:
    raise ValueError('Winding-basis SNR does not reproduce the ideal-lossless-circuit managed baseline: '+str(snr_reference_error))
base_record['managed_SNR_normalization_agreement_relative']=snr_reference_error
print('BASELINE_SNR_AGREEMENT',snr_reference_error,flush=True)
if not (out/'base.json').exists():
    (out/'base.json').write_text(json.dumps(base_record,ensure_ascii=False,indent=2),encoding='utf-8')
    np.savez_compressed(out/'base_fields.npz',points_m=points,B1_per_A_T=baseline_b1)

cases=[('fine',.002,.0002,.001,.0002*2/3,.009),
       ('finer',.0015,.00015,.00075,.0001,.009),
       ('domain',.0015,.00015,.00075,.0001,.012)]
if sys.argv[1:]==['--baseline-only']:
    cases=[]
elif sys.argv[1:]:
    if set(sys.argv[1:])-{row[0] for row in cases}:raise ValueError('Unknown convergence case')
    cases=[row for row in cases if row[0] in sys.argv[1:]]
reader=RfBiasReader(baseline/'source_dc')
try:
    for name,ha,hc,hb,ho,pad in cases:
        if (out/(name+'.json')).exists():
            print('SKIP existing evidence',name,flush=True);continue
        print('CASE',name,flush=True)
        d=copy.deepcopy(design)
        controls=dict(maxh_m=ha,conductor_maxh_m=hc,body_maxh_m=hb,observation_maxh_m=ho,domain_padding_m=pad)
        d['numerics'].update(**controls,max_complex_dofs=250000)
        started=time.perf_counter()
        try:
            report,state=solve_device(project,d,f0,bias_reader=reader,order=1,max_dofs=250000,
                progress=lambda r:print(json.dumps(r),flush=True),**controls)
            b1=state.sample(points)['B_T']
            record=dict(name=name,accepted=True,source_run=baseline.name,report=report,**observation(report,b1))
            state.save(out/(name+'_native'))
            np.savez_compressed(out/(name+'_fields.npz'),points_m=points,B1_per_A_T=b1)
            del state
        except Exception as error:
            record=dict(name=name,accepted=False,error=str(error),seconds=time.perf_counter()-started,controls=controls)
        (out/(name+'.json')).write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
        print('RESULT',name,json.dumps({k:record['report'][k] for k in
            ['complex_dofs','impedance_ohm','q_coil','true_relative_residual','power_balance_relative','total_seconds']}
            if record['accepted'] else record),flush=True)
        import gc;gc.collect()
finally:
    reader.close()

summary=[]
for left,right in [('base','fine'),('fine','finer'),('finer','domain')]:
    if not (out/(left+'.json')).exists() or not (out/(right+'.json')).exists():continue
    a=json.loads((out/(left+'.json')).read_text(encoding='utf-8'));b=json.loads((out/(right+'.json')).read_text(encoding='utf-8'))
    if not a['accepted'] or not b['accepted']:continue
    za=complex(**a['report']['impedance_ohm']);zb=complex(**b['report']['impedance_ohm'])
    with np.load(out/(left+'_fields.npz')) as aa,np.load(out/(right+'_fields.npz')) as bb:
        if not np.array_equal(aa['points_m'],bb['points_m']):raise ValueError('Convergence sample positions changed')
        fa,fb=aa['B1_per_A_T'],bb['B1_per_A_T']
    na,nb=a['nmr_winding_basis'],b['nmr_winding_basis']
    sa=complex(*na['signal']['integrated_peak_complex_V']);sb=complex(*nb['signal']['integrated_peak_complex_V'])
    summary.append(dict(before=left,after=right,
        R_change_relative=zb.real/za.real-1,L_change_relative=zb.imag/za.imag-1,
        Qcoil_change_relative=b['report']['q_coil']/a['report']['q_coil']-1,
        ROI_mean_B1_change_relative=float(np.linalg.norm(fb.mean(axis=0)-fa.mean(axis=0))/np.linalg.norm(fa.mean(axis=0))),
        ROI_weighted_L2_B1_change_relative=float(np.linalg.norm(fb-fa)/np.linalg.norm(fa)),
        excited_coherent_signal_change_relative=abs(sb-sa)/abs(sa),
        winding_SNR_change_relative=nb['snr_terminal_ideal_t0']/na['snr_terminal_ideal_t0']-1,
        excitation_mask_unchanged=na['excitation']==nb['excitation'],points=len(points)))
(out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
print('SUMMARY',json.dumps(summary),flush=True)
