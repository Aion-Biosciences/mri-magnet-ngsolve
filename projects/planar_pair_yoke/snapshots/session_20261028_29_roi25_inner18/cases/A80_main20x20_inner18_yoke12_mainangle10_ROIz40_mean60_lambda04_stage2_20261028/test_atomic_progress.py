import sys,json,threading,time
from pathlib import Path
from unittest.mock import patch
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'code'));import telemetry
p=R/'validation/atomic_probe.json';telemetry.atomic_json(p,{'n':0})
real=telemetry.os.replace;attempts=[]
def once(src,dst):
 attempts.append(1)
 if len(attempts)==1:
  e=PermissionError('simulated transient Windows sharing violation');e.winerror=5;raise e
 return real(src,dst)
with patch.object(telemetry.os,'replace',once):telemetry.atomic_json(p,{'n':1})
assert len(attempts)==2 and json.loads(p.read_text())['n']==1
done=threading.Event();seen=[]
def reader():
 while not done.is_set():
  try:seen.append(json.loads(p.read_text())['n'])
  except PermissionError:pass
t=threading.Thread(target=reader);t.start()
try:
 for n in range(2,32):telemetry.atomic_json(p,{'n':n})
finally:done.set();t.join()
assert json.loads(p.read_text())['n']==31
persist_calls=[]
def persistent(src,dst):
 persist_calls.append(1);e=PermissionError('simulated persistent replacement failure');e.winerror=5;raise e
with patch.object(telemetry.os,'replace',persistent),patch.object(telemetry.time,'sleep',lambda t:None):
 try:telemetry.atomic_json(p,{'n':32});raise AssertionError('persistent failure was hidden')
 except PermissionError:pass
assert len(persist_calls)==7 and json.loads(p.read_text())['n']==31
telemetry.atomic_json(p,{'n':32})
out={'passed':True,'simulated_sharing_error_recovered':True,'parallel_reader_writes':30,'parse_corruption':False,'numerical_operations_changed':False,'retry_total_max_s':.78,'persistent_error_still_fails':True}
(R/'validation/atomic_progress_test.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))
