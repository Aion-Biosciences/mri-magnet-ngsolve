"""Common independent CPU validation of both completed optimizer endpoints."""
import argparse,json,sys,time,math
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
import manage

def main():
    p=argparse.ArgumentParser();p.add_argument('--gpu-run',required=True);p.add_argument('--cpu-run',required=True)
    args=p.parse_args();gpu=manage.checked_run(args.gpu_run);cpu=manage.checked_run(args.cpu_run)
    sys.path.insert(0,str(gpu/'code'))
    from gpu_search import prepare_field,worker
    from design3d import constraints,constraint_jac,valid,LO,HI
    template=manage.read(gpu/'config/geometry_template.json');spec=manage.read(gpu/'config/experiment.json')
    root=gpu/'independent_checks';root.mkdir(exist_ok=False)
    records={};status=gpu/'validation/endpoint_status.json'
    def projection(source,target,gm):
        x=np.asarray(source['angles10_rad']);unit=math.pi/180
        con=lambda q:np.r_[constraints(template,x+unit*q)-1e-5,source['mean_mT']+1000*gm@(unit*q)-target]
        cj=lambda q:np.vstack([constraint_jac(template,x+unit*q)*unit,1000*gm*unit])
        bounds=[(-1.,1.)]*9+[(max(-1.,(LO-x[-1])/unit),min(1.,(HI-x[-1])/unit))]
        r=minimize(lambda q:.5*q@q,np.zeros(10),jac=lambda q:q,method='SLSQP',bounds=bounds,
            constraints=[dict(type='ineq',fun=con,jac=cj)],options=dict(ftol=1e-12,maxiter=200))
        y=x+unit*r.x
        assert r.success and valid(template,y) and con(r.x).min()>-1e-7
        return y,dict(target_mean_mT=target,change_deg=r.x.tolist(),method='Original minimal angular margin projection; independent FEM acceptance required')
    for label,run in [('gpu_adjoint',gpu),('cpu_fd',cpu)]:
        result=manage.read(run/'end_to_end.json');assert result['complete']
        raw=result['selected'];x=np.asarray(raw['angles10_rad']);changes=[];start=time.monotonic()
        gm=np.asarray(manage.read(run/'results/last_gradient.json')['gradient_mean_T_per_rad'])
        if raw['mean_mT']<28.12:x,change=projection(raw,28.12,gm);changes.append(change)
        for attempt in range(3):
            checks={}
            for case,order,extent in [('cold',4,480.),('p5',5,480.),('outer',4,960.)]:
                folder=root/f'{label}_{case}_{attempt}'
                manage.write(status,dict(stage='independent_field',method=label,case=case,attempt=attempt,utc=manage.now(),folder=str(folder)))
                print(json.dumps(dict(method=label,case=case,attempt=attempt)),flush=True)
                prepare_field(folder,x,spec,template)
                req=manage.read(folder/'request.json');req.update(order=order,extent=extent,backend='cpu')
                manage.write(folder/'request.json',req)
                wall,peak=worker(folder,'field',spec)
                row=manage.read(folder/'fit_result.json');row.update(wall_s=wall,peak_RSS_bytes=peak)
                checks[case]=row
            manage.write(root/f'{label}_attempt_{attempt}.json',checks)
            if all(c['nonlinear_residual']<1e-12 and c['mean_mT']>=28 and c['minimum_gap_mm']>=.5-1e-8 and c['geometry_guard']['outer_remaining_thickness_mm']>=3-1e-12 for c in checks.values()):break
            source=checks['cold'];target=source['mean_mT']+28.12-min(c['mean_mT'] for c in checks.values())
            x,change=projection(source,target,gm);changes.append(change)
        else:raise RuntimeError('Independent physical constraints failed; no result accepted')
        assert checks['cold']['J']<=manage.read(run/'baseline/fit_result.json')['J']
        records[label]=dict(complete=True,raw=raw,adopted=checks['cold'],checks=checks,margin_restoration=changes,
            validation_wall_s=time.monotonic()-start,optimization_wall_s=result['full_optimization_wall_s'],
            total_with_independent_CPU_validation_s=result['full_optimization_wall_s']+time.monotonic()-start)
        manage.write(root/'results.json',records)
    manage.write(status,dict(stage='complete',utc=manage.now()))
    print(json.dumps({k:{f:r[f] for f in ('optimization_wall_s','validation_wall_s','total_with_independent_CPU_validation_s')} for k,r in records.items()}),flush=True)

if __name__=='__main__':main()
