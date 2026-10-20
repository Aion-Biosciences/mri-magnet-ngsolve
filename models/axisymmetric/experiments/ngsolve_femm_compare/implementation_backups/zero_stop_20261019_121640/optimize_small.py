"""Bounded six-step experiment, not a global optimization or FEMM replacement."""
import json,time
import numpy as np
from scipy.optimize import minimize,LinearConstraint
from shape_adjoint import Model
import axisym as a

DEST=a.BASE/'adjoint';DEST.mkdir(exist_ok=True)
validation=json.loads((DEST/'taylor_validation.json').read_text())
assert max(row['J']['relative_error'] for row in validation['rows'])<1e-3

def run(method,maxiter=6):
    start=time.perf_counter();m=Model();history=[];calls=[];cache={};gradcalls=[]
    def evaluate(p):
        key=tuple(p)
        if cache.get('key')!=key:
            met=m.solve(p);cache.clear();cache.update(key=key,metrics=met.copy(),vec=m.g.vec.FV().NumPy().copy());calls.append({'p_mm':list(map(float,p)),**met})
        return cache['metrics']
    def jac(p):
        evaluate(p)
        if 'gradient' in cache:return cache['gradient']
        ts=time.perf_counter();state=cache.copy();basevec=cache['vec'].copy()
        if method=='adjoint':
            gr,tm=m.adjoints();g=np.array(gr['J'])
        else:
            g=[];eps=.0025
            for j in range(10):
                step=np.eye(10)[j]*eps;m.g.vec.FV().NumPy()[:]=basevec;plus=m.solve(p+step);m.g.vec.FV().NumPy()[:]=basevec;minus=m.solve(p-step);g.append((plus['J']-minus['J'])/(2*eps))
                calls.extend([{'p_mm':list(p+step),'fd':True,**plus},{'p_mm':list(p-step),'fd':True,**minus}])
            m.g.vec.FV().NumPy()[:]=basevec;m.solve(p);g=np.array(g);tm={'central_step_mm':eps}
        cache.update(state);cache['gradient']=g;gradcalls.append({'time_s':time.perf_counter()-ts,'p_mm':list(p),'gradient':g.tolist(),'details':tm});return g
    def gjac(p):
        evaluate(p)
        if 'ggradient' not in cache:cache['ggradient']=np.array(m.adjoints()[0]['gradient_T_m'])
        return -cache['ggradient']
    def callback(p):
        met=evaluate(p);history.append({'p_mm':list(map(float,p)),**met});print(method,'ITER',len(history),'P',met['rms_ppm'],flush=True)
        (DEST/f'optimization_{method}_progress.json').write_text(json.dumps({'history':history,'calls':calls,'gradient_calls':gradcalls},indent=2))
    result=minimize(lambda p:evaluate(p)['J'],np.zeros(10),jac=jac,method='SLSQP',bounds=[(-1.,1.)]*10,constraints=[LinearConstraint(m.M49,-5,np.inf),{'type':'ineq','fun':lambda p:1e-10-evaluate(p)['gradient_T_m'],'jac':gjac}],callback=callback,options={'maxiter':maxiter,'ftol':1e-9,'disp':False})
    final=evaluate(result.x)
    out={'method':method,'p_mm':result.x.tolist(),'final':final,'history':history,'calls':calls,'gradient_calls':gradcalls,'optimizer_success':bool(result.success),'message':str(result.message),'wall_s':time.perf_counter()-start,'setup_s':m.setup_s,'settings':{'h':m.h,'order':m.order,'L_m':m.L,'n':24,'tol':m.tol,'maxiter':maxiter,'trust_box_mm':[-1,1],'physical_constraints':'5+M49*p >=0; gradient<=1e-10 T/m; no slope penalty or field lower bound'},'limitation':'The +/-1 mm box limits this small experiment; it is not an added physical constraint. No claim of global optimality. Zero-thickness topology changes remain unsupported.'}
    (DEST/f'optimization_{method}.json').write_text(json.dumps(out,indent=2));print('DONE',method,out['wall_s'],final,flush=True);return out

if __name__=='__main__':
    import sys
    run(sys.argv[1] if len(sys.argv)>1 else 'adjoint')
