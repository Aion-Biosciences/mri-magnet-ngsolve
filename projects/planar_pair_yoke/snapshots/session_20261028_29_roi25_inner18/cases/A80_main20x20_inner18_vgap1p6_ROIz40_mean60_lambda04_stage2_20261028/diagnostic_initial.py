import sys,faulthandler,runpy
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'code'))
faulthandler.enable();faulthandler.dump_traceback_later(45,repeat=True)
sys.argv=['run_stage2.py','initial']
try:runpy.run_path(str(R/'code/run_stage2.py'),run_name='__main__')
finally:faulthandler.cancel_dump_traceback_later()
