import json,time
import numpy as np
from shape_adjoint import Model
import axisym as a

out=a.BASE/'adjoint';out.mkdir(exist_ok=True);ts=time.perf_counter();m=Model();p=np.zeros(10);base=m.solve(p,zero=True);vec=m.g.vec.FV().NumPy().copy();gr,timing=m.adjoints();rows=[];totfd=0.
print('BASE',base,'GRAD',gr,flush=True)
rng=np.random.default_rng(1207);directions=[(f'coordinate_{j}',np.eye(10)[j],[.0025]) for j in range(10)]
directions += [(f'random_{j}',d/np.linalg.norm(d),[.02,.01,.005,.0025,.00125]) for j,d in enumerate(rng.normal(size=(3,10)))]
for name,d,steps in directions:
    for h in steps:
        m.g.vec.FV().NumPy()[:]=vec;plus=m.solve(p+h*d);m.g.vec.FV().NumPy()[:]=vec;minus=m.solve(p-h*d);totfd+=plus['solve_s']+minus['solve_s']
        row={'direction':name,'vector':d.tolist(),'step_mm':h}
        for k in gr:
            fd=(plus[k]-minus[k])/(2*h);ad=float(np.array(gr[k])@d);rem=abs(plus[k]-base[k]-h*ad)
            row[k]={'adjoint':ad,'central_difference':fd,'relative_error':abs(fd-ad)/max(abs(ad),1e-12),'taylor_remainder':rem,'plus':plus[k],'minus':minus[k]}
        rows.append(row)
    print(name,'relative',rows[-1]['J']['relative_error'],flush=True)
    (out/'taylor_progress.json').write_text(json.dumps(rows,indent=2))
m.g.vec.FV().NumPy()[:]=vec;m.solve(p);t0=m.tol;m.tol=1e-13;tight=m.solve(p);tightgr,tighttime=m.adjoints()
ret={'status':'completed','setup_s':m.setup_s,'base':base,'gradient':gr,'adjoint_timing_s':timing,'point_evaluator_relative_error':m.evaluator_error,'rows':rows,'total_fd_s':totfd,'tight_tolerance':{'tol':m.tol,'metrics':tight,'gradient':tightgr,'timing':tighttime},'wall_s':time.perf_counter()-ts,'settings':{'h':m.h,'order':m.order,'L':m.L,'n':24,'tol':t0,'thread_count':1}}
(out/'taylor_validation.json').write_text(json.dumps(ret,indent=2));print('DONE',ret['wall_s'],flush=True)
