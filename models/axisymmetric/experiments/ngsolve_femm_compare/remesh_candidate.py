import json,time,shutil
import numpy as np
from shape_adjoint import Model,face_map
import axisym as a

base=a.BASE;cfg=json.loads((base/'adjoint/optimization_adjoint.json').read_text());p=np.array(cfg['p_mm']);u,M=face_map();case=base/'inputs/D80_H25_adjoint_candidate';case.mkdir(exist_ok=True)
for name in ['initial_model.fem','femm_24.csv','femm_96.csv','femm_192.csv']:shutil.copy2(base/'inputs/D80_H25_flat'/name,case/name)
ref=json.loads((base/'inputs/D80_H25_flat/reference.json').read_text());ref.update(name='D80_H25_adjoint_candidate',provenance='Independent NGSolve six-iteration candidate. No native FEMM candidate solve performed.');(case/'reference.json').write_text(json.dumps(ref,indent=2))
np.savetxt(case/'profile.csv',np.c_[40*u,M@p],delimiter=',',header='r_mm,front_z_mm',comments='');(case/'native_coefficients.json').write_text(json.dumps({'p_mm':p.tolist()},indent=2))
rows=[]
for L,h,order in [(3.84,1,3),(3.84,.5,4),(3.84,.25,4),(7.68,.5,4)]:
    rows.append(a.solve('D80_H25_adjoint_candidate',L=L,h=h,order=order,tol=1e-11,tag=f'D80_H25_candidate_remesh_L{L}_h{h}_p{order}'))
    (base/'adjoint/candidate_remesh_validation.json').write_text(json.dumps({'coefficients_mm':p.tolist(),'runs':rows},indent=2))
print('REMESH COMPLETE',flush=True)
# Independent shape-gradient mesh refinement at the initial flat design.
model=Model(h=.5,order=4);met=model.solve(np.zeros(10));gr,t=model.adjoints();(base/'adjoint/refined_gradient.json').write_text(json.dumps({'metrics':met,'gradient':gr,'timing':t,'setup_s':model.setup_s,'h':.5,'order':4,'L_m':3.84},indent=2));print('REFINED GRADIENT COMPLETE',flush=True)
