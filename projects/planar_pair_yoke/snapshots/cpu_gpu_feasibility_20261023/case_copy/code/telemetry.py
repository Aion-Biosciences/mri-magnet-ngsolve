import datetime,json,os,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def json_value(value):
    if hasattr(value,'tolist'):return value.tolist()
    raise TypeError('Unsupported JSON value: '+type(value).__name__)
def atomic_json(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(value,indent=2,allow_nan=False,default=json_value),encoding='utf-8');os.replace(tmp,path)
def emit(event,**kw):
    row={'utc':utc(),'event':event,**kw};line=json.dumps(row,allow_nan=False,default=json_value);print(line,flush=True)
    with (ROOT/'logs/progress.jsonl').open('a',encoding='utf-8') as f:f.write(line+'\n');f.flush()
def status(**kw):
    path=ROOT/'status.json';old=json.loads(path.read_text()) if path.exists() else {}
    if kw.get('stage') in ('state_solve','line_search','meshing','initial_solve','diagnostic_solve'):
        metrics=['RMS_ppm','mean_B_T','mean_mT','center_Bmag_T','center_mT','relative_variance','center_Bx_Bz_T','sampled_p2p_mean_ppm']
        if any(k in old for k in metrics):old['last_completed_metrics']={k:old[k] for k in metrics+['angles_deg','theta_deg','utc'] if k in old}
        for k in metrics:old.pop(k,None)
    live_stages=('state_solve','line_search','meshing','initial_solve','diagnostic_solve','optimization_running','optimizer_iteration','remeshing','final_cold_validation','final_mesh_sensitivity','final_boundary_sensitivity','drawing_saved_solutions')
    if kw.get('stage') in live_stages and 'active' not in kw:kw['active']=True
    old.update(kw);old.update(utc=utc(),pid=os.getpid());atomic_json(path,old)
