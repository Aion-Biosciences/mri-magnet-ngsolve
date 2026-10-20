"""Compare the objective gap with observed numerical changes, not a formal bound."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parent

def main():
    path=ROOT/'study/final_summary.json';summary=json.loads(path.read_text());assert summary['validation_passed']
    jobs={(v['case'],v['name']):v['result'] for v in summary['independent_jobs']}
    observed=[]
    for case in ['previous_d20','optimized_flat_start']:
        def jb(name):return (jobs[case,name]['metrics']['192']['rms_ppm']/100)**2
        observed.append({'case':case,'abs_medium_to_fine_J_B_change':abs(jb('primary_fine')-jb('primary_medium')),
                         'abs_air_domain_J_B_change':abs(jb('primary_large_domain')-jb('primary_medium'))})
    gap=abs(summary['initial_dependence']['previous_to_new_total_objective_change'])
    mesh=sum(v['abs_medium_to_fine_J_B_change'] for v in observed)
    domain=sum(v['abs_air_domain_J_B_change'] for v in observed)
    summary['initial_dependence']['objective_comparison_resolution']={'absolute_total_objective_gap':gap,'observed_per_shape':observed,
        'sum_observed_mesh_J_B_changes':mesh,'sum_observed_domain_J_B_changes':domain,'gap_below_observed_mesh_changes':gap<mesh,
        'not_a_formal_error_bound':True,'interpretation':'The two local solutions have nearly identical total objectives. A gap below the observed numerical changes does not support a reliable ranking. Report the finite profile difference and material sensitivity separately.'}
    path.write_text(json.dumps(summary,indent=2),encoding='utf-8');print(json.dumps(summary['initial_dependence'],indent=2))
if __name__=='__main__':main()
