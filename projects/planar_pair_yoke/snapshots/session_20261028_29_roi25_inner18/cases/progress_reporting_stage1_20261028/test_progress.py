import unittest,json,sys,time,subprocess,datetime,hashlib,uuid,shutil
from pathlib import Path
from unittest.mock import patch
import monitor,install_progress,progress_events
from types import SimpleNamespace
H=Path(__file__).resolve().parent;ROOT=H/'tests_artifacts'/uuid.uuid4().hex[:10];ROOT.mkdir(parents=True)

WORKER='''import json,time,sys,datetime
def emit(event,**kw):print(json.dumps(dict(event=event,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),**kw)),flush=True)
mode=sys.argv[1]
emit('evaluation_complete',evaluation=1,current=dict(evaluation=1,measured_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),mean_mT=61,weighted_RMS_ppm=200),best_feasible=dict(mean_mT=61,weighted_RMS_ppm=200))
emit('evaluation_started',evaluation=2)
emit('solver_iteration',evaluation=2,Newton_iteration=0,relative_residual=.01)
emit('solver_stage',evaluation=2,Newton_iteration=0,substage='factorization')
time.sleep(1.2 if mode in ['long','interrupt','timeout'] else .12)
if mode=='failure':print('intentional fixture failure',file=sys.stderr);sys.exit(7)
emit('evaluation_complete',evaluation=2,current=dict(evaluation=2,measured_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),mean_mT=60.1,weighted_RMS_ppm=180),best_feasible=dict(mean_mT=60.1,weighted_RMS_ppm=180))
emit('mean_constrained_iteration',iteration=3,objective_evaluations=2)
'''
(ROOT/'worker.py').write_text(WORKER)

