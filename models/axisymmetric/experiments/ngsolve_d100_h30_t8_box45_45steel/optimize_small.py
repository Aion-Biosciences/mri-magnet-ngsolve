"""Bounded experiment with fatal invalid-shape handling and isolated run output."""
import json,time,uuid
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from shape_adjoint import Model,face_map
from shape_safety import inspect_shape,ShapeSafetyError
from optimization_run import RunRecorder,write_json
import axisym as a

DEST=a.BASE/'adjoint'

def run(method,maxiter=6,*,initial_p=None,output_dir=None,model_factory=Model,optimizer=minimize,trust_box=(-1.,1.),validation_path=None,radius_mm=40.,H_mm=25.,initial_thickness_mm=5.):
    if method not in ['adjoint','fd']:raise ValueError('method must be adjoint or fd')
    start=time.perf_counter();u,M=face_map();initial=np.zeros(10) if initial_p is None else np.asarray(initial_p,float)
    directory=Path(output_dir) if output_dir is not None else DEST/'runs'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')+'_'+method+'_'+uuid.uuid4().hex[:8])
    record=RunRecorder(directory,u,M,method,radius_mm=radius_mm,H_mm=H_mm,initial_thickness_mm=initial_thickness_mm);history=[];calls=[];cache={};gradcalls=[]
    try:
        record.prepare(initial,'initial_pre_mesh')
        limits=np.asarray(trust_box,float)
        if limits.shape!=(2,) or not np.isfinite(limits).all() or limits[0]>=limits[1]:raise ValueError('Invalid experimental coefficient box')
        if np.any(initial<limits[0]) or np.any(initial>limits[1]):raise ValueError('Initial point outside experimental coefficient box; silent clipping is not allowed')
        validation=json.loads((Path(validation_path) if validation_path is not None else DEST/'taylor_validation.json').read_text())
        assert max(row['J']['relative_error'] for row in validation['rows'])<1e-3
        m=model_factory()
        if hasattr(m,'radius_mm') and (m.radius_mm!=radius_mm or m.H_mm!=H_mm or getattr(m,'initial_thickness_mm',initial_thickness_mm)!=initial_thickness_mm):raise ValueError('Model and run geometry differ')

        def forward(p,phase,initial_vec=None):
            record.prepare(p,phase)
            try:
                if hasattr(m,'det_basis'):
                    safety=inspect_shape(p,m.M49,m.u49,m.det_basis,R=radius_mm,H=H_mm,back_z_mm=-initial_thickness_mm)
                    if safety['action']!='solve':raise ShapeSafetyError(safety)
                if initial_vec is not None:m.g.vec.FV().NumPy()[:]=initial_vec
                met=m.solve(p);record.valid(met);calls.append({'p_mm':list(map(float,p)),'phase':phase,'elapsed_s':time.perf_counter()-start,**met});return met
            except Exception as error:record.fail(error);raise

        def evaluate(p,phase='objective'):
            record.prepare(p,phase);key=tuple(p)
            if cache.get('key')!=key:
                met=forward(p,phase);cache.clear();cache.update(key=key,metrics=met.copy(),vec=m.g.vec.FV().NumPy().copy())
            return cache['metrics']

        def jac(p):
            evaluate(p,'objective_jacobian')
            if 'gradient' in cache:return cache['gradient']
            ts=time.perf_counter();state=cache.copy();basevec=cache['vec'].copy()
            if method=='adjoint':
                if 'all_adjoints' not in cache:cache['all_adjoints']=m.adjoints()
                gr,tm=cache['all_adjoints'];g=np.array(gr['J'])
            else:
                g=[];eps=.0025
                for j in range(10):
                    step=np.eye(10)[j]*eps
                    plus=forward(p+step,f'fd_plus_{j}',basevec);minus=forward(p-step,f'fd_minus_{j}',basevec)
                    g.append((plus['J']-minus['J'])/(2*eps))
                forward(p,'fd_restore',basevec);g=np.array(g);tm={'central_step_mm':eps}
            record.raise_if_failed();cache.update(state);cache['gradient']=g;gradcalls.append({'time_s':time.perf_counter()-ts,'p_mm':list(p),'gradient':g.tolist(),'details':tm});return g

        def gjac(p):
            evaluate(p,'gradient_constraint_jacobian')
            if 'ggradient' not in cache:
                if 'all_adjoints' not in cache:cache['all_adjoints']=m.adjoints()
                cache['ggradient']=np.array(cache['all_adjoints'][0]['gradient_T_m'])
            return -cache['ggradient']

        def thickness(p):record.prepare(p,'thickness_constraint');return initial_thickness_mm+M@p
        def thickness_jac(p):record.prepare(p,'thickness_constraint_jacobian');return M

        def callback(p):
            met=evaluate(p,'iteration_callback');history.append({'p_mm':list(map(float,p)),'elapsed_s':time.perf_counter()-start,**met});print(method,'ITER',len(history),'P',met['rms_ppm'],flush=True)
            write_json(directory/'progress.json',{'history':history,'calls':calls,'gradient_calls':gradcalls})

        result=optimizer(lambda p:evaluate(p)['J'],initial,jac=jac,method='SLSQP',bounds=[tuple(trust_box)]*10,constraints=[{'type':'ineq','fun':thickness,'jac':thickness_jac},{'type':'ineq','fun':lambda p:1e-10-evaluate(p,'gradient_constraint')['gradient_T_m'],'jac':gjac}],callback=callback,options={'maxiter':maxiter,'ftol':1e-9,'disp':False})
        # A caught callback error cannot be converted to an optimizer success.
        record.raise_if_failed();final=evaluate(result.x,'final')
        out={'method':method,'run_directory':str(directory),'p_mm':result.x.tolist(),'final':final,'history':history,'calls':calls,'gradient_calls':gradcalls,'optimizer_success':bool(result.success),'message':str(result.message),'wall_s':time.perf_counter()-start,'setup_s':m.setup_s,'settings':{'h':m.h,'order':m.order,'L_m':m.L,'n':24,'tol':m.tol,'maxiter':maxiter,'trust_box_mm':[-1,1],'physical_constraints':f'{initial_thickness_mm:g}+M49*p >=0; gradient<=1e-10 T/m; no slope penalty or field lower bound','zero_thickness_policy':'Fatal whole-run failure, including finite-difference and constraint evaluations; roundoff rule stored per candidate.'},'limitation':'The +/-1 mm box limits this experiment, not the physical thickness constraint. Historical comparison artifacts are never overwritten.'}
        out['settings'].update(trust_box_mm=list(trust_box),n=getattr(m,'n',24),validation_path=str(validation_path or DEST/'taylor_validation.json'),steel_material=getattr(getattr(m,'steel_law',None),'metadata',None))
        out['settings'].update(diameter_mm=2*radius_mm,H_mm=H_mm,initial_thickness_mm=initial_thickness_mm,back_z_mm=-initial_thickness_mm,initial_p_mm=initial.tolist())
        out['limitation']='The recorded coefficient box is an experimental search limit, not the physical thickness constraint. Material uncertainty is separate from numerical error.'
        record.finish(out);print('DONE',method,out['wall_s'],final,flush=True);return out
    except Exception as error:
        record.fail(error);write_json(directory/'progress.json',{'history':history,'calls':calls,'gradient_calls':gradcalls});raise

if __name__=='__main__':
    import sys
    try:run(sys.argv[1] if len(sys.argv)>1 else 'adjoint')
    except Exception as error:
        print('OPTIMIZATION FAILED:',error,'saved at',getattr(error,'run_directory','initialization'),file=sys.stderr)
        raise
