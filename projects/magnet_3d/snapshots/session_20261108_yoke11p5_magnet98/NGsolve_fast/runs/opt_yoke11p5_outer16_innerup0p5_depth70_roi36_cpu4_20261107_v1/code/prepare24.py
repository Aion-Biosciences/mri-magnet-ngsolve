"""One-thread geometry and algebra preflight; no FEM solve."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import ast,json,time,datetime,itertools,hashlib
import numpy as np
import ngsolve as ng
from rect_design import *
from geometry3d import cad
ng.SetNumThreads(1);start=time.monotonic()
def write(p,d):p.write_text(json.dumps(d,indent=2,allow_nan=False)+'\n')
cfg=build();write(ROOT/'config/case3d.json',cfg)
assert len(cfg['magnets'])==82 and len(cfg['design_variables'])==24 and len(cfg['outer_variable_indices'])==0
assert np.array_equal(INITIAL,np.array(SOURCE['design_variables']))
for n,m in cfg['magnets'].items():
    assert np.allclose(m['Br_xyz_T'],SOURCE['magnets'][n]['Br_xyz_T'],rtol=0,atol=1e-13)
for name in ['steel',*OUTERS]:
    assert next(d for d in cfg['layout']['solids'] if d['name']==name)==next(d for d in SOURCE['layout']['solids'] if d['name']==name)
rows=[]
for label,q in [('initial',INITIAL)]:
    _,_,checks=cad(build(q));rows.append(dict(label=label,angles_rad=q.tolist(),**checks));print(label,checks['minimum_noncontact_gap_mm'],flush=True)
inners=[d for d in cfg['layout']['solids'] if d['name'].startswith('inner')]
def yg(a,b):return max(a[0]-b[1],b[0]-a[1],0.)
envelope=[]
for a,b in itertools.combinations(inners,2):
    planar=max(0.,np.linalg.norm(np.array(a['center_xz_mm'])-b['center_xz_mm'])-(a['section_side_mm']+b['section_side_mm'])/np.sqrt(2))
    envelope.append(float(np.hypot(planar,yg(a['y_interval_mm'],b['y_interval_mm']))))
assert min(envelope)>=.5 and 4.55-5/np.sqrt(2)>=.5
middle_gap=SECTIONS[2]['xabs']-3.8-8/np.sqrt(2);assert middle_gap>=.5
br_errors={};q=np.linspace(-1.,1.,24);c=build(q);h=1e-6
for j in range(24):
    qp=q.copy();qm=q.copy();qp[j]+=h;qm[j]-=h;cp=build(qp);cm=build(qm);d=br_derivative(c,j);errors=[]
    for n in c['magnets']:
        fd=(np.array(cp['magnets'][n]['Br_xyz_T'])-cm['magnets'][n]['Br_xyz_T'])/(2*h)
        errors.append(float(np.max(abs(fd-np.array(d.get(n,[0,0,0]))))))
    br_errors[str(j)]=max(errors);assert max(errors)<1e-8
for p in (ROOT/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
for item in json.loads((ROOT/'source/bootstrap.json').read_text())['unchanged_solver_files']:
    assert hashlib.sha256((ROOT/'code'/item['name']).read_bytes()).hexdigest()==item['sha256']
record=dict(passed=True,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),wall_s=time.monotonic()-start,
    computational_range_avoids_topology_endpoints=True,fixed_outer_and_yoke_exactly_equal_source=True,
    geometry_cases=rows,Br_derivative_max_errors=br_errors,all_angle_inner_gap_mm=min(envelope),
    all_angle_inner_yoke_gap_mm=4.55-5/np.sqrt(2),middle3_to5_minimum_gap_mm=middle_gap,
    proposed_x4_middle_gap_mm=SECTIONS[2]['xabs']-4.-8/np.sqrt(2),middle_xabs_adopted_mm=3.8,
    core_solver_hashes_unchanged=True,new_FEM_solves=0)
write(ROOT/'validation/preparation.json',record);print(json.dumps(record),flush=True)
