"""Review recorded checks and release ONLY a validated method fingerprint."""
import hashlib,json,time
import numpy as np
from telemetry import ROOT,atomic_json,emit
from objective import value_and_derivative
from roi_evaluation import quadrature
from case_spec import read_case,all_angle_clearances,layout

def main():
    cfg=read_case();x,z,w=quadrature(cfg['ROI'],nradius=100,nangle=400)
    # A pure linear gradient must survive. Its exact ellipse variance is k^2 a^2/4.
    field=np.stack((1+.01*x,np.zeros_like(x)),axis=-1);J,m=value_and_derivative(field,w)
    expected=.01**2*(cfg['ROI']['width_mm']/2)**2/4
    assert abs(J-expected)<1e-15 and abs(m['RMS_ppm']-25000)<1e-7
    dB=np.stack((np.ones_like(x),np.zeros_like(x)),axis=-1);_,_,dJ=value_and_derivative(field,w,dB)
    h=1e-4;fd=(value_and_derivative(field+h*dB,w)[0]-value_and_derivative(field-h*dB,w)[0])/(2*h)
    assert abs(fd-dJ)<1e-10
    proof=all_angle_clearances(cfg)
    for a in (0,90,180,-90):layout(cfg,[a]*4)
    validation=json.loads((ROOT/'validation/shape_gradient_validation.json').read_text());assert validation['passed']
    physical=json.loads((ROOT/'validation/physical_mapping_and_remesh.json').read_text());assert physical['passed']
    checks=[]
    for c in validation['gradient_checks']:
        e=c['entries'];rates=[]
        for a,b in zip(e,e[1:]):
            rates.append({'h_big_deg':a['h_deg'],'h_small_deg':b['h_deg'],'Taylor_plus_order':float(np.log2(a['Taylor_plus_abs']/b['Taylor_plus_abs'])),'Taylor_minus_order':float(np.log2(a['Taylor_minus_abs']/b['Taylor_minus_abs'])),'central_FD_error_order':float(np.log2(a['absolute_error']/b['absolute_error'])) if b['absolute_error'] else None})
        # O(h^2) remainder is expected, allowing a small asymptotic departure.
        assert all(1.7<r[k]<2.3 for r in rates for k in ('Taylor_plus_order','Taylor_minus_order')),(c['direction'],rates)
        checks.append(dict(direction=c['direction'],rates=rates,last_relative_gradient_error=e[-1]['relative_error']))
    methods=['shape_adjoint.py','objective.py','material_law.py','roi_evaluation.py','case_spec.py','mesh_kernel.py']
    records={}
    for path in (ROOT/'results').glob('evaluation_record_*.json'):
        record=json.loads(path.read_text())
        if record['label'].startswith('check_'):records[record['label']]=record
    release={'released':True,'validated_before_optimization':True,'method_sha256':{n:hashlib.sha256((ROOT/'code'/n).read_bytes()).hexdigest() for n in methods},'Taylor_checks':checks,'linear_gradient_not_removed_test':{'J':J,'expected_J':expected,'RMS_ppm':m['RMS_ppm'],'mean_normalization_derivative_AD':dJ,'FD':fd},'all_angle_clearance':proof,'gradient_validation_successful_invocation_s':validation['elapsed_s'],'validation_unique_state_samples':len(records),'validation_unique_state_sample_total_s':sum(r['timing_s']['total_s'] for r in records.values()),'physical_mapping_validation_s':physical['elapsed_s'],'earlier_failed_log_writes_preserved_not_in_benchmark':True,'date_generated_unix':time.time()}
    atomic_json(ROOT/'validation/optimization_release.json',release)
    settings=json.loads((ROOT/'config/optimization.json').read_text());settings['optimizer_released_after_validation']=True;settings['validated_method_record']='validation/optimization_release.json';atomic_json(ROOT/'config/optimization.json',settings)
    emit('optimizer_method_released',Taylor_checks=checks,linear_gradient_RMS_ppm=m['RMS_ppm'])
if __name__=='__main__':main()
