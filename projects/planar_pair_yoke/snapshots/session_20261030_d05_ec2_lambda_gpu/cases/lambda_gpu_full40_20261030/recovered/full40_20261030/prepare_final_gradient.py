"""Ensure feasibility restoration never uses a gradient at another design."""
import json,numpy as np
from gpu_search import GPUSearch,R
s=GPUSearch()
try:
 raw=json.loads((R/'results/selected_candidate.json').read_text())
 s.gradient(np.asarray(raw['angles10_rad']))
 g=json.loads((R/'results/last_gradient.json').read_text())
 assert np.max(np.abs(np.asarray(g['x_rad'])-raw['angles10_rad']))<1e-11
finally:s.close()
