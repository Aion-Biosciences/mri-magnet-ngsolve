import json,sys,subprocess
from pathlib import Path
from scipy.sparse import eye
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root/'gui'))
from magnet_gui.rf_gpu_backend import factorize
f=factorize(eye(3,dtype=complex,format='csr'),work_directory=Path(__file__).parent)
s=json.loads((f.directory/'status.json').read_text());print('STATUS',s,flush=True)
r=subprocess.run(['wsl.exe','-d','Ubuntu-24.04','--','cat','/proc/'+str(s['pid'])+'/cmdline'],capture_output=True)
print('CMDLINE',repr(r.stdout),repr(r.stderr),flush=True)
print('REQUEST', (f.directory/'request.json').read_text(),flush=True)
f.close()
