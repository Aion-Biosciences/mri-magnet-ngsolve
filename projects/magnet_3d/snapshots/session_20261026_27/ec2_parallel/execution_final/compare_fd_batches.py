"""Predeclared reproducibility gates for identical FD candidates, not mesh certification."""
import argparse,json
from pathlib import Path
import numpy as np
from benchmark_sweep import dump
BASE=Path(__file__).resolve().parent
def load(p):return json.loads(Path(p).read_text())
def compare(reference,candidate):
    dirs=[BASE/'results/fd'/tag for tag in (reference,candidate)]
    results=[load(d/'result.json') for d in dirs]
    plans=[load(d/'plan.json')['tasks'] for d in dirs]
    for p in plans:p.pop('initial_state',None)
    if plans[0]!=plans[1]:raise RuntimeError('Candidate list/stencil/config differs')
    jobs=[load(d/'completed_jobs.json') for d in dirs]
    if set(jobs[0])!=set(jobs[1]):raise RuntimeError('Candidate list differs')
    errors=[]
    for key in sorted(jobs[0]):
        a,b=[j[key]['result'] for j in jobs]
        errors.append({'job':key,
            'center_vector_max_abs_mT':float(np.max(np.abs(np.array(a['center_Bxyz_mT'])-b['center_Bxyz_mT']))),
            'ROI_mean_abs_mT':abs(a['ROI90']['mean_mT']-b['ROI90']['mean_mT']),
            'CV_abs_ppm':abs(a['ROI90']['CV_ppm']-b['ROI90']['CV_ppm']),
            'raw_gradient_max_abs_uT_per_mm':float(np.max(np.abs(np.array([r['gradient_uT_per_mm'] for r in a['point_gradient90']])-np.array([r['gradient_uT_per_mm'] for r in b['point_gradient90']]))))})
    maxima={k:max(e[k] for e in errors) for k in errors[0] if k!='job'}
    maxima['FD_Jacobian_max_abs_uT_per_mm_per_q']=max(float(np.max(np.abs(np.array(j)-results[1]['point_gradient_Jacobian_uT_per_mm_per_q'][v])))
        for v,j in results[0]['point_gradient_Jacobian_uT_per_mm_per_q'].items())
    limits={'center_vector_max_abs_mT':1e-9,'ROI_mean_abs_mT':1e-9,'CV_abs_ppm':1e-5,
            'raw_gradient_max_abs_uT_per_mm':1e-7,'FD_Jacobian_max_abs_uT_per_mm_per_q':1e-4}
    recovery=None
    if all((d/'recovery_diagnostics.json').exists() for d in dirs):
        rec=[load(d/'recovery_diagnostics.json') for d in dirs]
        recovery=max(float(np.max(np.abs(np.array(j)-rec[1]['recovered_gradient_Jacobian_uT_per_mm_per_q'][v])))
            for v,j in rec[0]['recovered_gradient_Jacobian_uT_per_mm_per_q'].items())
        maxima['recovered_Jacobian_max_abs_uT_per_mm_per_q']=recovery
        limits['recovered_Jacobian_max_abs_uT_per_mm_per_q']=1e-4
    answer={'reference':reference,'candidate':candidate,'identical_candidate_and_stencil_definitions':True,
        'maxima':maxima,'predeclared_limits':limits,'job_errors':errors,
        'passed_equivalence_gate':all(maxima[k]<=limits[k] for k in limits),
        'reference_seconds':results[0]['elapsed_s'],'candidate_seconds':results[1]['elapsed_s'],
        'speedup':results[0]['elapsed_s']/results[1]['elapsed_s'],
        'physical_gradient_zero_certified':False,
        'interpretation':'Same candidate numerical equivalence only. Mesh, spatial sampling and h-convergence remain separate quality checks.'}
    dump(dirs[1]/('comparison_to_'+reference+'.json'),answer)
    if not answer['passed_equivalence_gate']:raise RuntimeError('FD equivalence gate failed: '+str(maxima))
    return answer
def main():
    p=argparse.ArgumentParser();p.add_argument('reference');p.add_argument('candidate');a=p.parse_args()
    print(json.dumps(compare(a.reference,a.candidate),indent=2))
if __name__=='__main__':main()
