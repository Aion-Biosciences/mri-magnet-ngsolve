"""Two CPU adjoints of the exact sampled objective, with ALE shape derivatives.

Angles and derivatives use radians. The fixed 40000 physical ROI points do not
move. H1 mesh motion is zero on every element containing an ROI sample. Only
the air mesh is harmonically extended; solid boundary motion follows design3d.
This module never differentiates the iterations or remeshing algorithm.
"""
import argparse, copy, json, time
import numpy as np
import scipy.sparse as sp
import ngsolve as ng
from accelerated_solver import ROOT, Events, load_case, LinearBackend, solve
from forward3d import form, field, evaluate, rings, dump
from material_inverse import InverseSteel, MU0
from roi_objective import analyze, roi_points, values_and_derivative
from design3d import build, valid, yoke_polygon, yoke_vertex_derivative, connection_tetrahedra


class Observation:
    """Exact FE gradient evaluation, in the same local basis as NGSolve."""
    def __init__(self, mesh, fes, cfg, mapped_points=None):
        self.cfg = cfg
        self.points, self.weights = roi_points(cfg)
        self.weights = self.weights / self.weights.sum()
        xyz = self.points * .001
        self.mps = mesh(xyz[:, 0], xyz[:, 1], xyz[:, 2])
        if mapped_points is not None:
            # Point location may select a neighbouring element after .vol reload.
            # Preserve the actual forward sampler, while retaining this mesh pointer.
            np.testing.assert_array_equal(mapped_points['points_mm'], self.points)
            for key in ('x','y','z','nr','VorB','facetnr','eb'):
                self.mps[key] = mapped_points['mapped_'+key]
            physical = np.asarray(ng.CF((ng.x,ng.y,ng.z))(self.mps)).reshape(-1,3)
            np.testing.assert_allclose(physical,xyz,rtol=0,atol=1e-12)
        self.elements = np.unique(self.mps['nr'])
        mats = mesh.GetMaterials()
        jac = np.asarray(ng.specialcf.JacobianMatrix(3)(self.mps)).reshape(-1, 3, 3)
        invjac = np.linalg.inv(jac)
        rows, cols, data = [], [], []
        cache = {}
        for i, p in enumerate(self.mps):
            nr = int(p['nr'])
            if nr not in cache:
                eid = ng.ElementId(ng.VOL, nr)
                el = mesh[eid]
                assert el.mat.startswith('air'), f'ROI must stay in air: {el.mat}'
                cache[nr] = fes.GetFE(eid), np.asarray(fes.GetDofNrs(eid), dtype=int)
            fe, dofs = cache[nr]
            ds = np.asarray(fe.CalcDShape(float(p['x']), float(p['y']), float(p['z']))) @ invjac[i]
            rows.append(np.repeat(np.arange(3*i, 3*i+3), len(dofs)))
            cols.append(np.tile(dofs, 3))
            data.append((-MU0 * ds.T).ravel())
        self.E = sp.coo_matrix((np.concatenate(data), (np.concatenate(rows), np.concatenate(cols))),
                               shape=(3*len(xyz), fes.ndof)).tocsr()

    def values_rhs(self, phi):
        B = (self.E @ phi.vec.FV().NumPy()).reshape(-1, 3)
        w = self.weights
        m = np.linalg.norm(B, axis=1); mu = float(w @ m)
        assert m.min() > 0
        metrics, dJdm, w = values_and_derivative(B, w, self.points, self.cfg['objective'])
        J = metrics['J']
        rhs = {}
        for name, d in [('J', dJdm), ('mean_T', w)]:
            b = phi.vec.CreateVector()
            b.FV().NumPy()[:] = self.E.T @ ((d/m)[:, None]*B).ravel()
            rhs[name] = b
        return dict(J=J, mean_T=mu), rhs, B


