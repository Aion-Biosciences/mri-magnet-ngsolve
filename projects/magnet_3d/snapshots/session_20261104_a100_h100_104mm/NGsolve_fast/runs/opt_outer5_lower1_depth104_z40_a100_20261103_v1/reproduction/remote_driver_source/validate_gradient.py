"""Changed ROI: state derivative and one all30 mixed Taylor direction; geometry derivatives unchanged."""
import argparse, copy, gc, hashlib, json, sys, traceback, types
from pathlib import Path
import numpy as np
import ngsolve as ng

p=argparse.ArgumentParser();p.add_argument('--name',required=True);args=p.parse_args()
R=Path(__file__).resolve().parents[1]/'runs'/args.name;sys.path.insert(0,str(R/'code'))
from accelerated_solver import Events,solve,LinearBackend
from adjoint import Observation,GeometryMotion,residual_shape
from adjoint_runtime import gradient
from forward3d import form,field,dump,utc
from material_inverse import InverseSteel
from roi_objective import analyze
from setup_runtime import TangentSetup
from design3d import build,valid

ng.SetNumThreads(8)
root=R/'validation/segmented_gradient_validation.json'
assert not root.exists()
(R/'validation/stage_gradient.begin').write_text(utc())
report=dict(passed=False)
try:
    cfg=json.loads((R/'baseline/config/case3d.json').read_text())
    mesh=ng.Mesh(str(R/'baseline/results/field/mesh.vol'));fes=ng.H1(mesh,order=4,dirichlet='outer')
    phi=ng.GridFunction(fes);phi.Load(str(R/'baseline/results/field/potential.sol'))
    samples=dict(np.load(R/'baseline/results/field/ROI.npz'))
    free=np.asarray(fes.FreeDofs(),bool);inv=InverseSteel()
    def emit(stage,**kw):print(json.dumps(dict(stage=stage,**kw)),flush=True)
    with ng.TaskManager():
        obs=Observation(mesh,fes,cfg,mapped_points=samples)
        values,rhs,B=obs.values_rhs(phi)
        native=np.asarray(field(mesh,phi,cfg,inv)(obs.mps)).reshape(-1,3)
        obs_error=float(np.linalg.norm(B-native)/np.linalg.norm(native));assert obs_error<1e-12
        direction=ng.GridFunction(fes);direction.Set(ng.x*ng.z+ng.y**2)
        d=direction.vec.FV().NumPy();db=(obs.E@d).reshape(-1,3)
        scale=np.linalg.norm(B)/np.linalg.norm(db);d*=scale;db*=scale
        state_checks=[]
        for eps in (1e-4,1e-5):
            plus=analyze(B+eps*db,obs.weights,obs.points,cfg['objective'])
            minus=analyze(B-eps*db,obs.weights,obs.points,cfg['objective'])
            for key,metric,factor in [('J','J',1.),('mean_T','mean_mT',.001)]:
                fd=(plus[metric]-minus[metric])*factor/(2*eps);exact=float(rhs[key].FV().NumPy()@d)
                state_checks.append(dict(key=key,step=eps,relative_error=abs(fd-exact)/max(abs(exact),1e-15)))
        assert max(q['relative_error'] for q in state_checks if q['step']==1e-5)<1e-6
        emit('volume_observation_passed',relative_field_error=obs_error)
        setup=TangentSetup(mesh,fes,cfg,inv,kind='gpu-assembly');linear=LinearBackend('gpu')
        context=dict(mesh=mesh,fes=fes,cfg=cfg,phi=phi,setup=setup,linear=linear,inv=inv,converged=True,
            cfg_snapshot=json.dumps(cfg,sort_keys=True,separators=(',',':'),allow_nan=False),
            phi_sha256=hashlib.sha256(phi.vec.FV().NumPy().tobytes()).hexdigest())
        g=gradient(mesh,fes,cfg,phi,backend='gpu',setup_backend='gpu-assembly',mapped_points=samples,
                   shared_context=context,emit=emit)
        dump(R/'validation/initial_gradient.json',g)
        cpu=form(mesh,fes,cfg,inv);cpu.AssembleLinearization(phi.vec)
        rng=np.random.default_rng(1933);action_errors=[]
        for _ in range(2):
            v=phi.vec.CreateVector();v.FV().NumPy()[:]=rng.normal(size=fes.ndof);v.FV().NumPy()[~free]=0
            a=v.CreateVector();b=v.CreateVector();a.data=cpu.mat*v;b.data=setup.storage.mat*v
            error=float(np.linalg.norm((a.FV().NumPy()-b.FV().NumPy())[free])/np.linalg.norm(a.FV().NumPy()[free]))
            action_errors.append(error);assert error<1e-12
        del cpu,context,setup,linear;gc.collect()
        motion=GeometryMotion(mesh,cfg,obs.elements);x=np.array(cfg['angles_rad'])
        # Independently expose physical front/back directions on the same mesh.
        # Residual equality implies equality after contraction with either adjoint.
        import design3d_full32 as physical
        from design3d import expand
        full_motion=copy.copy(motion);full_motion.x=expand(x)
        full_motion.cfg=physical.build(motion.template,full_motion.x)
        def physical_displacement(self,name,xyz,direction=None,target=None):
            if name=='steel':return physical.slit_steel_displacement(self.x,xyz,direction=direction,target=target)
            return GeometryMotion.solid_displacement(self,name,xyz,direction=direction,target=target)
        full_motion.solid_displacement=types.MethodType(physical_displacement,full_motion)
        sum_checks=[]
        for reduced,physical_indices in ((27,(27,31)),(28,(28,30)),(29,(29,))):
            d=np.eye(30)[reduced];vs=motion.make(direction=d)
            shared=residual_shape(mesh,fes,cfg,inv,phi,vs,motion.dbr(d)).FV().NumPy().copy()
            pieces=[]
            for jfull in physical_indices:
                df=np.eye(32)[jfull];vf=full_motion.make(direction=df)
                pieces.append(residual_shape(mesh,fes,full_motion.cfg,inv,phi,vf,full_motion.dbr(df)).FV().NumPy().copy())
            error=float(np.linalg.norm((shared-np.sum(pieces,axis=0))[free])/np.linalg.norm(shared[free]))
            sum_checks.append(dict(reduced=reduced,physical_indices=physical_indices,relative_error=error))
            assert error<1e-12,sum_checks[-1]
            emit('shared_outer_residual_sum_passed',**sum_checks[-1])
        residual_checks=[]
        for j in (0,27,28,29):
            d=np.eye(30)[j];V=motion.make(direction=d)
            exact=residual_shape(mesh,fes,cfg,inv,phi,V,motion.dbr(d)).FV().NumPy().copy()
            eps=1e-5;rr=[]
            if valid(motion.template,x-eps*d) and valid(motion.template,x+eps*d):
                steps=(-eps,eps);scheme='centered_second_order'
            else:
                side=next((q for q in (1.,-1.) if valid(motion.template,x+q*eps*d) and valid(motion.template,x+2*q*eps*d)),None)
                assert side is not None, 'No feasible one-sided second-order derivative stencil'
                steps=(0.,side*eps,2*side*eps);scheme='feasible_one_sided_second_order'
            for step in steps:
                deform=ng.GridFunction(motion.vector);deform.vec.data=step*V.vec
                target=build(motion.template,x+step*d)
                mesh.SetDeformation(deform)
                try:
                    r=phi.vec.CreateVector();form(mesh,fes,target,inv).Apply(phi.vec,r);rr.append(r.FV().NumPy().copy())
                finally:mesh.UnsetDeformation()
            fd=(rr[1]-rr[0])/(2*eps) if len(steps)==2 else (-3*rr[0]+4*rr[1]-rr[2])/(2*steps[1])
            error=float(np.linalg.norm((fd-exact)[free])/np.linalg.norm(exact[free]))
            residual_checks.append(dict(variable=j,step=eps,relative_error=error,scheme=scheme,feasible_steps=list(steps)))
            assert error<1e-5, residual_checks[-1]
            emit('shape_residual_derivative_passed',variable=j,relative_error=error)
        # Moved low/mid/high small magnets and unchanged/main geometry above;
        # one mixed28 direction below covers all moved rotation centers.
        grad=np.asarray(g['gradients_per_radian']['J'])
        mixed=np.random.default_rng(3280).normal(size=30);mixed/=np.linalg.norm(mixed)
        if abs(grad@mixed)<1e-7:mixed=grad/np.linalg.norm(grad)
        # The new slit CAD and steel interface motion affect all three outer angles.
        # Repeat each independent outer direction with a factor-four step ratio;
        # retain the original >8 Taylor remainder ratio and <3% derivative gates.
        directions=[np.eye(30)[27],np.eye(30)[28],np.eye(30)[29],mixed];checks=[]
        centers=np.asarray([np.mean([motion.coords[v.nr] for v in el.vertices],axis=0) for el in mesh.Elements(ng.VOL)])
        for k,d in enumerate(directions):
            if not valid(motion.template,x+2e-4*d):d=-d
            hmax=2e-4
            for attempt in range(13):
                if valid(motion.template,x+hmax*d):break
                hmax*=.5
            assert valid(motion.template,x+hmax*d)
            emit('Taylor_direction_selected',maximum_step=hmax)
            for h in (hmax,hmax/4):
                assert valid(motion.template,x+h*d)
                target_cfg=build(motion.template,x+h*d);deform=motion.make(target=x+h*d)
                mp=mesh(*centers.T);G=np.asarray(ng.grad(deform)(mp)).reshape(-1,3,3)
                determinant=float(np.linalg.det(G+np.eye(3)).min());assert determinant>.5
                sub=Events(R/'results'/f'taylor_{k}_{h:.8f}')
                mesh.SetDeformation(deform)
                try:
                    state,result=solve(mesh,fes,target_cfg,backend='gpu',setup_backend='stock',initial=phi.vec,
                                       events=sub,save=False,reuse_residual=False)
                    paired=(obs.E@state.vec.FV().NumPy()).reshape(-1,3)
                    actual=np.asarray(field(mesh,state,target_cfg,inv)(obs.mps)).reshape(-1,3)
                    assert np.linalg.norm(paired-actual)/np.linalg.norm(actual)<1e-12
                    metrics=analyze(paired,obs.weights,obs.points,cfg['objective'])
                    row=dict(direction=d.tolist(),direction_index=k,step=h,min_jacobian=determinant,
                             nonlinear_residual=result['nonlinear_relative_residual'],objectives={})
                    for key,value in [('J',metrics['J']),('mean_T',metrics['mean_mT']*.001)]:
                        derivative=float(np.asarray(g['gradients_per_radian'][key])@d)
                        remainder=value-values[key]-h*derivative
                        row['objectives'][key]=dict(value=value,derivative=derivative,remainder=remainder,
                            relative_derivative_error=abs(remainder/h)/max(abs(derivative),1e-15))
                    checks.append(row);dump(R/'validation/Taylor_checks.json',checks)
                finally:mesh.UnsetDeformation();sub.close()
        for k in range(len(directions)):
            group=checks[2*k:2*k+2]
            for key in ('J','mean_T'):
                errors=[abs(q['objectives'][key]['remainder']) for q in group]
                assert errors[0]/errors[-1]>8,(k,key,errors)
                assert group[-1]['objectives'][key]['relative_derivative_error']<.03
        report=dict(passed=True,utc=utc(),observation_field_relative_error=obs_error,
                    state_derivative_checks=state_checks,GPU_CPU_tangent_action_errors=action_errors,
                    shared_outer_physical_residual_sum_checks=sum_checks,
                    shape_residual_checks=residual_checks,Taylor_checks=checks,
                    nonlinear_perturbation_solves=len(checks),precision_relaxed=False,
                    scope='Depth104 lower1 ROI40;30 variables; independent outer endpair/nearpair/center and mixed Taylor directions; four residual derivatives; original precision preserved.')
        dump(root,report)
        dump(R/'validation/initial_gradient_validation.json',report)
        (R/'validation/stage_gradient.end').write_text(utc())
        print(json.dumps(dict(stage='all_new_gradient_checks_passed',variables=30,residual_variables_checked=len(residual_checks),Taylor_solves=len(checks))),flush=True)
except BaseException:
    report.update(error=traceback.format_exc());dump(root,report);raise
