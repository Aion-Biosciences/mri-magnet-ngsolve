"""Evaluate the adjoint at the actual final coefficients, not the preceding SLSQP point."""
import json,time
import numpy as np
from study_d100 import make_model,ROOT
from optimization_run import write_json

def evaluate_final(p):
    path=ROOT/'final_stationarity.json';p=np.asarray(p,float)
    if path.exists():
        saved=json.loads(path.read_text());np.testing.assert_array_equal(saved['p_mm'],p);return saved
    start=time.perf_counter();m=make_model();metrics=m.solve(p,zero=True);gradient,timing=m.adjoints()
    out={'p_mm':p.tolist(),'metrics':metrics,'gradient':gradient,'setup_s':m.setup_s,'adjoint_timing':timing,'wall_s':time.perf_counter()-start,'note':'Fresh nonlinear solve and adjoint at the exact final coefficients; separate from optimizer timing.'}
    write_json(path,out);return out
