"""Validate baseline vs LD_PRELOAD in separate processes with the same tiny mesh."""
from pathlib import Path
import os,sys,subprocess,json
import numpy as np

p=Path(__file__).resolve().parent
out=p.parent/'results'
env=dict(os.environ)
env.pop('LD_PRELOAD',None)
logs=[]
for mode in ('baseline','preload'):
    current=dict(env)
    if mode=='preload': current['LD_PRELOAD']=str(p/'libprofile_cholesky.so')
    r=subprocess.run([sys.executable,'-B',str(p/'test_profile_cholesky_child.py'),mode],env=current,capture_output=True,text=True)
    (out/f'cholesky_smoke_{mode}.log').write_text(r.stdout+r.stderr)
    if r.returncode:
        print(r.stdout+r.stderr)
        raise SystemExit(r.returncode)
comparisons=[]
for i in range(3):
    a=np.load(out/f'cholesky_smoke_baseline_{i}.npz')
    b=np.load(out/f'cholesky_smoke_preload_{i}.npz')
    row={'repeat':i}
    for key in ('matrix','pre_applied'):
        row[key+'_relative_error']=float(np.linalg.norm(a[key]-b[key])/max(np.linalg.norm(a[key]),1e-300))
        row[key+'_exact_equal']=bool(np.array_equal(a[key],b[key]))
    comparisons.append(row)
profile=json.loads((out/'cholesky_smoke_preload.json').read_text())
for record in profile['records']:
    ev=record['profile']['events']
    assert record['profile']['marker_errors']==0,record
    assert record['profile']['marker_files_written']==2*sum(row['calls'] for row in ev.values()),record
    for name in ('ordering','symbolic_allocate','factor_new_inclusive','factor_spd_inclusive','factor_spd1_inclusive'):
        assert ev[name]['calls']>0,(name,record)
        assert ev[name]['seconds']>=0,(name,record)
        for call in range(1,ev[name]['calls']+1):
            for suffix in ('begin','end'):
                assert (out/f'cholesky_smoke_phase_{record["repeat"]}_{name}_{call}.{suffix}').is_file()
    assert ev['factor_new_inclusive']['seconds']>=ev['factor_spd_inclusive']['seconds']>=ev['factor_spd1_inclusive']['seconds']
result={'complete':True,'scope':'One-thread p2 nonlinear real unit cube, identical saved mesh, baseline versus LD_PRELOAD in separate processes','comparisons':comparisons,'profile':profile}
assert all(row['matrix_exact_equal'] and row['pre_applied_exact_equal'] for row in comparisons),comparisons
(out/'cholesky_smoke_validation.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2),flush=True)
