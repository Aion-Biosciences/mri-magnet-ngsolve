"""Local child supervisor. Heartbeat is explicitly distinct from numerical progress."""
import argparse,datetime,json,os,queue,subprocess,sys,threading,time,uuid
from pathlib import Path
try:import psutil
except ImportError:psutil=None

def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def read_json(path):
    for delay in [0,.01,.03,.1]:
        if delay:time.sleep(delay)
        try:return json.loads(Path(path).read_text(encoding='utf8'))
        except PermissionError as exc:last_error=exc
    raise last_error
def atomic(path,data):
    tmp=path.with_suffix('.pending');tmp.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False),encoding='utf8')
    for delay in [0,.01,.03]:
        if delay:time.sleep(delay)
        try:os.replace(tmp,path);return True
        except PermissionError:pass
    return False

def publish(path,data):
    try:
        if atomic(path,data):return True
        message='Atomic status replacement deferred'
    except OSError as exc:message=type(exc).__name__+': '+str(exc)
    data['telemetry_errors']+=1;data['last_telemetry_error']=message
    if data['telemetry_errors']==1:print('Telemetry write unavailable; child continues: '+message,file=sys.stderr,flush=True)
    return False

def append(handle,text,data):
    try:handle.write(text);handle.flush();return True
    except OSError as exc:
        data['telemetry_errors']+=1;data['last_telemetry_error']=type(exc).__name__+': '+str(exc)
        if data['telemetry_errors']==1:print('Telemetry log unavailable; child continues',file=sys.stderr,flush=True)
        return False

class State:
    def __init__(self,case,phase,run_id,floor):
        self.data=dict(schema_version=1,run_id=run_id,case=str(case),phase=phase,stage=phase if phase in ['mesh','output','preparation'] else 'preparation',
            started_utc=utc(),finished_utc=None,status='running',exit_code=None,reason=None,
            mean_floor_mT=floor,iteration=None,evaluation=None,substage=None,
            progress=dict(updated_utc=None,event=None,Newton_iteration=None,relative_residual=None),
            measurements=dict(current=None,current_source=None,last_completed=None,best_feasible=None),
            log=dict(last_line_utc=None,bytes=0),heartbeat=None,telemetry_errors=0)
    def ingest(self,row):
        e=row.get('event');now=utc();d=self.data
        if row.get('worker_resource'):d['worker_resource']=row['worker_resource']
        if e not in ['evaluation_started','solver_stage','solver_iteration','evaluation_complete','mean_constrained_iteration','implicit_tangents_ready','constant_source_rhs_prepared','constrained_finished','engine_ready','validation_complete','roundoff_termination','uniformity_evaluation_ready']:return
        d['progress'].update(updated_utc=now,event=e,event_utc=row.get('utc'))
        if row.get('evaluation') is not None:d['evaluation']=row['evaluation']
        if row.get('objective_evaluations') is not None:d['evaluation']=row['objective_evaluations']
        if e=='evaluation_started':
            d['stage']='FEM';d['substage']='starting_state_solve';d['measurements']['current']=None;d['measurements']['current_source']=None
            d['progress'].update(Newton_iteration=None,relative_residual=None)
        elif e in ['solver_stage','solver_iteration']:
            d['stage']='FEM';d['substage']=row.get('substage','nonlinear_residual')
            if d['substage']=='operator_setup':d['stage']='preparation'
            elif d['substage']=='meshing':d['stage']='mesh'
            elif d['substage']=='sensitivity':d['stage']='sensitivity'
            if 'Newton_iteration' in row:d['progress']['Newton_iteration']=row['Newton_iteration']
            if 'relative_residual' in row:d['progress']['relative_residual']=row['relative_residual']
        elif e=='evaluation_complete':
            d['stage']='evaluation_complete';d['substage']=None
            d['measurements'].update(current=row.get('current'),current_source='cached_completed_state' if row.get('cached_state') else 'fresh_completed_state',best_feasible=row.get('best_feasible'))
            if not row.get('cached_state'):d['measurements']['last_completed']=row.get('current')
        elif e=='mean_constrained_iteration':
            d['stage']='optimization';d['substage']=None;d['iteration']=row.get('iteration')
        elif e in ['implicit_tangents_ready','constant_source_rhs_prepared']:
            d['stage']='sensitivity';d['substage']=e
        elif e=='constrained_finished':
            d['stage']='optimization_finished';d['substage']=None;d['iteration']=row.get('iterations')
        elif e=='engine_ready':d['stage']='prepared';d['substage']=None
        elif e=='validation_complete':d['stage']='validation_finished';d['substage']=None
        elif e=='roundoff_termination':d['substage']='roundoff_limited_solver_acceptance'

