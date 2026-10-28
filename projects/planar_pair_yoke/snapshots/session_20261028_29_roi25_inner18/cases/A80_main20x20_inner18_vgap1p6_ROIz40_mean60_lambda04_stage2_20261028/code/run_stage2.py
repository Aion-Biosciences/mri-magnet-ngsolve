import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
import argparse,time,json,math,traceback
from pathlib import Path
import numpy as np
import ngsolve as ng
from scipy.optimize import minimize
from shape_adjoint import ShapeEvaluator
from case_spec import read_case,layout,gap_records,physical as _physical,reduced as _reduced
from telemetry import ROOT,utc,atomic_json,emit,status
from runtime_policy import resource_policy

CFG=read_case()
def physical(x):return np.array(_physical(x,CFG))
def reduced(g):return np.array(_reduced(g,CFG))
def gaps(x):return np.array([r['distance_mm']-.5 for r in gap_records(CFG,np.rad2deg(physical(x)))])
def gap_jac(x):
    h=1e-6;cols=[]
    for i in range(len(x)):
        d=np.zeros(len(x));d[i]=h;cols.append((gaps(x+d)-gaps(x-d))/(2*h))
    return np.column_stack(cols)
def save_physical(ev,d,rec):
    d.mkdir(exist_ok=False,parents=True);ev.mesh.ngmesh.Save(str(d/'mesh.vol'));ev.u.Save(str(d/'solution.sol'))
    J,m,B=ev.metrics();np.savez_compressed(d/'ROI.npz',B_T=B,weights=ev.weights,coordinates_mm=ev.coordinates_mm)
    rec.update(layout=layout(ev.config,np.rad2deg(ev.theta)),ndof=ev.fes.ndof,elements=ev.mesh.ne,mean_margin_T=m['mean_B_T']-.06,mean_feasible=m['mean_B_T']>=.06)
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
    start=time.perf_counter();cfg=read_case();a=np.array(cfg['angles']['initial_deg_left_to_right']);x=np.deg2rad(a[[p['right_index_0based'] for p in cfg['symmetry']['pairs']]])
    original_initial=json.loads((ROOT/'results/initial.json').read_text());prior=original_initial
    resume_path=ROOT/'results/resume_seed.json';start_epoch=0;folder=ROOT/'evaluations/initial'
    if resume_path.exists():
        seed=json.loads(resume_path.read_text());x=np.array(seed['pair_angles_rad']);prior=seed['record'];start_epoch=3;folder=ROOT/'evaluations/resume_seed'
    scale=1/original_initial['weighted_objective'];epoch=start_epoch;iteration=0;calls=0;history=[];best=None;stop=None;strict=False
    ev=ShapeEvaluator(folder/'mesh.vol',folder/'solution.sol',physical(x),epoch)
    def evaluate(x):
        nonlocal calls,best
        k=np.asarray(x,dtype=float).tobytes()
        if k not in cache:
            if (ROOT/'STOP').exists():raise PracticalStop('USER_STOP')
            calls+=1;J,g,r=ev.evaluate(physical(x),f'e{epoch}_call{calls}',True)
            mg=reduced(r['timing_s']['mean_gradient_per_rad']);grad=reduced(g);r.update(pair_angles_rad=x.tolist(),mean_margin_T=r['mean_B_T']-.06,mean_feasible=r['mean_B_T']>=.06,objective_scale=scale)
            row=(J,grad,mg,r,ev.u.vec.FV().NumPy().copy());cache[k]=row
            if len(cache)>12:cache.pop(next(iter(cache)))
            if r['mean_feasible'] and (best is None or J<best['J']):
                best={'J':J,'pair_angles_rad':x.tolist(),'record':r,'gradient':grad.tolist(),'mean_gradient':mg.tolist()};ev.save_checkpoint('best',r);atomic_json(ROOT/'results/best_feasible.json',best)
        row=cache[k]
        if best is None and row[3]['mean_feasible']:
            best={'J':row[0],'pair_angles_rad':x.tolist(),'record':row[3],'gradient':row[1].tolist(),'mean_gradient':row[2].tolist()};atomic_json(ROOT/'results/best_feasible.json',best)
        ev.set_theta(physical(x));ev.u.vec.FV().NumPy()[:]=row[4];return row
    try:
        while iteration<80:
            cache={};base=x.copy();local_start=iteration
            if epoch==start_epoch:
                rec=dict(prior);rec.update(pair_angles_rad=x.tolist(),mean_margin_T=rec['mean_B_T']-.06,mean_feasible=rec['mean_B_T']>=.06,objective_scale=scale)
                cache[x.tobytes()]=(rec['weighted_objective'],reduced(rec['gradient_per_rad']),reduced(rec['timing_s']['mean_gradient_per_rad']),rec,ev.u.vec.FV().NumPy().copy())
            def extension(y):
                # Local Taylor extension outside geometry domain only; not a FEM field.
                key=min(cache,key=lambda k:np.linalg.norm(np.frombuffer(k,dtype=float)-y));row=cache[key];dx=y-np.frombuffer(key,dtype=float)
                return row,dx

            def fun(x):
                gg=gaps(x)
                if min(gg)<-1e-8:
                    bad=np.minimum(gg,0);row,dx=extension(x);return (row[0]+row[1]@dx)*scale+100.*float(bad@bad),row[1]*scale+200.*gap_jac(x).T@bad
                J,g,mg,r,v=evaluate(x);return J*scale,g*scale
            def con(x):
                if min(gaps(x))<-1e-8:
                    row,dx=extension(x);return (row[3]['mean_B_T']+row[2]@dx)/.06-1
                return evaluate(x)[3]['mean_B_T']/.06-1
            def jaccon(x):
                if min(gaps(x))<-1e-8:return extension(x)[0][2]/.06
                return evaluate(x)[2]/.06
            def cb(y):
                nonlocal x,iteration
                if min(gaps(y))<-1e-8:
                    emit('geometric_trial_rejected',minimum_gap_mm=float(min(gaps(y))+.5),FEM_evaluated=False);return
                x=np.array(y);J,g,mg,r,v=evaluate(x);iteration+=1
                row=dict(iteration=iteration,calls=calls,epoch=epoch,utc=utc(),J=J,weighted_RMS_ppm=r['weighted_RMS_ppm'],residual_RMS_ppm=r['residual_RMS_ppm'],total_RMS_ppm=r['RMS_ppm'],mean_mT=r['mean_B_T']*1000,feasible=r['mean_feasible'],pair_angles_deg=np.rad2deg(x).tolist())
                history.append(row);atomic_json(ROOT/'results/history.json',history);atomic_json(ROOT/'checkpoints/last_accepted.json',row);emit('optimizer_iteration',**row)
                if iteration>=24 and len(history)>=13:
                    tail=history[-13:];feas=[z for z in tail if z['feasible']]
                    if len(feas)>=8 and abs(feas[0]['J']-min(z['J'] for z in feas))/feas[0]['J']<.001:raise PracticalStop('PRACTICAL_STAGNATION: <0.1% objective change over12 accepted iterations')
                if iteration>=80:raise PracticalStop('80 iteration safety limit, not strict convergence')
                if time.perf_counter()-start>3600:raise PracticalStop('3600s safety guard, not strict convergence')
                q=r['state']['mesh_quality']
                # Do not abort SLSQP in its major-iteration callback. Finish local merit/line-search steps first.
            try:
                radius=np.deg2rad(2)
                res=minimize(fun,x,jac=True,method='SLSQP',bounds=[(v-radius,v+radius) for v in base],constraints=[dict(type='ineq',fun=con,jac=jaccon),dict(type='ineq',fun=gaps,jac=gap_jac)],callback=cb,options=dict(ftol=1e-8,maxiter=80-iteration,disp=False))
                if min(gaps(res.x))<-1e-8:
                    stop=dict(reason='SLSQP ended at inadmissible trial; retained only completed feasible FEM points',strict_KKT_passed=False,SLSQP_message=str(res.message));break
                x=np.array(res.x);J,g,mg,r,v=evaluate(x)
                if np.max(abs(x-base))>=np.deg2rad(1.75) or r['state']['mesh_quality']['min_det']<.65 or r['state']['mesh_quality']['max_relative_condition']>2.5:raise Rebase('completed local solve reached mesh range/quality')
                from scipy.optimize import nnls
                lag=g*scale;columns=[];active=[]
                if abs(r['mean_B_T']-.06)<1e-6:columns.append(mg/.06);active.append('mean')
                gg=gaps(x);gj=gap_jac(x)
                for i,vv in enumerate(gg):
                    if vv<1e-5:columns.append(gj[i]);active.append('gap_'+str(i))
                multipliers=[]
                if columns:
                    A=np.column_stack(columns);multipliers=nnls(A,lag)[0];lag=lag-A@multipliers
                strict=bool(np.max(abs(lag))<=1e-6 and r['mean_feasible'] and min(gg)>=-1e-8)
                stop=dict(reason=str(res.message),SLSQP_success=bool(res.success),strict_KKT_passed=strict,scaled_Lagrangian_gradient_inf=float(np.max(abs(lag))),active_constraints=active,multipliers=list(multipliers))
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
    atomic_json(ROOT/'results/optimization_result.json',dict(utc=utc(),iterations=iteration,evaluations=calls,epochs=epoch+1,termination=stop,elapsed_s=time.perf_counter()-start,selected=best,initial_weighted_RMS_ppm=original_initial['weighted_RMS_ppm'],continuation_seed_weighted_RMS_ppm=prior['weighted_RMS_ppm'],continuation_from_saved_best=resume_path.exists(),max_strength=1.,symmetry=True))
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
