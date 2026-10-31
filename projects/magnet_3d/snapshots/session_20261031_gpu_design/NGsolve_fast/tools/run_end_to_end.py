"""Explicit full optimization benchmark. No default execution, no reference writes."""
import argparse,json,sys,time,traceback,hashlib
import manage

def main():
    p=argparse.ArgumentParser();p.add_argument('--name',required=True);p.add_argument('--method',required=True,choices=['cpu-fd','gpu-adjoint'])
    p.add_argument('--baseline-only',action='store_true');p.add_argument('--resume-after-baseline',action='store_true')
    args=p.parse_args();run=manage.checked_run(args.name)
    if not (run/'prepared.json').exists():raise RuntimeError('Prepare a unique run through manage.py first')
    now=time.monotonic();record=dict(method=args.method,started_utc=manage.now(),complete=False,stages=[])
    manifest={q.relative_to(manage.ROOT).as_posix():hashlib.sha256(q.read_bytes()).hexdigest() for q in (manage.ROOT/'reference').rglob('*') if q.is_file()}
    manage.write(run/'validation/reference_before.json',manifest)
    output=run/'end_to_end.json'
    if output.exists():raise RuntimeError('Benchmark output exists; do not overwrite')
    def event(stage,**kw):
        manage.write(run/'benchmark_status.json',dict(utc=manage.now(),stage=stage,elapsed_s=time.monotonic()-now,**kw))
        print(json.dumps(dict(stage=stage,**kw)),flush=True)
    def timed(stage,func):
        event(stage);t=time.monotonic();result=func();record['stages'].append(dict(stage=stage,seconds=time.monotonic()-t))
        manage.write(output,record);return result
    try:
        if not args.resume_after_baseline:
            if args.method=='cpu-fd':timed('fresh_baseline',lambda:manage.baseline(run))
            else:
                def baseline():
                    sys.path.insert(0,str(run/'code'));from gpu_search import baseline as go
                    return go()
                timed('fresh_baseline',baseline)
        else:
            record['baseline_reused_for_preflight']=True
            record['baseline_wall_s']=manage.read(run/'baseline_preflight.json')['elapsed_s']
        if args.baseline_only:
            record.update(preflight_only=True,elapsed_s=time.monotonic()-now)
            manage.write(run/'baseline_preflight.json',record)
            output.unlink();event('baseline_preflight_complete');return
        timed('optimization_phase1',lambda:manage.execute(run,'run_optimize.py'))
        result=manage.read(run/'results/optimization_result.json')
        if result['termination']['reason']=='Iteration limit reached':
            timed('optimization_phase2',lambda:manage.continue_phase(run))
            result=manage.read(run/'results/optimization_result.json')
        after={q.relative_to(manage.ROOT).as_posix():hashlib.sha256(q.read_bytes()).hexdigest() for q in (manage.ROOT/'reference').rglob('*') if q.is_file()}
        assert manifest==after,'Reference changed'
        record.update(complete=True,finished_utc=manage.now(),elapsed_s=time.monotonic()-now,
            full_optimization_wall_s=time.monotonic()-now+record.get('baseline_wall_s',0),selected=result['selected'],termination=result['termination'],
            reference_files_unchanged=len(after),phase_results=['phase_archive/phase1/results/optimization_result.json','results/optimization_result.json'] if (run/'phase_archive/phase1').exists() else ['results/optimization_result.json'])
        manage.write(output,record);event('complete',seconds=record['full_optimization_wall_s'],J=result['selected']['J'],mean_mT=result['selected']['mean_mT'])
    except BaseException:
        record.update(error=traceback.format_exc(),elapsed_s=time.monotonic()-now)
        manage.write(output,record);event('failed');raise

if __name__=='__main__':main()