class GeometryMotion:
    def __init__(self, mesh, cfg, roi_elements):
        self.mesh, self.cfg = mesh, cfg
        self.template = json.loads((ROOT/'config/geometry_template.json').read_text(encoding='utf-8-sig'))
        self.x = np.asarray(cfg['angles_rad'])
        # Verify that the template reproduces every saved solid and Br exactly.
        regenerated = build(self.template, self.x)
        for a, b in zip(cfg['layout']['solids'], regenerated['layout']['solids']):
            np.testing.assert_allclose(a['vertices_mm'], b['vertices_mm'], atol=1e-10, rtol=0)
        for name in cfg['magnets']:
            np.testing.assert_allclose(cfg['magnets'][name]['Br_xyz_T'], regenerated['magnets'][name]['Br_xyz_T'], atol=1e-14)
        self.coords = np.asarray([v.point for v in mesh.vertices])
        self.scalar = ng.H1(mesh, order=1, dirichlet='outer')
        self.vector = ng.VectorH1(mesh, order=1)
        self.vertex_dof = np.asarray([self.scalar.GetDofNrs(ng.NodeId(ng.VERTEX, v.nr))[0] for v in mesh.vertices])
        assert len(set(self.vertex_dof)) == len(self.coords)
        self.solid_nodes = {}
        self.roi_nodes = set()
        roi_elements = set(int(i) for i in roi_elements)
        for el in mesh.Elements(ng.VOL):
            nodes = [v.nr for v in el.vertices]
            if el.mat in cfg['magnets'] or el.mat == 'steel':
                self.solid_nodes.setdefault(el.mat, set()).update(nodes)
            if el.nr in roi_elements:self.roi_nodes.update(nodes)
        self.solid_nodes = {name:np.asarray(sorted(nodes), dtype=int) for name,nodes in self.solid_nodes.items()}
        assert not self.roi_nodes.intersection(set().union(*(set(v) for v in self.solid_nodes.values())))
        self.free = ng.BitArray(self.scalar.FreeDofs())
        for nodes in list(self.solid_nodes.values())+[self.roi_nodes]:
            for n in nodes:self.free[int(self.vertex_dof[n])] = False
        u,v = self.scalar.TnT()
        self.laplace = ng.BilinearForm(self.scalar, symmetric=True)
        self.laplace += ng.grad(u)*ng.grad(v)*ng.dx
        self.laplace.Assemble()
        self.inverse = self.laplace.mat.Inverse(self.free, inverse='sparsecholesky')
        self.inner = {name:(v['variable'], v['sign'], v['parent_index'])
                      for name,v in cfg['segment_variables'].items()}
        self.base_polys = {s['name']:np.asarray(s['vertices_mm'])*.001 for s in cfg['layout']['solids']}

    @staticmethod
    def rotate(a):
        return np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])

    @staticmethod
    def fan_motion(points,poly,delta):
        center=np.array([0.,-.006]);out=np.zeros_like(points);assigned=np.zeros(len(points),bool)
        for k in range(6):
            l=(k+1)%6
            bary=(points-center)@np.linalg.inv(np.column_stack([poly[k]-center,poly[l]-center])).T
            mask=(bary.min(axis=1)>=-1e-8)&(bary.sum(axis=1)<=1+1e-8)&(~assigned)
            out[mask]=bary[mask]@np.stack([delta[k],delta[l]]);assigned[mask]=True
        assert assigned.all(),'Yoke point outside cross-sectional fan'
        return out

    def solid_displacement(self,name,xyz,direction=None,target=None):
        p=xyz[:,[0,2]]
        if name in self.inner:
            j,sign,index=self.inner[name]
            center=np.asarray(self.template['geometry_mm']['inner_centers_xz_mm'][index])*.001;q=p-center
            if target is None:return sign*direction[j]*np.column_stack([-q[:,1],q[:,0]])
            return q@self.rotate(sign*(target[j]-self.x[j])).T-q
        if name in self.cfg['outer_variables']:
            meta=self.cfg['outer_variables'][name];j=meta['variable'];alpha=self.x[j];W=.02;half=.04
            reflect=np.array([-1.,1.]) if meta['side']=='right' else np.ones(2);q=p*reflect
            if target is None:
                vel=np.column_stack([-(q[:,1]+W*np.sin(alpha)),q[:,0]+half-W*np.cos(alpha)])
                return direction[j]*vel*reflect
            new=target[j];origin=np.array([-half,-W*np.sin(alpha)]);new_origin=np.array([-half,-W*np.sin(new)])
            return ((q-origin)@self.rotate(new-alpha).T+new_origin-q)*reflect
        assert name=='steel'
        profiles=np.array([yoke_polygon(v) for v in self.x[27:]])*.001
        if target is None:delta=np.array([yoke_vertex_derivative(v)*direction[27+k] for k,v in enumerate(self.x[27:])])*.001
        else:delta=np.array([yoke_polygon(v) for v in target[27:]])*.001-profiles
        y=xyz[:,1]*1000;out=np.zeros_like(p);assigned=np.zeros(len(p),bool)
        for k,mask in enumerate((y<=-11+1e-8,(y>=-10-1e-8)&(y<=10+1e-8),y>=11-1e-8)):
            out[mask]=self.fan_motion(p[mask],profiles[k],delta[k]);assigned[mask]=True
        saved=self.cfg['layout']['solids'][0]['profiles_mm']
        for loidx,kind in ((1,0),(3,1)):
            ids=np.where(~assigned&(y>=saved[loidx]['y_mm']-1e-8)&(y<=saved[loidx+1]['y_mm']+1e-8))[0]
            verts,tets=connection_tetrahedra(saved[loidx],saved[loidx+1]);verts*=.001
            dv=np.zeros_like(verts);dv[1:7,0]=delta[kind,:,0];dv[1:7,2]=delta[kind,:,1]
            dv[8:14,0]=delta[kind+1,:,0];dv[8:14,2]=delta[kind+1,:,1]
            done=np.zeros(len(ids),bool)
            for tet in tets:
                v=verts[tet];bary=(xyz[ids]-v[0])@np.linalg.inv((v[1:]-v[0]).T).T
                mask=(bary.min(axis=1)>=-1e-7)&(bary.sum(axis=1)<=1+1e-7)&(~done)
                mapped=dv[tet[0]]+bary[mask]@(dv[tet[1:]]-dv[tet[0]])
                out[ids[mask]]=mapped[:,[0,2]];done[mask]=True
            assert done.all(),'Yoke point outside transition tetrahedra'
            assigned[ids]=True
        assert assigned.all(),'Unassigned yoke point'
        return out

    def make(self, direction=None, target=None):
        prescribed=np.zeros((self.scalar.ndof,3));done={}
        for name,nodes in self.solid_nodes.items():
            vals=self.solid_displacement(name,self.coords[nodes],direction,target)
            for n,val in zip(nodes,vals):
                if int(n) in done:np.testing.assert_allclose(val,done[int(n)],rtol=0,atol=1e-10)
                done[int(n)]=val
            prescribed[self.vertex_dof[nodes],0]=vals[:,0]
            prescribed[self.vertex_dof[nodes],2]=vals[:,1]
        gf=ng.GridFunction(self.vector)
        for k in (0,2):
            b=ng.GridFunction(self.scalar);b.vec.FV().NumPy()[:]=prescribed[:,k]
            r=b.vec.CreateVector();r.data=self.laplace.mat*b.vec
            b.vec.data-=self.inverse*r
            gf.components[k].vec.data=b.vec
        # Exact zero in every ROI element, including all sampling points.
        for k in (0,2):
            assert np.max(np.abs(gf.components[k].vec.FV().NumPy()[self.vertex_dof[list(self.roi_nodes)]]))<1e-15
        return gf

    def dbr(self,direction):
        d={}
        for name,(j,sign,index) in self.inner.items():
            b=np.asarray(self.cfg['magnets'][name]['Br_xyz_T'])
            d[name]=ng.CF(tuple(sign*direction[j]*np.array([-b[2],0,b[0]])))
        for name,meta in self.cfg['outer_variables'].items():
            j=meta['variable'];alpha=self.x[j];strength=np.linalg.norm(self.cfg['magnets'][name]['Br_xyz_T'])
            sign=-1 if meta['side']=='left' else 1
            d[name]=ng.CF(tuple(direction[j]*strength*np.array([-np.cos(alpha),0,sign*np.sin(alpha)])))
        return self.mesh.MaterialCF(d,default=ng.CF((0,0,0)))


