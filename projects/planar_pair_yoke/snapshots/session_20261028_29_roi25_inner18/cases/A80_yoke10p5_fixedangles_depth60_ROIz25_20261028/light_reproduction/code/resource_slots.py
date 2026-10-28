"""Linux per-case OS-released worker locks; cap total concurrent FEM processes."""
from contextlib import contextmanager
import time,os
@contextmanager
def worker_slot(root,maximum,timeout=1800):
 import fcntl
 directory=root/'cache/worker_slots';directory.mkdir(parents=True,exist_ok=True)
 start=time.monotonic();handle=None
 while handle is None:
  if (root/'STOP').exists():raise RuntimeError('Explicit case stop while waiting for worker slot')
  for i in range(maximum):
   f=(directory/f'slot{i}.lock').open('a+')
   try:fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
   except BlockingIOError:f.close();continue
   handle=f;break
  if handle is None:
   if time.monotonic()-start>timeout:raise TimeoutError('FEM worker capacity wait timeout')
   time.sleep(.25)
 try:yield
 finally:fcntl.flock(handle.fileno(),fcntl.LOCK_UN);handle.close()