class Tests(unittest.TestCase):
 def launch(self,mode,case=None,timeout=5):
  case=case or ROOT/(mode+'-'+uuid.uuid4().hex[:5]);case.mkdir(exist_ok=True)
  f=(case/('monitor-'+uuid.uuid4().hex[:5]+'.log')).open('w')
  p=subprocess.Popen([sys.executable,'-B',str(H/'monitor.py'),'run','--case',str(case),'--phase','optimize','--heartbeat','.05','--timeout',str(timeout),'--',sys.executable,'-B',str(ROOT/'worker.py'),mode],stdout=f,stderr=subprocess.STDOUT)
  return case,p,f
 def first(self,case):
  until=time.monotonic()+5
  while time.monotonic()<until:
   paths=list((case/'.progress').glob('*/status.json'))
   if paths:
    try:return paths[0],monitor.read_json(paths[0])
    except ValueError:pass
   time.sleep(.02)
  self.fail('No status file')
 def done(self,p,f):code=p.wait(timeout=8);f.close();return code
 def test_normal(self):
  c,p,f=self.launch('success');self.assertEqual(self.done(p,f),0);path,d=self.first(c)
  self.assertEqual(d['status'],'completed');self.assertEqual(d['iteration'],3);self.assertEqual(d['evaluation'],2)
  self.assertEqual(d['measurements']['current']['mean_mT'],60.1);self.assertFalse(d['heartbeat']['child_alive'])
  for line in (path.parent/'events.jsonl').read_text().splitlines():json.loads(line)
 def test_failure(self):
  c,p,f=self.launch('failure');self.assertEqual(self.done(p,f),1);path,d=self.first(c)
  self.assertEqual(d['status'],'failed');self.assertEqual(d['exit_code'],7);self.assertIn('intentional fixture failure',' '.join(d['error_tail']))
 def test_long_heartbeat_not_progress(self):
  c,p,f=self.launch('long');path,d=self.first(c)
  deadline=time.monotonic()+3
  while d['substage']!='factorization' and time.monotonic()<deadline:time.sleep(.02);d=monitor.read_json(path)
  first=d['heartbeat']['updated_utc'];progress=d['progress']['updated_utc'];measured=d['measurements']['last_completed']['measured_utc']
  time.sleep(.25);d=monitor.read_json(path)
  self.assertNotEqual(first,d['heartbeat']['updated_utc']);self.assertEqual(progress,d['progress']['updated_utc']);self.assertIsNone(d['measurements']['current']);self.assertEqual(measured,d['measurements']['last_completed']['measured_utc'])
  self.assertEqual(self.done(p,f),0)
 def test_interrupt(self):
  c,p,f=self.launch('interrupt');path,d=self.first(c);(path.parent/'interrupt.request').write_text('test explicit stop')
  self.assertEqual(self.done(p,f),130);d=json.loads(path.read_text());self.assertEqual(d['status'],'interrupted');self.assertFalse(d['heartbeat']['child_alive'])
 def test_timeout(self):
  c,p,f=self.launch('timeout',timeout=.2);self.assertEqual(self.done(p,f),1);path,d=self.first(c)
  self.assertEqual(d['status'],'failed');self.assertEqual(d['reason'],'Supervisor wall timeout')
 def test_parallel_separate_writers(self):
  c=ROOT/'parallel';c.mkdir();a=self.launch('success',c);b=self.launch('failure',c)
  self.done(a[1],a[2]);self.done(b[1],b[2]);rows=monitor.status(c,20)['runs']
  self.assertEqual(len(rows),2);self.assertEqual({r['status'] for r in rows},{'completed','failed'});self.assertEqual(len({r['run_id'] for r in rows}),2)
 def test_stale_and_unknown_values(self):
  c=ROOT/'stale';p=c/'.progress'/'fake';p.mkdir(parents=True);s=monitor.State(c,'mesh','fake',None).data
  self.assertIsNone(s['measurements']['current']);self.assertIsNone(s['iteration']);s['heartbeat']=dict(updated_utc='2020-01-01T00:00:00+00:00');monitor.atomic(p/'status.json',s)
  d=monitor.status(c,20)['runs'][0];self.assertTrue(d['possibly_stale_or_disconnected']);self.assertEqual(d['stage'],'mesh')
 def test_notice_cannot_raise_into_solver(self):
  with patch('builtins.print',side_effect=BrokenPipeError):self.assertFalse(progress_events.notice('test',value=1))
  self.assertFalse(progress_events.notice('test',value=float('nan')))
 def test_transient_windows_read_lock(self):
  with patch.object(Path,'read_text',side_effect=[PermissionError('writer replacement'),'{"ok":true}']):self.assertTrue(monitor.read_json('unused')['ok'])
 def test_cached_measurement_is_not_new_evaluation(self):
  s=monitor.State(ROOT,'optimize','cache',60);s.ingest(dict(event='evaluation_complete',evaluation=5,current=dict(measured_utc='2026-10-28T10:00:00+00:00',mean_mT=61),best_feasible=None))
  old=dict(evaluation=2,utc='2026-10-28T09:59:00+00:00',mean_B_T=.062)
  with patch('builtins.print') as output:progress_events.evaluation(old,old,.06,cached=True,evaluation_count=5)
  s.ingest(json.loads(output.call_args.args[0]));self.assertEqual(s.data['evaluation'],5);self.assertEqual(s.data['measurements']['current_source'],'cached_completed_state');self.assertEqual(s.data['measurements']['current']['measured_utc'],old['utc']);self.assertEqual(s.data['measurements']['last_completed']['mean_mT'],61)
 def test_status_storage_failure_does_not_stop_child(self):
  c=ROOT/'io_failure';c.mkdir()
  a=SimpleNamespace(case=str(c),phase='optimize',command=[sys.executable,'-B',str(ROOT/'worker.py'),'success'],mean_floor_mT=60.,heartbeat=.05,timeout=5,memory_gib=28)
  with patch.object(monitor,'atomic',side_effect=OSError('simulated status I/O failure')):self.assertEqual(monitor.supervise(a),0)
  logs=list((c/'.progress').glob('*/events.jsonl'));self.assertEqual(len(logs),1);last=json.loads(logs[0].read_text().splitlines()[-1]);self.assertEqual(last['status'],'completed')
 def test_kernel_ast_and_original_hash(self):
  m=json.loads((H/'source_manifest.json').read_text())
  for name,info in m.items():
   source=Path(info['source']);self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),info['sha256'])
   transformed=(H/'instrumented_template/code'/name).read_text();self.assertEqual(install_progress.numerical_ast(source.read_text()),install_progress.numerical_ast(transformed))
 def test_completed_case_refused(self):
  c=ROOT/'completed';(c/'results').mkdir(parents=True);(c/'results/optimizer_result.json').write_text('{}')
  with self.assertRaisesRegex(RuntimeError,'completed'):install_progress.install(c)
 def test_fresh_install_and_phase_launcher(self):
  c=ROOT/'fresh_launcher';(c/'code').mkdir(parents=True);(c/'config').mkdir()
  for name,info in json.loads((H/'source_manifest.json').read_text()).items():shutil.copy2(info['source'],c/'code'/name)
  (c/'config/optimization.json').write_text(json.dumps(dict(mean_field_lower_bound_T=.06)))
  (c/'runner.py').write_text(WORKER)
  report=install_progress.install(c);self.assertTrue(report['numerical_AST_unchanged'])
  with (c/'launcher.log').open('w') as f:
   p=subprocess.run([sys.executable,'-B',str(c/'run_with_progress.py'),'optimize','--threads','2','--timeout','5'],stdout=f,stderr=subprocess.STDOUT,timeout=8)
  self.assertEqual(p.returncode,0);rows=monitor.status(c,20)['runs'];self.assertEqual(len(rows),1);self.assertEqual(rows[0]['mean_floor_mT'],60.);self.assertEqual(rows[0]['status'],'completed')

if __name__=='__main__':
 suite=unittest.defaultTestLoader.loadTestsFromTestCase(Tests);start=time.monotonic();result=unittest.TextTestRunner(verbosity=2).run(suite)
 report=dict(tests_run=result.testsRun,failures=len(result.failures),errors=len(result.errors),successful=result.wasSuccessful(),elapsed_s=time.monotonic()-start,artifact_directory=str(ROOT),completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
 (H/'test_results.json').write_text(json.dumps(report,indent=2));print(json.dumps(report));sys.exit(0 if result.wasSuccessful() else 1)
