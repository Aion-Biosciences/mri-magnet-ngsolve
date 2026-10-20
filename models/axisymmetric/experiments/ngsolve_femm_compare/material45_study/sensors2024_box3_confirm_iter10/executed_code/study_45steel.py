"""Isolated 45# provisional material study. No FEMM COM or CAD writes."""
import json,time,sys,shutil
from pathlib import Path
import numpy as np
import axisym as a
from material_law import SteelLaw,steel_statistics
from shape_adjoint import Model,face_map
from optimization_run import write_json
from optimize_small import run

ROOT=a.BASE/'material45_study'
OLD=np.array(json.loads((a.BASE/'adjoint/optimization_adjoint.json').read_text())['p_mm'])

def init():
    ROOT.mkdir(exist_ok=False)
    root=a.BASE/'implementation_backups/material45_before';root.mkdir(parents=True,exist_ok=True)
    laws={name:SteelLaw(name) for name in ['sensors2024','ma2015']}
    write_json(ROOT/'materials.json',{k:v.metadata for k,v in laws.items()})
    for k,v in laws.items():np.savetxt(ROOT/(k+'_BH.csv'),v.bh,delimiter=',',header='B_T,H_A_m',comments='')
    rows=[]
    for name,law in laws.items():
        model=Model(steel_law=law)
        for shape,p in [('flat',np.zeros(10)),('old_candidate',OLD)]:
            met=model.solve(p,zero=True);stats=steel_statistics(model.mesh,model.Bp(model.g),law.bh[-1,0]);rows.append({'material':name,'shape':shape,'p_mm':p.tolist(),'metrics':met,'steel_B':stats,'setup_s':model.setup_s})
            write_json(ROOT/'baseline.json',rows);print('BASELINE',name,shape,met,stats,flush=True)
    validate(laws['sensors2024'],OLD,ROOT/'gradient_validation.json')

def validate(law,p,path):
    start=time.perf_counter();m=Model(steel_law=law);base=m.solve(p,zero=True);vec=m.g.vec.FV().NumPy().copy();gr,tm=m.adjoints();rows=[]
    rng=np.random.default_rng(4517);directions=[('coordinate_'+str(j),np.eye(10)[j],[.0025]) for j in range(10)]
    directions += [('random_'+str(j),d/np.linalg.norm(d),[.01,.005,.0025]) for j,d in enumerate(rng.normal(size=(2,10)))]
    for name,d,steps in directions:
        for h in steps:
            m.g.vec.FV().NumPy()[:]=vec;plus=m.solve(p+h*d);m.g.vec.FV().NumPy()[:]=vec;minus=m.solve(p-h*d)
            row={'direction':name,'vector':d.tolist(),'step_mm':h}
            for k in gr:
                ad=float(np.array(gr[k])@d);fd=(plus[k]-minus[k])/(2*h)
                row[k]={'adjoint':ad,'central_difference':fd,'relative_error':abs(fd-ad)/max(abs(ad),1e-12),'taylor_remainder':abs(plus[k]-base[k]-h*ad)}
            rows.append(row)
        print('VALIDATION',name,rows[-1]['J']['relative_error'],flush=True)
        write_json(path,{'material':law.metadata,'base':base,'gradient':gr,'rows':rows,'adjoint_time':tm,'setup_s':m.setup_s,'wall_s':time.perf_counter()-start})
    assert max(x['J']['relative_error'] for x in rows)<1e-3

def optimize(name,box,maxiter,initial=OLD):
    law=SteelLaw('sensors2024')
    return run('adjoint',maxiter=maxiter,initial_p=initial,output_dir=ROOT/name,model_factory=lambda:Model(steel_law=law),trust_box=(-box,box),validation_path=ROOT/'gradient_validation.json')

def make_case(name,p):
    case=a.BASE/'inputs'/name;case.mkdir(exist_ok=False)
    source=a.BASE/'inputs/D80_H25_flat'
    for f in ['initial_model.fem','femm_24.csv','femm_96.csv','femm_192.csv']:shutil.copy2(source/f,case/f)
    u,M=face_map();np.savetxt(case/'profile.csv',np.c_[40*u,M@p],delimiter=',',header='r_mm,front_z_mm',comments='')
    ref={'name':name,'radius_mm':40,'H_mm':25,'provenance':'45# provisional study. Coordinate-only quadrature templates. Material explicitly overridden by recorded SteelLaw; copied FEM file retains legacy N40 parameters and steel only for audit.'}
    write_json(case/'reference.json',ref);write_json(case/'native_coefficients.json',{'p_mm':p})
    return case

if __name__=='__main__':
    action=sys.argv[1]
    if action=='init':init()
    elif action=='optimize':
        name=sys.argv[2];box=float(sys.argv[3]);maxiter=int(sys.argv[4]);initial=OLD if len(sys.argv)==5 else np.array(json.loads(Path(sys.argv[5]).read_text())['p_mm'])
        optimize(name,box,maxiter,initial)