def residual_shape(mesh, fes, cfg, inv, phi, velocity, dbr):
    """dR/dtheta in a fixed reference FE basis; original tetra rule order 2p."""
    g=ng.grad(phi);G=ng.grad(velocity);dg=-G.trans*g
    v=fes.TestFunction();gv=ng.grad(v)
    br=mesh.MaterialCF({n:ng.CF(tuple(d['Br_xyz_T'])) for n,d in cfg['magnets'].items()},default=ng.CF((0,0,0)))
    mr=mesh.MaterialCF({n:cfg['mur'] for n in cfg['magnets']},default=1.)
    flux=mr*g-br/MU0
    q=mr*dg-G*flux+ng.Trace(G)*flux-dbr/MU0
    h=ng.sqrt(g*g+1e-16).MakeVariable()
    rho=inv.cf(h)/(MU0*h)
    flux_s=rho*g
    q_s=rho*dg+rho.Diff(h)*(g*dg)/h*g-G*flux_s+ng.Trace(G)*flux_s
    # LFI's default order differs from the residual BFI. Force the same rule.
    ir={ng.ET.TET:ng.IntegrationRule(ng.ET.TET,2*fes.globalorder)}
    f=ng.LinearForm(fes)
    linear='|'.join(n for n in mesh.GetMaterials() if n!='steel')
    f+=(q*gv).Compile()*ng.dx(definedon=mesh.Materials(linear),intrules=ir)
    f+=(q_s*gv).Compile()*ng.dx(definedon=mesh.Materials('steel'),intrules=ir)
    f.Assemble()
    return f.vec


