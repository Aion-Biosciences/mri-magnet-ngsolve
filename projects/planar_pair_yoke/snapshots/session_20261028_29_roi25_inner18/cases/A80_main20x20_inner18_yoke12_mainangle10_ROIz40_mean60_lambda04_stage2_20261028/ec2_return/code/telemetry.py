import datetime,json,os,time
from pathlib import Path
from progress_events import notice,metrics
_best_metrics=None
ROOT=Path(__file__).resolve().parents[1]
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def json_value(value):
    if hasattr(value,'tolist'):return value.tolist()
    raise TypeError('Unsupported JSON value: '+type(value).__name__)
def atomic_json(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(value,indent=2,allow_nan=False,default=json_value),encoding='utf-8')
    # Windows readers can briefly deny replacement despite successful writes.
    # Retry only this transient sharing race; persistent failures still surface.
    for delay in [.01,.02,.05,.1,.2,.4,None]:
        try:os.replace(tmp,path);break
        except PermissionError as e:
            if delay is None or getattr(e,'winerror',None) not in [5,32]:raise
            time.sleep(delay)
def emit(event,**kw):
    global _best_metrics
    if event=='shape_evaluation':
        rec=dict(kw);rec['mean_field_feasible']=rec['mean_B_T']>=.06;rec['strength_constraints_passed']=True
        m=metrics(rec,.06)
        if rec['mean_field_feasible'] and (_best_metrics is None or m['weighted_RMS_ppm']<_best_metrics['weighted_RMS_ppm']):_best_metrics=m
        notice('evaluation_complete',evaluation=kw.get('evaluation'),current=m,best_feasible=_best_metrics,cached_state=False)
    elif event=='optimizer_iteration':notice('mean_constrained_iteration',iteration=kw['iteration'],objective_evaluations=kw['calls'])
    elif event=='optimization_complete':notice('constrained_finished',iterations=kw['iterations'])
    elif event=='shape_evaluator_ready':notice('engine_ready')
    row={'utc':utc(),'event':event,**kw};line=json.dumps(row,allow_nan=False,default=json_value);print(line,flush=True)
    with (ROOT/'logs/progress.jsonl').open('a',encoding='utf-8') as f:f.write(line+'\n');f.flush()
def status(**kw):
    stage=kw.get('stage')
    if stage=='evaluation_started':notice('evaluation_started',evaluation=kw.get('evaluation'),label=kw.get('label'))
    elif stage=='state_solve':notice('solver_iteration',**{k:v for k,v in kw.items() if k!='stage'})
    elif stage in ['meshing','operator_setup','sensitivity']:notice('solver_stage',substage=stage,**{k:v for k,v in kw.items() if k not in ['stage','substage']})
    path=ROOT/'status.json';old=json.loads(path.read_text()) if path.exists() else {}
    if kw.get('stage') in ('state_solve','line_search','meshing','initial_solve','diagnostic_solve'):
        metrics=['RMS_ppm','mean_B_T','mean_mT','center_Bmag_T','center_mT','relative_variance','center_Bx_Bz_T','sampled_p2p_mean_ppm']
        if any(k in old for k in metrics):old['last_completed_metrics']={k:old[k] for k in metrics+['angles_deg','theta_deg','utc'] if k in old}
        for k in metrics:old.pop(k,None)
    old.update(kw);old.update(utc=utc(),pid=os.getpid());atomic_json(path,old)
