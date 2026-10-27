"""Algebra/geometry contract tests only; the production ROI is confirmed z44."""
from pathlib import Path
import json,hashlib,ast
import numpy as np
from objective import value_and_derivative
from roi_evaluation import quadrature
from symmetry import expansion_matrix,expand,pairs
from case_spec import read_case,layout
from fixed_roi_contract import require_resolved_roi,source_disk_values_and_jacobian
R=Path(__file__).resolve().parents[1]
c=read_case();record={}
assert require_resolved_roi(c)==(0.,44.)
record['confirmed_yoke_relative_coordinate_mm']=[0.,44.]
pending=json.loads(json.dumps(c));pending['execution']['ROI_height_confirmed']=False
try:require_resolved_roi(pending)
except RuntimeError:record['unconfirmed_coordinate_blocked']=True
else:raise AssertionError('Pending-coordinate execution guard missing')
geom=layout(c);record['minimum_inner_clearance_mm']=geom['minimum_inner_clearance_mm']
assert len(geom['solids'])==45 and len(pairs())==21
record['solids']=45;record['inner_magnets']=42;record['mirror_pairs']=21
opt=json.loads((R/'config/optimization.json').read_text());q=np.asarray(opt['initial_parameters'])
full=expand(q);E=expansion_matrix();assert E.shape==(84,42) and np.linalg.matrix_rank(E)==42
for p in pairs():
    a,b=p['left_index_0based'],p['right_index_0based'];assert full[a]==full[b] and full[42+a]==-full[42+b]
v,jac=source_disk_values_and_jacobian(q);assert np.min(v)>=-1e-12
rng=np.random.default_rng(26026);d=rng.normal(size=42);d/=np.linalg.norm(d);eps=1e-5
fd=(source_disk_values_and_jacobian(q+eps*d)[0]-source_disk_values_and_jacobian(q-eps*d)[0])/(2*eps)
assert np.max(abs(fd-jac@d))<1e-9
record['source_disk_jacobian_max_abs_error']=float(np.max(abs(fd-jac@d)))
toy=rng.normal(size=84);assert abs((E.T@toy)@d-toy@(E@d))<1e-12
record['expansion_chain_rule_passed']=True
checks=[]
for zc in [44.,71.]:
    roi={**c['ROI'],'center_mm':[0.,zc]};x,z,w=quadrature(roi,nradius=100,nangle=400)
    assert abs(w.sum()-1)<1e-13
    assert abs(np.sum(w*x*x)-25/4)<1e-12 and abs(np.sum(w*(z-zc)**2)-1/4)<1e-12
    field=np.stack((.1+.001*(z-zc),np.zeros_like(x)),axis=-1)
    J,m=value_and_derivative(field,w);assert abs(m['RMS_ppm']-5000)<1e-8
    perturb=np.stack((.002+.0003*x,.001+.0002*(z-zc)),axis=-1)
    _,_,g=value_and_derivative(field,w,perturb);e=1e-4
    fd=(value_and_derivative(field+e*perturb,w)[0]-value_and_derivative(field-e*perturb,w)[0])/(2*e)
    assert abs(fd-g)<1e-11
    constant=np.stack((np.full_like(x,.1),np.zeros_like(x)),axis=-1);assert value_and_derivative(constant,w)[0]<1e-28
    checks.append(dict(test_ROI_center_z_mm=zc,points=w.size,linear_gradient_retained_RMS_ppm=m['RMS_ppm'],objective_derivative_abs_error=float(abs(fd-g))))
try:value_and_derivative(np.zeros_like(field),w)
except FloatingPointError:record['zero_mean_detected_without_clipping']=True
else:raise AssertionError('Zero-mean failure expected')
record['ROI_algebra_tests']=checks
manifest=json.loads((R/'config/source_manifest.json').read_text())
for r in manifest:assert hashlib.sha256(Path(r['source']).read_bytes()).hexdigest()==r['sha256']
record['source_files_unchanged']=len(manifest)
for p in (R/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
record.update(this_test_runs_FEM=False,this_test_runs_optimizer=False,selected_height=44.)
(R/'results/preparation_tests.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf8')
print(json.dumps(record,indent=2),flush=True)
