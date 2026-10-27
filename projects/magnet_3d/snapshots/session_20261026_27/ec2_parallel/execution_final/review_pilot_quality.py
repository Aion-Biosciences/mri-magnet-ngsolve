"""Review completed pilot gates and perturbation-size stability before escalation."""
import json
from pathlib import Path
import numpy as np
from benchmark_sweep import dump,utc
BASE=Path(__file__).resolve().parent
def load(p):return json.loads(Path(p).read_text())
def review():
    if load(BASE/'results/fd_sequence_status.json')['stage']!='pilot_complete':raise RuntimeError('Pilot not complete')
    directory=BASE/'results/fd';prefix='pilot_t4_'
    comparisons=[load(directory/(prefix+candidate)/('comparison_to_'+prefix+reference+'.json'))
        for reference,candidate in [('cold_p1_h0','warm_p1_h0'),('warm_p1_h0','warm_p2_h0'),('warm_p1_h0','warm_p4_h0')]]
    records=[]
    for method,file,key in [('raw','result.json','point_gradient_Jacobian_uT_per_mm_per_q'),
            ('recovered','recovery_diagnostics.json','recovered_gradient_Jacobian_uT_per_mm_per_q')]:
        runs=[load(directory/(prefix+'warm_p4_h'+str(i))/file)[key] for i in range(3)]
        for variable in runs[0]:
            J=[np.array(r[variable]) for r in runs];norm=max(float(np.linalg.norm(j)) for j in J)
            errors=[float(np.linalg.norm(J[i]-J[-1])) for i in range(2)]
            records.append({'method':method,'variable':int(variable),'h_values':[1e-3,3e-4,1e-4],
                'Jacobian_values':[j.tolist() for j in J],'reference_norm':norm,
                'norm_difference_from_h1e4':errors,
                'per_axis_max_abs_difference_from_h1e4':[
                    np.max(np.abs(J[i]-J[-1]),axis=0).tolist() for i in range(2)],
                'relative_norm_difference_from_h1e4':[e/max(norm,1e-12) for e in errors],
                'admission_numerical_stability':all(e<=1e-4+1e-3*norm for e in errors)})
    passed=all(c['passed_equivalence_gate'] for c in comparisons) and all(r['admission_numerical_stability'] for r in records)
    answer={'utc':utc(),'allow_representative_h0':passed,'selected_component_step':1e-3,
        'same_candidate_comparisons':comparisons,'h_sensitivity':records,
        'h_review_limit':'Jacobian norm disagreement <= 1e-4 + 0.001*reference_norm in uT/mm per q, for these two pilot variables only.',
        'meaning':'Numerical stability admission for representative throughput measurements; not a physical stationary-point or full-Jacobian certification.',
        'physical_gradient_tolerances_changed':False,'variables_tested':[0,21]}
    dump(BASE/'results/pilot_quality_review.json',answer)
    print(json.dumps(answer,indent=2))
    if not passed:raise RuntimeError('Pilot numerical review requires investigation')
if __name__=='__main__':review()
