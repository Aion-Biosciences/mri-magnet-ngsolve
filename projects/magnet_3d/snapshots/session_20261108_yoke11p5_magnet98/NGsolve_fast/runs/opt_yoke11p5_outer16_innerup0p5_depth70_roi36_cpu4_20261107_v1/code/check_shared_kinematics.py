"""Cheap exact-coordinate regression for all24 shared shape variables."""
from pathlib import Path
import json,numpy as np
from rect_design import build,ROOT
from arc_motion import prescribed
q=np.linspace(-1.2,1.2,24);c=build(q);h=1e-6;rows=[]
for j in range(24):
    qp=q.copy();qm=q.copy();qp[j]+=h;qm[j]-=h
    plus={d['name']:d for d in build(qp)['layout']['solids']};minus={d['name']:d for d in build(qm)['layout']['solids']}
    errors=[];affected=[]
    for d in c['layout']['solids']:
        if d['name']=='steel':continue
        p=np.asarray(d['vertices_mm']);n=d['name'];fd=(np.array(plus[n]['vertices_mm'])-minus[n]['vertices_mm'])/(2*h)
        xyz=np.c_[p[:,0],np.full(len(p),np.mean(d['y_interval_mm'])),p[:,1]]*.001
        actual=prescribed(c,n,xyz,j)*1000;errors.append(float(np.max(abs(fd-actual))))
        if np.max(abs(actual))>0:affected.append(n)
    assert max(errors)<1e-7,(j,errors)
    assert len(affected)==(2 if j%3==0 else 4),(j,affected)
    rows.append(dict(variable=j,max_error_mm_per_rad=max(errors),affected_magnets=affected))
(ROOT/'validation/shared_kinematics.json').write_text(json.dumps(dict(passed=True,rows=rows),indent=2)+'\n')
print('24 shared shape variables: exact coordinate FD and member counts passed')
