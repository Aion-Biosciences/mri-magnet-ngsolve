import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
import argparse,time,json,math,traceback
from pathlib import Path
import numpy as np
import ngsolve as ng
from scipy.optimize import minimize
from shape_adjoint import ShapeEvaluator
from case_spec import read_case,layout
from telemetry import ROOT,utc,atomic_json,emit,status
from runtime_policy import resource_policy

def physical(x):return np.array([-x[0],-x[1],-x[2],x[2],x[1],x[0]])
def reduced(g):return np.array([g[5]-g[0],g[4]-g[1],g[3]-g[2]])
def save_physical(ev,d,rec):
    d.mkdir(exist_ok=False,parents=True);ev.mesh.ngmesh.Save(str(d/'mesh.vol'));ev.u.Save(str(d/'solution.sol'))
    J,m,B=ev.metrics();np.savez_compressed(d/'ROI.npz',B_T=B,weights=ev.weights,coordinates_mm=ev.coordinates_mm)
    rec.update(layout=layout(ev.config,np.rad2deg(ev.theta)),ndof=ev.fes.ndof,elements=ev.mesh.ne,mean_margin_T=m['mean_B_T']-.05,mean_feasible=m['mean_B_T']>=.05)
    atomic_json(d/'result.json',rec)
def initial():
    ev=ShapeEvaluator(epoch='initial');J,g,r=ev.evaluate(ev.base,'initial',True,True)
    # Algebraic cross-check uses the same consistent shape residual; no finite-difference solves.
    _,diag,_=ev.gradient(tangents=True);atomic_json(ROOT/'validation/adjoint_tangent_algebra.json',diag)
    if diag['adjoint_tangent_max_abs']>1e-9:raise RuntimeError('Adjoint/tangent mismatch')
    save_physical(ev,ROOT/'evaluations/initial',r);atomic_json(ROOT/'results/initial.json',r)
    emit('initial_complete',mean_mT=r['mean_B_T']*1000,weighted_RMS_ppm=r['weighted_RMS_ppm'],center_mT=r['center_Bmag_T']*1000)
