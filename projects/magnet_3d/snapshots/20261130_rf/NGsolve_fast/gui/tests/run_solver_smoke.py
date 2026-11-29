"""Explicit bounded hardware check; NOT collected by pytest.

Uses only its labelled synthetic p1 design. Never changes a user's conditions.
"""
import json
import os
from pathlib import Path
import sys
import time
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key] = '1'
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'gui'))
from magnet_gui.server import App
from solver_smoke_project import smoke_project

app = App(ROOT)
records = []
for mode in sys.argv[1:] or ['single', 'optimize']:
    job = app.jobs.start(smoke_project(), mode, {'max_iterations':1})
    print(json.dumps({'started':job},ensure_ascii=True),flush=True)
    last = None
    while True:
        state = app.jobs.get(job['id'])
        marker = (state['status'],state.get('stage'),state.get('progress',{}).get('evaluations'),state.get('progress',{}).get('nonlinear_residual'))
        if marker != last:
            print(json.dumps(state,ensure_ascii=True),flush=True);last=marker
        if state['status'] in ('completed','failed','cancelled'):
            break
        time.sleep(2)
    records.append(state)
    if state['status'] != 'completed':
        print((ROOT/'runs'/job['id']/'logs/solver.log').read_text(encoding='utf-8')[-6000:],flush=True)
        break
(ROOT/'gui/validation/solver_smoke_20261112.json').write_text(json.dumps(records,indent=2,ensure_ascii=False),encoding='utf-8')
sys.exit(0 if all(item['status']=='completed' for item in records) else 1)