def require_converged_state(a, phi, free):
    zero=phi.vec.CreateVector();zero[:]=0;residual=zero.CreateVector()
    a.Apply(zero,residual);source_norm=np.linalg.norm(residual.FV().NumPy()[free])
    if not source_norm>0:raise RuntimeError('Missing magnetic source')
    a.Apply(phi.vec,residual)
    relative=float(np.linalg.norm(residual.FV().NumPy()[free])/source_norm)
    if not relative<1e-12:
        raise RuntimeError(f'A converged base field is required for an adjoint: residual={relative}')
    return relative


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--label',required=True)
    parser.add_argument('--threads',type=int,default=8)
    parser.add_argument('--state',default='p4_cpu_t8_v2')
    parser.add_argument('--validate-solves',action='store_true')
    args=parser.parse_args();ng.SetNumThreads(args.threads)
    ev=Events(ROOT/'results'/args.label)
    try:
        with ng.TaskManager():run(args,ev)
    except BaseException:
        import traceback
        dump(ev.folder/'failure.json',dict(error=traceback.format_exc()));raise
    finally:ev.close()


def run(args,ev):
    mesh,fes,cfg,settings,_=load_case('cold');inv=InverseSteel()
    phi=ng.GridFunction(fes);phi.Load(str(ROOT/'results'/args.state/'potential.sol'))
    free=np.asarray(fes.FreeDofs(),dtype=bool)
    ev.emit('observation_operator')
    t=time.perf_counter();obs=Observation(mesh,fes,cfg)
    obs_s=time.perf_counter()-t
    values,rhs,B=obs.values_rhs(phi)
    native=evaluate(field(mesh,phi,cfg,inv),mesh,obs.points)
    field_error=float(np.linalg.norm(B-native)/np.linalg.norm(native))
    assert field_error<1e-12
    reference=analyze(native,obs.weights,obs.points,.4)
    assert abs(values['J']-reference['J'])<1e-15
    # State derivative check in a nontrivial smooth FE direction.
    direction=ng.GridFunction(fes)
    direction.Set(ng.x*ng.z+ng.y**2)
    d=direction.vec.FV().NumPy(); db=(obs.E@d).reshape(-1,3)
    # Scale so ROI perturbations are comparable to B for interpretable steps.
    scale=np.linalg.norm(B)/np.linalg.norm(db);d*=scale;db*=scale
    state_checks=[]
    for eps in (1e-3,1e-4,1e-5):
        plus=analyze(B+eps*db,obs.weights,obs.points,.4)
        minus=analyze(B-eps*db,obs.weights,obs.points,.4)
        for key,metric,factor in [('J','J',1),('mean_T','mean_mT',.001)]:
            fd=(plus[metric]-minus[metric])*factor/(2*eps)
            exact=float(rhs[key].FV().NumPy()@d)
            state_checks.append(dict(key=key,epsilon=eps,FD=fd,analytic=exact,relative_error=abs(fd-exact)/max(abs(exact),1e-15)))
    assert max(c['relative_error'] for c in state_checks if c['epsilon']==1e-5)<1e-6
    ev.emit('final_tangent_and_BDDC')
    a=form(mesh,fes,cfg,inv);pre=ng.Preconditioner(a,'bddc')
    base_residual=require_converged_state(a,phi,free)
    t=time.perf_counter();a.AssembleLinearization(phi.vec);assembly_s=time.perf_counter()-t
    linear=LinearBackend('cpu');linear.update(a.mat,pre.mat,True)
    adjoints={};linear_stats={}
    for key,b in rhs.items():
        b.FV().NumPy()[~free]=0
        ev.emit('adjoint_solve',objective=key)
        lam,stats=linear.solve(b,a.mat,free,1e-12,ev)
        assert stats['actual_relative_residual']<1e-9
        adjoints[key]=lam;linear_stats[key]=stats
        np.save(ev.folder/f'lambda_{key}.npy',lam.FV().NumPy())
    ev.emit('mesh_motion')
    t=time.perf_counter();motion=GeometryMotion(mesh,cfg,obs.elements)
    motion_setup_s=time.perf_counter()-t
    gradients={key:[] for key in rhs};velocities=[];shape_vectors=[]
    shape_s=[]
    for j in range(10):
        ev.emit('shape_derivative',parameter=j)
        t=time.perf_counter();d=np.eye(10)[j]
        V=motion.make(direction=d)
        rtheta=residual_shape(mesh,fes,cfg,inv,phi,V,motion.dbr(d))
        velocities.append(V);shape_vectors.append(rtheta)
        for key,lam in adjoints.items():gradients[key].append(-float(lam.FV().NumPy()[free]@rtheta.FV().NumPy()[free]))
        shape_s.append(time.perf_counter()-t)
    dump(ev.folder/'gradients.json',dict(values=values,gradients_per_radian=gradients))
    ev.emit('residual_shape_FD')
    # Validate all ten derivatives, including both magnetization and geometry.
    # Affine-in-epsilon ALE and Br paths isolate differentiation, with no PDE solve.
    residual_checks=[]
    for j,V in enumerate(velocities):
        for eps in (1e-4,1e-5):
            residuals=[]
            for sign in (-1.,1.):
                deform=ng.GridFunction(motion.vector);deform.vec.data=sign*eps*V.vec
                mesh.SetDeformation(deform)
                perturbed=copy.deepcopy(cfg)
                # Br is uniform in each solid, evaluate derivative at an interior node.
                for name,nodes in motion.solid_nodes.items():
                    if name=='steel':continue
                    b=np.asarray(cfg['magnets'][name]['Br_xyz_T'])
                    if name in motion.inner:
                        jj,sgn,_=motion.inner[name]
                        deriv=sgn*np.array([-b[2],0,b[0]]) if jj==j else b*0
                    elif name in cfg['outer_variables'] and j==cfg['outer_variables'][name]['variable']:
                        strength=np.linalg.norm(b);alpha=motion.x[j]
                        deriv=strength*np.array([-np.cos(alpha),0,(-1 if cfg['outer_variables'][name]['side']=='left' else 1)*np.sin(alpha)])
                    else:deriv=b*0
                    perturbed['magnets'][name]['Br_xyz_T']=(b+sign*eps*deriv).tolist()
                rr=phi.vec.CreateVector();form(mesh,fes,perturbed,inv).Apply(phi.vec,rr)
                residuals.append(rr.FV().NumPy().copy())
                mesh.UnsetDeformation()
            fd=(residuals[1]-residuals[0])/(2*eps)
            exact=shape_vectors[j].FV().NumPy()
            err=float(np.linalg.norm((fd-exact)[free])/np.linalg.norm(exact[free]))
            residual_checks.append(dict(parameter=j,epsilon=eps,relative_error=err))
            ev.emit('residual_shape_FD_check',**residual_checks[-1])
    assert max(c['relative_error'] for c in residual_checks if c['epsilon']==1e-5)<1e-5
    report=dict(complete=not args.validate_solves,backend='cpu',threads=args.threads,values=values,base_nonlinear_relative_residual=base_residual,
        gradients_per_radian=gradients,observation_relative_field_error=field_error,
        state_derivative_checks=state_checks,adjoint_linear=linear_stats,residual_shape_checks=residual_checks,
        timing_s=dict(observation=obs_s,final_tangent_and_BDDC=assembly_s,motion_setup=motion_setup_s,shape_derivatives=shape_s),
        ROI_explicit_shape_term='zero: all sample-containing mesh elements are fixed',
        constraints='Original gap, thickness, angle and mean-field constraints are unchanged',
        mesh_strategy='Exact solid boundary deformation on the saved mesh; no remeshing derivative')
    dump(ev.folder/'result.json',report)
    if args.validate_solves:
        ev.emit('nonlinear_Taylor_validation')
        report['nonlinear_Taylor_checks']=validate_solves(mesh,fes,cfg,phi,motion,gradients,values,ev)
        report['complete']=True
        dump(ev.folder/'result.json',report)
    ev.emit('complete',gradients_per_radian=gradients)