class Rebase(Exception):pass
class PracticalStop(Exception):pass
def optimize():
    start=time.perf_counter();cfg=read_case();a=np.array(cfg['angles']['initial_deg_left_to_right']);x=np.deg2rad(a[[5,4,3]])
    prior=json.loads((ROOT/'results/initial.json').read_text());scale=1/prior['weighted_objective'];epoch=0;iteration=0;calls=0;history=[];best=None;stop=None;strict=False
    folder=ROOT/'evaluations/initial';ev=ShapeEvaluator(folder/'mesh.vol',folder/'solution.sol',physical(x),epoch)
    def evaluate(x):
        nonlocal calls,best
        k=np.asarray(x,dtype=float).tobytes()
        if k not in cache:
            if (ROOT/'STOP').exists():raise PracticalStop('USER_STOP')
            calls+=1;J,g,r=ev.evaluate(physical(x),f'e{epoch}_call{calls}',True)
            mg=reduced(r['timing_s']['mean_gradient_per_rad']);grad=reduced(g);r.update(pair_angles_rad=x.tolist(),mean_margin_T=r['mean_B_T']-.05,mean_feasible=r['mean_B_T']>=.05,objective_scale=scale)
            row=(J,grad,mg,r,ev.u.vec.FV().NumPy().copy());cache[k]=row
            if len(cache)>12:cache.pop(next(iter(cache)))
            if r['mean_feasible'] and (best is None or J<best['J']):
                best={'J':J,'pair_angles_rad':x.tolist(),'record':r,'gradient':grad.tolist(),'mean_gradient':mg.tolist()};ev.save_checkpoint('best',r);atomic_json(ROOT/'results/best_feasible.json',best)
        row=cache[k];ev.set_theta(physical(x));ev.u.vec.FV().NumPy()[:]=row[4];return row
    try:
        while iteration<80:
            cache={};base=x.copy();local_start=iteration
            def fun(x):
                J,g,mg,r,v=evaluate(x);return J*scale,g*scale
            def con(x):return evaluate(x)[3]['mean_B_T']/.05-1
            def jaccon(x):return evaluate(x)[2]/.05
            def cb(y):
                nonlocal x,iteration
                x=np.array(y);J,g,mg,r,v=evaluate(x);iteration+=1
                row=dict(iteration=iteration,calls=calls,epoch=epoch,utc=utc(),J=J,weighted_RMS_ppm=r['weighted_RMS_ppm'],residual_RMS_ppm=r['residual_RMS_ppm'],total_RMS_ppm=r['RMS_ppm'],mean_mT=r['mean_B_T']*1000,feasible=r['mean_feasible'],pair_angles_deg=np.rad2deg(x).tolist())
                history.append(row);atomic_json(ROOT/'results/history.json',history);atomic_json(ROOT/'checkpoints/last_accepted.json',row);emit('optimizer_iteration',**row)
                if iteration>=24 and len(history)>=13:
                    tail=history[-13:];feas=[z for z in tail if z['feasible']]
                    if len(feas)>=8 and abs(feas[0]['J']-min(z['J'] for z in feas))/feas[0]['J']<.001:raise PracticalStop('PRACTICAL_STAGNATION: <0.1% objective change over12 accepted iterations')
                if iteration>=80:raise PracticalStop('80 iteration safety limit, not strict convergence')
                if time.perf_counter()-start>3600:raise PracticalStop('3600s safety guard, not strict convergence')
                q=r['state']['mesh_quality']
                if q['max_angle_from_base_deg']>=1.75 or q['min_det']<.65 or q['max_relative_condition']>2.5:raise Rebase('local mesh range/quality')
            try:
                res=minimize(fun,x,jac=True,method='SLSQP',bounds=[(v-np.deg2rad(2),v+np.deg2rad(2)) for v in base],constraints=[dict(type='ineq',fun=con,jac=jaccon)],callback=cb,options=dict(ftol=1e-8,maxiter=80-iteration,disp=False))
                x=np.array(res.x);J,g,mg,r,v=evaluate(x)
                if np.max(abs(x-base))>=np.deg2rad(1.75):raise Rebase('artificial local angle box active')
                lag=g*scale
                if abs(r['mean_B_T']-.05)<1e-6:
                    cg=mg/.05;lm=max(0.,float(lag@cg/(cg@cg)));lag=lag-lm*cg
                else:lm=0.
                strict=bool(np.max(abs(lag))<=1e-6 and r['mean_feasible'])
                stop=dict(reason=str(res.message),SLSQP_success=bool(res.success),strict_KKT_passed=strict,scaled_Lagrangian_gradient_inf=float(np.max(abs(lag))),estimated_mean_multiplier=lm)
                break
            except Rebase as exc:
                if iteration==local_start:raise RuntimeError('Rebase without accepted progress')
                before=evaluate(x)[3];epoch+=1;del ev
                ev=ShapeEvaluator(base_angles=physical(x),epoch=epoch);_,_,rr=ev.evaluate(physical(x),f'rebase{epoch}',False,True)
                jump=rr['weighted_RMS_ppm']-before['weighted_RMS_ppm'];emit('remesh',epoch=epoch,delta_weighted_ppm=jump)
                if abs(jump)>max(10.,.01*before['weighted_RMS_ppm']):raise RuntimeError('Remesh discrepancy exceeds tolerance')
    except PracticalStop as exc:stop=dict(reason=str(exc),strict_KKT_passed=False)
    if best is None:raise RuntimeError('No completed feasible candidate found')
    atomic_json(ROOT/'results/selected_candidate.json',best)
    atomic_json(ROOT/'results/optimization_result.json',dict(utc=utc(),iterations=iteration,evaluations=calls,epochs=epoch+1,termination=stop,elapsed_s=time.perf_counter()-start,selected=best,initial_weighted_RMS_ppm=prior['weighted_RMS_ppm'],max_strength=1.,symmetry=True))
    emit('optimization_complete',iterations=iteration,weighted_RMS_ppm=best['record']['weighted_RMS_ppm'],mean_mT=best['record']['mean_B_T']*1000,termination=stop)
def validate(label):
    best=json.loads((ROOT/'results/selected_candidate.json').read_text());x=np.array(best['pair_angles_rad']);h=.5 if label=='fine' else .65;L=1920. if label=='outer' else 960.
    ev=ShapeEvaluator(base_angles=physical(x),epoch='validation_'+label,h_factor=h,L_mm=L);J,g,r=ev.evaluate(physical(x),'validation_'+label,False,True);save_physical(ev,ROOT/'evaluations'/('final_'+label),r)
    emit('validation_complete',label=label,mean_mT=r['mean_B_T']*1000,weighted_RMS_ppm=r['weighted_RMS_ppm'])
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('phase',choices=['initial','optimize','validate']);ap.add_argument('--label',default='cold');args=ap.parse_args();resource_policy()
    with ng.TaskManager():
        if args.phase=='initial':initial()
        elif args.phase=='optimize':optimize()
        else:validate(args.label)
