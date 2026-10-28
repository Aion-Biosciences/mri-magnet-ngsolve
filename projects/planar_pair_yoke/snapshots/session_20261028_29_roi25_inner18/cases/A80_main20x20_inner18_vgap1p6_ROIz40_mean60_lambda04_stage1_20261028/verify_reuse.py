"""Dimension/provenance checks only; no PDE or finite differences."""
import sys,json,hashlib,datetime
from pathlib import Path
import numpy as np
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'code'))
from symmetry import expand,expansion_matrix
from case_spec import layout,read_case
c=read_case();o=json.loads((R/'config/optimization.json').read_text());S=Path(c['source_run'])
q=np.array(o['initial_parameters']);old=json.loads((S/'results/selected_candidate.json').read_text(encoding='utf8'))
assert np.array_equal(q,old['parameters']) and len(q)==18
v=expand(q);assert np.max(abs(v-old['record']['full_components_xz']))<1e-15
assert expansion_matrix().shape==(36,18) and np.linalg.matrix_rank(expansion_matrix())==18
for p in c['symmetry']['pairs']:
 l,r=p['left_index_0based'],p['right_index_0based'];assert abs(v[l]-v[r])<1e-15 and abs(v[18+l]+v[18+r])<1e-15
assert len(layout(c)['solids'])==21
same=[]
for p in (R/'code').glob('*.py'):
 source=S/'code'/p.name;assert p.read_bytes()==source.read_bytes();same.append(dict(name=p.name,sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
d=dict(checked_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),routine_PDE_FD_required=False,routine_PDE_FD_performed=False,dimension_mapping_checks_passed=True,objective_material_solver_kernels_preserved=True,exact_initial_parameters_from=str(S/'results/selected_candidate.json'),matched_code_files=same,reason='Geometry coordinates only; reuse already verified objective and source tangents per user policy. No solver/gradient implementation change.')
(R/'results/gradient_validation.json').write_text(json.dumps(d,indent=2),encoding='utf8');print(json.dumps(d))
