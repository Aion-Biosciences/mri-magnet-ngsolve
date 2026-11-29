"""Honor the user's switch to a bottom-connected slit; retain all old results."""
import hashlib,json,os
from datetime import datetime,timezone
from pathlib import Path
import psutil

name='opt_outer3_depth62_z36_20261101_v2'
R=Path(__file__).resolve().parents[1]/'runs'/name
keep=['results/selected_candidate.json','results/best_feasible.json',
      'results/endpoint_cold/endpoint.json','results/endpoint_p5/endpoint.json']
before={s:hashlib.sha256((R/s).read_bytes()).hexdigest() for s in keep if (R/s).exists()}
roots=[]
for p in psutil.process_iter(['pid','cmdline']):
    argv=p.info['cmdline'] or []
    if name in argv and any(s.endswith('/outer3_depth62_z36_design_v2/execute_condition.py') for s in argv):
        roots.append(p)
assert len(roots)<=1
records=[]
for root in roots:
    targets=root.children(recursive=True)+[root]
    for p in targets:
        argv=p.cmdline()
        assert name in argv,(p.pid,argv)
        records.append(dict(pid=p.pid,cmdline=argv))
    for p in targets:
        try:p.terminate()
        except psutil.NoSuchProcess:pass
    gone,alive=psutil.wait_procs(targets,timeout=10)
    for p in alive:p.kill()
    gone,alive=psutil.wait_procs(alive,timeout=5)
    assert not alive
self=psutil.Process();exclude={os.getpid(),*[p.pid for p in self.parents()]}
remaining=[]
for p in psutil.process_iter(['pid','cmdline']):
    argv=p.info['cmdline'] or []
    if p.pid not in exclude and name in argv:remaining.append(dict(pid=p.pid,cmdline=argv))
assert not remaining
after={s:hashlib.sha256((R/s).read_bytes()).hexdigest() for s in before}
assert before==after
out=dict(utc=datetime.now(timezone.utc).isoformat(),reason='Explicit user request: stop current computation and try a slit with continuous bottom steel.',
         run=name,processes=records,remaining_matching_processes=remaining,stopped_only_this_run=True,
         saved_results_sha256=after,preserved_results_unchanged=True,independent_checks_complete=False,
         completed_checks=['cold','p5'],outer_check='interrupted; not accepted',
         final_report_and_git_pending_new_slit_condition=True,optimization_termination='numerical_symmetry_guard_failure_before_user_stop')
(R/'validation/user_stop_for_slit.json').write_text(json.dumps(out,indent=2)+'\n')
(R/'condition_stage.json').write_text(json.dumps(dict(stage='preserved_after_user_stop',status='stopped_by_user',**out),indent=2)+'\n')
print(json.dumps(out))
