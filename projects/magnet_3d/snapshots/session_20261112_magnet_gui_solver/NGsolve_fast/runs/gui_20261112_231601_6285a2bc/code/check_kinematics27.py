"""Cheap coordinate and remanence checks for all27 columns; no field solve."""
from pathlib import Path
import json,numpy as np
from model27 import build,ROOT,br_derivative,INITIAL,SOURCE
from motion27 import prescribed
q=np.linspace(-1.2,1.2,27);c=build(q);h=1e-6;rows=[]
assert len(c['magnets'])==98 and len(c['design_variables'])==27
initial=build()
assert initial['objective']==SOURCE['objective'] and initial['constraints']==SOURCE['constraints']
for d in initial['layout']['solids']:
    if d['name']=='steel' or d['name'].startswith('outer') or d['name'].startswith('inner_r'):
        previous=next(v for v in SOURCE['layout']['solids'] if v['name']==d['name'])
        for key in ['vertices_mm','y_interval_mm','parts']:
            if key in previous:assert np.array_equal(np.array(d[key],dtype=object),np.array(previous[key],dtype=object))
for j in range(27):
    qp=q.copy();qm=q.copy();qp[j]+=h;qm[j]-=h
    cp=build(qp);cm=build(qm);plus={d['name']:d for d in cp['layout']['solids']};minus={d['name']:d for d in cm['layout']['solids']}
    errors=[];affected=[];br_errors=[];br=br_derivative(c,j)
    for d in c['layout']['solids']:
        if d['name']=='steel':continue
        p=np.asarray(d['vertices_mm']);n=d['name'];fd=(np.array(plus[n]['vertices_mm'])-minus[n]['vertices_mm'])/(2*h)
        xyz=np.c_[p[:,0],np.full(len(p),np.mean(d['y_interval_mm'])),p[:,1]]*.001
        actual=prescribed(c,n,xyz,j)*1000;errors.append(float(np.max(abs(fd-actual))))
        if np.max(abs(actual))>0:affected.append(n)
        fdbr=(np.array(cp['magnets'][n]['Br_xyz_T'])-cm['magnets'][n]['Br_xyz_T'])/(2*h)
        br_errors.append(float(np.max(abs(fdbr-np.array(br.get(n,[0.,0.,0.]))))))
    assert max(errors)<1e-7 and max(br_errors)<1e-8,(j,errors,br_errors)
    expected=(2 if j%3==0 else 4) if j<18 else 4
    assert len(affected)==expected,(j,affected)
    rows.append(dict(variable=j,max_error_mm_per_rad=max(errors),max_Br_error_T_per_rad=max(br_errors),affected_magnets=affected))
record=dict(passed=True,rows=rows,physical_magnets=98,variables=27,new_FEM_solves=0,
    symmetry='5mm:2/4/4 members,3mm:4/4/4 members; all contributions belong to each shared variable.',
    previous_5mm_shape_and_outer_yoke_unchanged=True)
(ROOT/'validation/shared_kinematics.json').write_text(json.dumps(record,indent=2)+'\n')
(ROOT/'config/case3d.json').write_text(json.dumps(initial,indent=2)+'\n')
print(json.dumps(dict(passed=True,variables=27,magnets=98,max_coordinate_error=max(r['max_error_mm_per_rad'] for r in rows),max_Br_error=max(r['max_Br_error_T_per_rad'] for r in rows))))