def supervise(a):
    case=Path(a.case).resolve();assert case.is_dir(),case
    command=a.command[1:] if a.command and a.command[0]=='--' else a.command
    if not command:raise ValueError('A child command is required after --')
    run_id=a.phase+'-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+uuid.uuid4().hex[:8]
    out=case/'.progress'/run_id;out.mkdir(parents=True,exist_ok=False)
    state=State(case,a.phase,run_id,a.mean_floor_mT);d=state.data
    q=queue.Queue(maxsize=256);start=time.monotonic();last_snapshot=0.;child=None;reason=None;status=None;tail=[]
    with (out/'stdout.log').open('w',encoding='utf8') as raw,(out/'events.jsonl').open('a',encoding='utf8') as events:
        try:
            child=subprocess.Popen(command,cwd=case,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                text=True,encoding='utf8',errors='replace',bufsize=1,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            d['child_pid']=child.pid;d['monitor_pid']=os.getpid();d['command']=command
            proc=psutil.Process(child.pid) if psutil else None
            def pump():
                try:
                    for line in child.stdout:q.put(line)
                finally:q.put(None)
            thread=threading.Thread(target=pump,daemon=True);thread.start();eof=False
            print(json.dumps(dict(run_id=run_id,status_path=str(out/'status.json'),child_pid=child.pid)),flush=True)
            while True:
                for unused in range(128):
                    try:line=q.get_nowait()
                    except queue.Empty:break
                    if line is None:eof=True;break
                    append(raw,line,d);d['log']['last_line_utc']=utc();d['log']['bytes']+=len(line.encode('utf8'));tail=(tail+[line.rstrip()])[-8:]
                    try:row=json.loads(line)
                    except (ValueError,TypeError):continue
                    if isinstance(row,dict) and row.get('event'):
                        state.ingest(row);append(events,json.dumps(dict(received_utc=utc(),**row),ensure_ascii=False)+'\n',d)
                elapsed=time.monotonic()-start;alive=child.poll() is None
                if alive and (out/'interrupt.request').exists():status='interrupted';reason='Explicit interrupt request for this run'
                if alive and a.timeout and elapsed>a.timeout:status='failed';reason='Supervisor wall timeout'
                rss=cpu=None
                if proc and alive:
                    try:
                        family=[proc]+proc.children(recursive=True)
                        rss=sum(p.memory_info().rss for p in family if p.is_running())
                        cpu=sum(sum(p.cpu_times()[:2]) for p in family if p.is_running())
                        d['resource_scope']='child_process_tree'
                    except psutil.Error:pass
                worker=d.get('worker_resource')
                if worker and rss is None:
                    rss=worker.get('RSS_bytes');cpu=worker.get('CPU_s');d['resource_scope']='worker_self_report; timestamp in worker_resource'
                if alive and a.memory_gib and rss and rss>a.memory_gib*2**30:status='failed';reason='Supervisor memory ceiling'
                if reason and alive:
                    if proc:
                        try:
                            for p in reversed(proc.children(recursive=True)):p.terminate()
                        except psutil.Error:pass
                    child.terminate();child.wait(timeout=10);alive=False
                if elapsed-last_snapshot>=a.heartbeat or last_snapshot==0:
                    d['elapsed_s']=elapsed;d['heartbeat']=dict(updated_utc=utc(),child_alive=alive,CPU_s=cpu,RSS_bytes=rss)
                    publish(out/'status.json',d)
                    last_snapshot=elapsed
                if not alive and eof and q.empty():break
                time.sleep(.05)
            code=child.wait();d.update(status=status or ('completed' if code==0 else 'failed'),exit_code=code,reason=reason or (None if code==0 else 'Child returned nonzero exit status'))
            if code:d['error_tail']=tail
        except KeyboardInterrupt:
            if child and child.poll() is None:child.terminate();child.wait(timeout=10)
            d.update(status='interrupted',exit_code=130,reason='Monitor KeyboardInterrupt')
        except Exception as exc:
            if child and child.poll() is None:child.terminate();child.wait(timeout=10)
            d.update(status='failed',exit_code=1,reason=type(exc).__name__+': '+str(exc),error_tail=tail)
        finally:
            d.update(finished_utc=utc(),elapsed_s=time.monotonic()-start)
            d['heartbeat']=dict(updated_utc=utc(),child_alive=False,CPU_s=None,RSS_bytes=None)
            append(events,json.dumps(dict(event='supervisor_terminal',utc=utc(),status=d['status'],exit_code=d['exit_code'],reason=d['reason']))+'\n',d)
            publish(out/'status.json',d)
    print(json.dumps(dict(run_id=run_id,status=d['status'],exit_code=d['exit_code'],status_path=str(out/'status.json'))),flush=True)
    return 0 if d['status']=='completed' else 130 if d['status']=='interrupted' else 1

def status(case,stale_seconds):
    now=datetime.datetime.now(datetime.timezone.utc);rows=[];unreadable=[]
    for p in sorted((Path(case)/'.progress').glob('*/status.json')):
        try:d=read_json(p)
        except (OSError,ValueError) as exc:
            unreadable.append(dict(path=str(p),reason=type(exc).__name__+': '+str(exc)));continue
        def age(s):return None if not s else (now-datetime.datetime.fromisoformat(s)).total_seconds()
        d['freshness']=dict(heartbeat_age_s=age((d.get('heartbeat') or {}).get('updated_utc')),progress_age_s=age(d['progress'].get('updated_utc')),log_age_s=age(d['log'].get('last_line_utc')),
            measurement_age_s=age((d['measurements'].get('last_completed') or {}).get('measured_utc')))
        d['possibly_stale_or_disconnected']=d['status']=='running' and (d['freshness']['heartbeat_age_s'] is None or d['freshness']['heartbeat_age_s']>stale_seconds)
        if 'resource_scope' not in d:d['resource_scope']='legacy_direct_child_only; may be Python launcher, not FEM resource usage'
        rows.append(d)
    return dict(read_utc=utc(),case=str(Path(case).resolve()),runs=rows,unreadable_runs=unreadable,note='Heartbeat proves monitor/child liveness only; progress and measurement timestamps are separate. No automatic chat notification.')

def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='action',required=True)
    r=sub.add_parser('run');r.add_argument('--case',required=True);r.add_argument('--phase',required=True);r.add_argument('--mean-floor-mT',type=float);r.add_argument('--heartbeat',type=float,default=5.);r.add_argument('--timeout',type=float,default=7200);r.add_argument('--memory-gib',type=float,default=28.);r.add_argument('command',nargs=argparse.REMAINDER)
    s=sub.add_parser('status');s.add_argument('--case',required=True);s.add_argument('--stale-seconds',type=float,default=20.)
    a=p.parse_args()
    if a.action=='status':print(json.dumps(status(a.case,a.stale_seconds),ensure_ascii=False));return 0
    if a.heartbeat<=0:p.error('heartbeat must be positive')
    return supervise(a)
if __name__=='__main__':sys.exit(main())
