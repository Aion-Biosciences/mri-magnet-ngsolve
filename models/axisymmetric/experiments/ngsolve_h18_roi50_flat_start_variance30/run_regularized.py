"""Sequential phase driver. Phase 30 requires a recorded phase-10 report gate."""
from pathlib import Path
import json,csv,time,shutil,sys
import numpy as np
import axisym as a
from shape_adjoint import Model,face_map
from radial_regularization import RegularizedModel,RadialThicknessVariance
from material_law import SteelLaw
from optimization_run import write_json
from optimize_small import run

ROOT=a.BASE;CASE='D100_H18_T8_ROI50_flat'
def load(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def weights():
    with (ROOT/'calibration/lambda_candidates.csv').open(encoding='utf-8-sig') as f:
        return {str(int(float(r['regularizer_percent_of_current_JB']))):float(r['lambda_dimensionless']) for r in csv.DictReader(f)}
def make_model(weight):return RegularizedModel(Model(case_name=CASE,L=4.8,h=1,order=3,n=load(ROOT/'study/numerical_settings.json')['optimization_n'],tol=1e-11,steel_law=SteelLaw('sensors2024')),weight)
def shape_metrics(p):
    u,M=face_map();return RadialThicknessVariance(50*u,M,-8).evaluate(p)[0]
def projected(g,p):
    g=np.array(g,copy=True);p=np.asarray(p);g[(p<-4.5+1e-9)&(g>0)]=0;g[(p>4.5-1e-9)&(g<0)]=0;return g
def validate():
    start=time.perf_counter();p=np.array(load(ROOT/'baseline/selected_candidate.json')['p_mm'])*.8
    # Interior validation stays within the unchanged coefficient box.
    m=make_model(weights()['30']);base=m.solve(p,zero=True);vec=m.g.vec.FV().NumPy().copy();gr,tm=m.adjoints();rows=[]
    directions=[np.eye(10)[j] for j in [0,1,4,9]]
    rng=np.random.default_rng(251030);directions += [v/np.linalg.norm(v) for v in rng.normal(size=(2,10))]
    for i,d in enumerate(directions):
        for eps in ([.005,.0025] if i>=4 else [.0025]):
            m.g.vec.FV().NumPy()[:]=vec;plus=m.solve(p+eps*d)
            m.g.vec.FV().NumPy()[:]=vec;minus=m.solve(p-eps*d)
            row={'direction':i,'step_mm':eps,'vector':d.tolist()}
            for key in ['J','J_B','J_t','center_T','gradient_T_m']:
                ad=float(np.asarray(gr[key])@d);fd=(plus[key]-minus[key])/(2*eps)
                row[key]={'adjoint':ad,'central_difference':fd,'relative_error':abs(fd-ad)/max(abs(ad),1e-10),'absolute_error':abs(fd-ad)}
            rows.append(row);print('VALIDATE',i,eps,row['J']['relative_error'],flush=True)
    out={'base':base,'p_mm':p.tolist(),'gradient':gr,'rows':rows,'wall_s':time.perf_counter()-start,'adjoint_timing':tm,'weight':weights()['30']}
    write_json(ROOT/'verification/combined_gradient_validation.json',out)
    assert max(r['J']['relative_error'] for r in rows)<1e-3
    assert max(r['J_t']['absolute_error'] for r in rows)<1e-8
    print('GRADIENT VALIDATION PASSED',out['wall_s'],flush=True)