def validate_solves(mesh,fes,cfg,phi,motion,gradients,values,ev):
    checks=[]
    # The main angle is at its lower bound: use feasible positive perturbations.
    # A mixed direction exercises all 9 pairs and the coupled yoke/main geometry.
    directions=[np.eye(10)[0],np.eye(10)[9],np.array([.2,-.3,.4,-.1,.3,-.2,.1,-.4,.2,.5])]
    for k,d in enumerate(directions):
        if not valid(motion.template,motion.x+1e-4*d):d=-d
        assert all(valid(motion.template,motion.x+h*d) for h in (1e-4,5e-5,2.5e-5))
        for h in (1e-4,5e-5,2.5e-5):
            target=motion.x+h*d;target_cfg=build(motion.template,target)
            deform=motion.make(target=target)
            # Check the determinant at element centers; P1 deformation is affine.
            centers=np.asarray([np.mean([motion.coords[v.nr] for v in el.vertices],axis=0) for el in mesh.Elements(ng.VOL)])
            mp=mesh(centers[:,0],centers[:,1],centers[:,2])
            G=np.asarray(ng.grad(deform)(mp)).reshape(-1,3,3)
            mindet=float(np.linalg.det(G+np.eye(3)).min());assert mindet>.5
            mesh.SetDeformation(deform)
            sub=Events(ev.folder/f'taylor_{k}_{h:.8f}')
            try:
                state,result=solve(mesh,fes,target_cfg,backend='cpu',initial=phi.vec,events=sub)
                native=evaluate(field(mesh,state,target_cfg,InverseSteel()),mesh,rings(z=35)[0])
                observed=(Observation(mesh,fes,target_cfg).E@state.vec.FV().NumPy()).reshape(-1,3)
                assert np.linalg.norm(observed-native)/np.linalg.norm(native)<1e-12
                row=dict(direction=d.tolist(),step_rad=h,min_mesh_jacobian_ratio=mindet,
                         nonlinear_relative_residual=result['nonlinear_relative_residual'],solver_wall_s=result['solver_wall_s'],objectives={})
                for key,value in [('J',result['metrics']['J']),('mean_T',result['metrics']['mean_mT']*.001)]:
                    derivative=float(np.asarray(gradients[key])@d)
                    remainder=value-values[key]-h*derivative
                    row['objectives'][key]=dict(value=value,adjoint_directional_derivative=derivative,
                        FD_forward=(value-values[key])/h,Taylor_remainder=remainder,
                        relative_derivative_error=abs(remainder/h)/max(abs(derivative),1e-15))
                checks.append(row);dump(ev.folder/'Taylor_checks.json',checks)
            finally:
                sub.close();mesh.UnsetDeformation()
    # A one-sided Taylor remainder should converge quadratically.
    for k in range(3):
        group=checks[3*k:3*k+3]
        for key in ('J','mean_T'):
            errors=[abs(r['objectives'][key]['Taylor_remainder']) for r in group]
            ratio=errors[0]/errors[-1]
            assert ratio>8, (k,key,errors)
            assert group[-1]['objectives'][key]['relative_derivative_error']<.03
    return checks


if __name__=='__main__':main()
