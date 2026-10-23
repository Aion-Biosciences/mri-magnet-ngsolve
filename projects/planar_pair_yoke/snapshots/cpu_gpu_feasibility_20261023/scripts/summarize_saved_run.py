"""Analyze existing logs only. No imports from the numerical case."""
import csv
import json
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT.parent/'A60_stage2_angle_x_height12_ROI10x2_opt30_20261022'

def read(rel):return json.loads((SOURCE/rel).read_text(encoding='utf-8'))
def rows(rel):return [json.loads(s) for s in (SOURCE/rel).read_text(encoding='utf-8').splitlines() if s.strip()]
def dist(values):
    v=sorted(values)
    return dict(n=len(v),sum=sum(v),min=min(v),median=statistics.median(v),mean=statistics.mean(v),max=max(v))

def main():
    opt=read('results/optimization_result.json');end=datetime.fromisoformat(opt['utc']);start=end-timedelta(seconds=opt['elapsed_s'])
    evals=[x for x in rows('results/shape_evaluations.jsonl') if x.get('label','').startswith('optimizer_')]
    assert len(evals)==opt['objective_and_gradient_evaluations']==56
    assert len({x['label'] for x in evals})==len(evals)
    progress=[x for x in rows('logs/progress.jsonl') if start<=datetime.fromisoformat(x['utc'])<=end]
    setup=[x for x in progress if x['event']=='shape_evaluator_ready']
    rebase=[x for x in progress if x['event']=='cold_rebase_complete']
    timing={k:dist([r['timing_s'][k] for r in evals]) for k in ['state_s','ROI_s','factor_s','adjoint_s','shape_partial_and_contraction_s','total_s']}
    eval_other=[r['timing_s']['total_s']-sum(r['timing_s'][k] for k in ['state_s','ROI_s','factor_s','adjoint_s','shape_partial_and_contraction_s']) for r in evals]
    init={k:sum(r.get(k,0) for r in setup) for k in ['mesh_s','ROI_operator_s','map_setup_s']}
    rb={k:sum(r.get(k,0) for r in rebase) for k in ['mesh_s','state_s','total_s']}
    known=timing['total_s']['sum']+sum(init.values())+rb['total_s']
    result={'source_run':SOURCE.name,'source_kind':'saved measurements, not rerun','created_utc':datetime.now(timezone.utc).isoformat(),'optimization_elapsed_s':opt['elapsed_s'],'accepted_iterations':opt['accepted_iterations'],'objective_gradient_evaluations':len(evals),'epochs':opt['epochs'],'stop_reason':opt['stop_reason'],'converged':opt['converged'],'evaluation_timing_s':timing,'evaluation_other_s':dist(eval_other),'Newton_updates':dist([x['state']['Newton_updates'] for x in evals]),'rebase_count':len(rebase),'rebase_inclusive_timing_s':rb,'reference_setup_count':len(setup),'reference_setup_measured_s':init,'unattributed_optimization_elapsed_s':opt['elapsed_s']-known,'ndofs_by_epoch':[{'epoch':e['epoch'],'ndof':e['ndof'],'elements':e['ne']} for e in setup],'meaning':{'factor_s':'consistent tangent matrix assembly + sparse Cholesky inverse construction, not triangular solve alone','adjoint_s':'ROI objective RHS construction + one inverse application','shape_partial_and_contraction_s':'12 residual parameter derivative applications + 12 contractions + 12 tangent inverse applications + predictor copies','state_s':'Newton residual applications, tangent assembly, inverse construction, correction solves, backtracking, status writes; excludes preceding geometry/quality gate','evaluation_other_s':'difference inside evaluation timer, mostly geometry/mesh-quality setup plus Python overhead; not individually measured','unattributed_optimization_elapsed_s':'remainder after logged inclusive evaluations, cold rebases, measured setup components; includes form construction, logs/checkpoint I/O, optimizer bookkeeping etc; cannot label it all output time'},'unmeasured_historically':['peak RAM','state residual vs assembly vs factorization vs triangular solve','shape partial vs tangent predictor solve','isolated output cost','actual BLAS worker count'],'full_study_stage_times':read('results/timing_summary.json'),'resource_policy':opt['resource_policy']}
    (ROOT/'results/saved_timing_breakdown.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    with (ROOT/'results/saved_timing_breakdown.csv').open('w',newline='',encoding='utf-8') as f:
        out=csv.writer(f);out.writerow(['component','seconds','percent_of_optimization','scope'])
        for k in ['state_s','ROI_s','factor_s','adjoint_s','shape_partial_and_contraction_s']:
            value=timing[k]['sum'];out.writerow([k,value,100*value/opt['elapsed_s'],'within 56 evaluations'])
        out.writerow(['evaluation_other',sum(eval_other),100*sum(eval_other)/opt['elapsed_s'],'unattributed inside evaluation timers'])
        for k,v in init.items():out.writerow(['reference_setup_'+k,v,100*v/opt['elapsed_s'],'8 references, no overlap with native rebases'])
        out.writerow(['native_cold_rebases',rb['total_s'],100*rb['total_s']/opt['elapsed_s'],'7 inclusive cold rebases'])
        out.writerow(['unattributed_optimizer',result['unattributed_optimization_elapsed_s'],100*result['unattributed_optimization_elapsed_s']/opt['elapsed_s'],'not a measured I/O-only time'])
    print(json.dumps({k:result[k] for k in ['optimization_elapsed_s','evaluation_timing_s','rebase_count','rebase_inclusive_timing_s','reference_setup_count','reference_setup_measured_s','unattributed_optimization_elapsed_s','Newton_updates','ndofs_by_epoch']},indent=2))

if __name__=='__main__':main()
