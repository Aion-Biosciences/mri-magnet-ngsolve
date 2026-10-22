"""Discrete shape AD on straight triangular H1 meshes, with a fixed physical ROI.

The reference mesh is pulled back by a piecewise affine nodal map. Every moving
magnet is mapped by its exact rigid rotation. The compact air extension leaves
steel, main magnets, ROI elements and the far boundary fixed. Parameters enter
both F and the physical coercive field. Remeshing is outside differentiation.
"""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
import json,time,hashlib
from pathlib import Path
import numpy as np
from scipy.sparse import coo_matrix
import ngsolve as ng
from case_spec import read_case,layout
from mesh_kernel import B,magnetic_source,geometry
from material_law import SteelLaw,MU0
from roi_evaluation import quadrature
from objective import value_and_derivative
from telemetry import ROOT,utc,emit,status,atomic_json
from evaluate_stage2 import resource_policy
from stop_control import check_stop
from design_coordinates import physical_initial


def roi_matrix(mesh,fes,x_m,z_m):
    """Exact element basis derivatives at the SAME native located points."""
    pts=mesh(np.asarray(x_m).ravel(),np.asarray(z_m).ravel());n=len(pts)
    elems=list(mesh.Elements(ng.VOL));fes_by_el={};rows=[];cols=[];vals=[]
    for i,p in enumerate(pts):
        k=int(p['nr'])
        if k<0:raise ValueError('ROI point outside mesh')
        if k not in fes_by_el:
            el=elems[k];verts=np.asarray([mesh[v].point for v in el.vertices]);J=np.column_stack((verts[0]-verts[2],verts[1]-verts[2]))
            fes_by_el[k]=(fes.GetFE(el),np.array(fes.GetDofNrs(el)),np.linalg.inv(J))
        fe,dofs,invJ=fes_by_el[k]
        d=np.asarray(fe.CalcDShape(float(p['x']),float(p['y']))).copy()@invJ
        rows.extend([2*i]*len(dofs));cols.extend(dofs);vals.extend(-d[:,1])
        rows.extend([2*i+1]*len(dofs));cols.extend(dofs);vals.extend(d[:,0])
    G=coo_matrix((vals,(rows,cols)),shape=(2*n,fes.ndof)).tocsr()
    return G,pts,np.unique(pts['nr'])


class ShapeEvaluator:
    def __init__(self,mesh_path=None,solution_path=None,base_design=None,epoch=0,h_factor=.65,L_mm=960.):
        self.policy=resource_policy();self.config=read_case();self.epoch=epoch;self.started=time.perf_counter();self.eval_count=0
        self.base=physical_initial() if base_design is None else np.asarray(base_design,dtype=float)
        assert self.base.shape==(12,)
        self.theta=self.base.copy();self.h_factor=h_factor;self.L_mm=L_mm
        t=time.perf_counter()
        if mesh_path is None:
            plan=layout(self.config,np.rad2deg(self.base[:4]),self.base[4:8]*1000,self.base[8:]*1000);self.mesh,areas=geometry(self.config,plan,L_mm*.001,h_factor)
            mesh_path=ROOT/'meshes'/f'epoch_{epoch:03d}.vol';self.mesh.ngmesh.Save(str(mesh_path))
        else:self.mesh=ng.Mesh(str(mesh_path));areas=None
        self.mesh_path=str(mesh_path);self.mesh_s=time.perf_counter()-t
        self.mesh_sha=hashlib.sha256(Path(mesh_path).read_bytes()).hexdigest()
        self.fes=ng.H1(self.mesh,order=self.config['numerics']['order'],dirichlet='outer');self.u=ng.GridFunction(self.fes)
        if solution_path:self.u.Load(str(solution_path))
        else:self.u.vec[:]=0
        self.free=np.asarray(self.fes.FreeDofs(),dtype=bool);self.res=self.u.vec.CreateVector();self.tmp=self.u.vec.CreateVector()
        self.vertices=np.asarray([v.point for v in self.mesh.vertices]);self.cells=np.asarray([[v.nr for v in e.vertices] for e in self.mesh.Elements(ng.VOL)])
        t=time.perf_counter();x,z,w=quadrature(self.config['ROI'],nradius=100,nangle=400);self.weights=w.ravel()
        self.G,self.points,self.roi_elements=roi_matrix(self.mesh,self.fes,x*.001,z*.001)
        self.Gcenter,centerpoints,ce=roi_matrix(self.mesh,self.fes,np.array([0.]),np.array([.018]))
        fixed_vertices=np.unique(self.cells[np.r_[self.roi_elements,ce]].ravel())
        self.operator_s=time.perf_counter()-t
        self.roi_fixed_vertices=fixed_vertices
        self._build_map();self._build_form()
        assert all(np.max(abs(a[:,fixed_vertices]))==0 for a in (self.A,self.C,self.E,self.X)),'ROI elements must remain EXACTLY fixed'
        self.last=None;self.inverse=None;self.cached_theta=None;self.predictor=None
        emit('shape_evaluator_ready',epoch=epoch,ndof=self.fes.ndof,ne=self.mesh.ne,mesh_s=self.mesh_s,ROI_operator_s=self.operator_s,map_setup_s=self.map_setup_s,base_angles_deg=np.rad2deg(self.base[:4]).tolist(),base_heights_mm=(self.base[4:8]*1000).tolist(),base_xs_mm=(self.base[8:]*1000).tolist())

    def _build_map(self):
        t=time.perf_counter();mesh=self.mesh;f1=ng.H1(mesh,order=1,dirichlet='outer')
        self.map_gridfunctions=[];self.A=[];self.C=[];self.E=[];self.X=[];self.basis_grads=[]
        elements=list(mesh.Elements(ng.VOL));vdofs=np.array([f1.GetDofNrs(v)[0] for v in mesh.vertices])
        fixed_els=[e.nr for e in elements if e.mat in ('steel','mag_left','mag_right','air_far')]
        fixedv=np.unique(np.r_[self.cells[fixed_els].ravel(),self.roi_fixed_vertices]);self.fixed_vertices=fixedv
        moving=[np.unique(self.cells[[e.nr for e in elements if e.mat==f'mag_inner_{i}']].ravel()) for i in range(4)]
        assert not any(np.intersect1d(fixedv,v).size for v in moving),'Fixed and moving constraints overlap'
        free=ng.BitArray(f1.ndof);free.Set()
        for d in vdofs[np.unique(np.r_[fixedv,*moving])]:free[int(d)]=False
        u,v=f1.TnT();a=ng.BilinearForm(f1,symmetric=True);a+=ng.grad(u)*ng.grad(v)*ng.dx;a.Assemble();inverse=a.mat.Inverse(free,inverse='sparsecholesky')
        centers=self.base[8:]*1000
        for i,cx in enumerate(centers):
            ids=moving[i];q=self.vertices[ids]-[cx*.001,self.base[4+i]]
            data=[q,np.column_stack((-q[:,1],q[:,0])),np.column_stack((np.zeros(len(ids)),np.ones(len(ids)))),np.column_stack((np.ones(len(ids)),np.zeros(len(ids))))]
            arrays=[];gradients=[]
            for prescribed in data:
                pair=[];values=np.zeros_like(self.vertices)
                for j in range(2):
                    g=ng.GridFunction(f1);g.vec[:]=0;g.vec.FV().NumPy()[vdofs[ids]]=prescribed[:,j]
                    residual=g.vec.CreateVector();residual.data=-a.mat*g.vec;g.vec.data+=inverse*residual
                    values[:,j]=g.vec.FV().NumPy()[vdofs]
                    self.map_gridfunctions.append(g);pair.append(ng.grad(g))
                arrays.append(values);gradients.append(ng.CF((pair[0][0],pair[0][1],pair[1][0],pair[1][1]),dims=(2,2)))
            self.A.append(arrays[0]);self.C.append(arrays[1]);self.E.append(arrays[2]);self.X.append(arrays[3]);self.basis_grads.append(gradients)
        self.A=np.asarray(self.A);self.C=np.asarray(self.C);self.E=np.asarray(self.E);self.X=np.asarray(self.X)
        for array in (self.A,self.C,self.E,self.X):assert np.max(abs(array[:,fixedv]))==0
        for i,cx in enumerate(centers):
            ids=moving[i];q=self.vertices[ids]-[cx*.001,self.base[4+i]]
            assert np.max(abs(self.A[i,ids]-q))<1e-16
            assert np.max(abs(self.C[i,ids]-np.column_stack((-q[:,1],q[:,0]))))<1e-16
            assert np.max(abs(self.E[i,ids]-[0,1]))==0
            assert np.max(abs(self.X[i,ids]-[1,0]))==0
            for j in range(4):
                if i!=j:assert all(np.max(abs(a[j,ids]))==0 for a in (self.A,self.C,self.E,self.X))
        old=self.vertices[self.cells];self.invJ0=np.linalg.inv(np.stack((old[:,0]-old[:,2],old[:,1]-old[:,2]),axis=-1))
        def norms(array):
            p=array[:,self.cells];D=np.stack((p[:,:,0]-p[:,:,2],p[:,:,1]-p[:,:,2]),axis=-1)@self.invJ0
            return np.linalg.norm(D,axis=(-2,-1))
        self.map_norms=[norms(a) for a in (self.A,self.C,self.E,self.X)];self.map_setup_s=time.perf_counter()-t
        emit('harmonic_map_ready',epoch=self.epoch,map_setup_s=self.map_setup_s,fixed_vertices=len(fixedv),map_ndof=f1.ndof,translation_source_derivative_zero=True)

    def _build_form(self):
        angle_params,sx,sz=magnetic_source(self.mesh,self.config,np.rad2deg(self.base[:4]))
        height_params=[ng.Parameter(float(z)) for z in self.base[4:8]]
        x_params=[ng.Parameter(float(x)) for x in self.base[8:]]
        self.params=angle_params+height_params+x_params
        F=ng.Id(2)
        for i,p in enumerate(angle_params):
            delta=p-float(self.base[i]);ga,gc,ge,gx=self.basis_grads[i]
            F=F+(ng.cos(delta)-1)*ga+ng.sin(delta)*gc+(height_params[i]-float(self.base[4+i]))*ge+(x_params[i]-float(self.base[8+i]))*gx
        self.F=F;self.detF=ng.Det(F);self.invFt=ng.Inv(F).trans
        u,v=self.fes.TnT();gu=self.invFt*ng.grad(u);gv=self.invFt*ng.grad(v)
        bu=ng.CF((-gu[1],gu[0]));bv=ng.CF((-gv[1],gv[0]));mag=ng.sqrt(bu*bu+1e-24)
        self.law=SteelLaw(self.config['steel']['selected'],self.config['steel']['tail'],self.config['steel']['tail_transition_T'])
        nu=self.mesh.MaterialCF({'steel':self.law.cf(mag)/mag,**{n:1/(MU0*self.config['magnet']['mur']) for n in self.mesh.GetMaterials() if n.startswith('mag_')}},default=1/MU0)
        integrand=MU0*(nu*(bu*bv)-sx*bv[0]-sz*bv[1])*self.detF
        self.form=ng.BilinearForm(self.fes,symmetric=True);self.form+=integrand.Compile()*ng.dx(bonus_intorder=6)
        self.partial=[]
        for p in self.params:
            f=ng.BilinearForm(self.fes);f+=integrand.Diff(p).Compile()*ng.dx(bonus_intorder=6);self.partial.append(f)
        self.physical_B=ng.CF((-(self.invFt*ng.grad(self.u))[1],(self.invFt*ng.grad(self.u))[0]))
        # Fixed source norm for convergence comparisons: physical source is rotated but equal strength.
        old=self.u.vec.FV().NumPy().copy();self.u.vec[:]=0;self.form.Apply(self.u.vec,self.res)
        self.res_scale=float(np.linalg.norm(self.res.FV().NumPy()[self.free]));self.u.vec.FV().NumPy()[:]=old
        assert self.res_scale>0

    def quality(self,theta):
        d=np.asarray(theta)-self.base
        disp=np.einsum('i,ivk->vk',np.cos(d[:4])-1,self.A)+np.einsum('i,ivk->vk',np.sin(d[:4]),self.C)+np.einsum('i,ivk->vk',d[4:8],self.E)+np.einsum('i,ivk->vk',d[8:],self.X)
        old=self.vertices[self.cells];new=(self.vertices+disp)[self.cells]
        J0=np.stack((old[:,0]-old[:,2],old[:,1]-old[:,2]),axis=-1);J1=np.stack((new[:,0]-new[:,2],new[:,1]-new[:,2]),axis=-1)
        F=J1@self.invJ0;det=np.linalg.det(F);sv=np.linalg.svd(F,compute_uv=False)
        return dict(min_det=float(det.min()),max_det=float(det.max()),max_relative_condition=float((sv[:,0]/sv[:,1]).max()),max_angle_from_base_deg=float(np.max(abs(np.rad2deg(d[:4])))),max_height_from_base_mm=float(np.max(abs(d[4:8]))*1000),max_x_from_base_mm=float(np.max(abs(d[8:]))*1000))

    def set_theta(self,theta,check=True):
        theta=np.asarray(theta,dtype=float)
        if theta.shape!=(12,) or not np.all(np.isfinite(theta)):raise ValueError('Four angles radians, four heights and four x coordinates metres required')
        plan=layout(self.config,np.rad2deg(theta[:4]),theta[4:8]*1000,theta[8:]*1000)
        q=self.quality(theta)
        if check and (q['min_det']<.3 or q['max_relative_condition']>8):raise ValueError('Mesh map rejected by determinant/condition quality gate: '+str(q))
        for p,a in zip(self.params,theta):p.Set(float(a))
        self.theta=theta.copy();q.update(actual_yoke_gaps_mm=plan['actual_yoke_gaps_mm'],minimum_clearance_mm=plan['minimum_clearance_mm'],pair_clearances_mm=plan['pair_clearances_mm']);return q

    def solve_state(self,theta,label='',cold=False):
        check_stop()
        quality=self.set_theta(theta);self.inverse=None;t=time.perf_counter()
        if cold:self.u.vec[:]=0
        predictor_used=False
        if not cold and self.predictor is not None:
            origin,coeff,tangent=self.predictor;before=self.u.vec.FV().NumPy().copy()
            self.form.Apply(self.u.vec,self.res);oldnorm=np.linalg.norm(self.res.FV().NumPy()[self.free])
            self.u.vec.FV().NumPy()[:]=coeff+(np.asarray(theta)-origin)@tangent
            self.form.Apply(self.u.vec,self.res);newnorm=np.linalg.norm(self.res.FV().NumPy()[self.free])
            if np.isfinite(newnorm) and newnorm<oldnorm:predictor_used=True
            else:self.u.vec.FV().NumPy()[:]=before
        hist=[]
        for it in range(self.config['numerics']['max_iterations']):
            check_stop()
            self.form.Apply(self.u.vec,self.res);norm=float(np.linalg.norm(self.res.FV().NumPy()[self.free]));rel=norm/self.res_scale
            hist.append({'iteration':it,'relative_residual':rel})
            status(stage='state_solve',label=label,Newton_iteration=it,relative_residual=rel,angles_deg=np.rad2deg(theta[:4]).tolist(),heights_mm=(theta[4:8]*1000).tolist(),xs_mm=(theta[8:]*1000).tolist())
            if rel<self.config['numerics']['nonlinear_relative_residual']:break
            self.form.AssembleLinearization(self.u.vec);inv=self.form.mat.Inverse(self.fes.FreeDofs(),inverse='sparsecholesky');step=self.u.vec.CreateVector();step.data=inv*self.res
            before=self.u.vec.FV().NumPy().copy();alpha=1.
            for j in range(20):
                self.u.vec.FV().NumPy()[:]=before-alpha*step.FV().NumPy();self.form.Apply(self.u.vec,self.tmp)
                if np.linalg.norm(self.tmp.FV().NumPy()[self.free])<norm*(1-1e-4*alpha):break
                alpha*=.5
            else:
                self.u.vec.FV().NumPy()[:]=before;raise RuntimeError('Nonlinear backtracking failed; no objective accepted')
            hist[-1]['step']=alpha
        else:raise RuntimeError('Nonlinear solve failed iteration limit')
        return {'nonlinear_solve_s':time.perf_counter()-t,'Newton_updates':len(hist)-1,'history':hist,'final_relative_residual':rel,'cold_start':cold,'tangent_warm_predictor_used':predictor_used,'mesh_quality':quality}

    def metrics(self):
        vectors=(self.G@self.u.vec.FV().NumPy()).reshape((-1,2));J,m=value_and_derivative(vectors,self.weights)
        center=(self.Gcenter@self.u.vec.FV().NumPy()).reshape(2);m.update(center_Bx_Bz_T=center.tolist(),center_Bmag_T=float(np.linalg.norm(center)),sampled_p2p_mean_ppm=float(np.ptp(np.linalg.norm(vectors,axis=1))/m['mean_B_T']*1e6))
        return J,m,vectors

    def objective_rhs(self,vectors):
        b=np.linalg.norm(vectors,axis=1);w=self.weights;mean=float(w@b);var=float(w@((b-mean)**2))
        if mean<=0 or np.any(b==0):raise FloatingPointError('Undefined norm/relative objective gradient')
        db=2*w*((b-mean)/mean**2-var/mean**3);q=(db[:,None]*vectors/b[:,None]).ravel()
        rhs=self.u.vec.CreateVector();rhs.FV().NumPy()[:]=self.G.T@q;return rhs

    def gradient(self,vectors=None,tangents=False):
        if vectors is None:_,_,vectors=self.metrics()
        t=time.perf_counter();self.form.AssembleLinearization(self.u.vec);self.inverse=self.form.mat.Inverse(self.fes.FreeDofs(),inverse='sparsecholesky');factor_s=time.perf_counter()-t
        t=time.perf_counter();rhs=self.objective_rhs(vectors);adj=self.u.vec.CreateVector();adj.data=self.inverse*rhs;adjoint_s=time.perf_counter()-t
        grad=[];tgrad=[];partial_vectors=[];tangent_states=[];t=time.perf_counter()
        for f in self.partial:
            rp=self.u.vec.CreateVector();f.Apply(self.u.vec,rp);partial_vectors.append(rp)
            grad.append(-float(ng.InnerProduct(adj,rp)))
            du=self.u.vec.CreateVector();du.data=-self.inverse*rp;tangent_states.append(du.FV().NumPy().copy())
            if tangents:tgrad.append(float(ng.InnerProduct(rhs,du)))
        result=np.asarray(grad);assert np.all(np.isfinite(result))
        self.predictor=(self.theta.copy(),self.u.vec.FV().NumPy().copy(),np.asarray(tangent_states))
        return result,dict(factor_s=factor_s,adjoint_s=adjoint_s,shape_partial_and_contraction_s=time.perf_counter()-t,tangent_grad=tgrad,adjoint_and_tangent_max_abs=float(np.max(abs(result-tgrad))) if tangents else None),partial_vectors

    def evaluate(self,theta,label='',want_gradient=True,cold=False):
        t=time.perf_counter();state=self.solve_state(theta,label,cold);tr=time.perf_counter();J,m,Bv=self.metrics();roi_s=time.perf_counter()-tr
        gradient,gtime,_=self.gradient(Bv) if want_gradient else (None,{},None)
        self.eval_count+=1
        record=dict(utc=utc(),label=label,epoch=self.epoch,evaluation=self.eval_count,design_physical=np.asarray(theta).tolist(),angles_rad=np.asarray(theta[:4]).tolist(),angles_deg=np.rad2deg(theta[:4]).tolist(),heights_mm=(theta[4:8]*1000).tolist(),xs_mm=(theta[8:]*1000).tolist(),**m,state=state,timing_s=dict(state_s=state['nonlinear_solve_s'],ROI_s=roi_s,**gtime,total_s=time.perf_counter()-t),gradient_per_rad_then_m=None if gradient is None else gradient.tolist(),mesh_sha256=self.mesh_sha,base_design_physical=self.base.tolist())
        self.last=record
        atomic_json(ROOT/'results'/('evaluation_record_'+str(time.time_ns())+'.json'),record)
        with (ROOT/'results/shape_evaluations.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(record)+'\n');f.flush()
        emit('shape_evaluation',**record)
        status(stage='evaluation_complete',**{k:v for k,v in record.items() if k not in ('utc','state')});return J,gradient,record

    def save_checkpoint(self,name,record=None):
        target=ROOT/'checkpoints'/name;target.mkdir(exist_ok=True,parents=True);self.u.Save(str(target/'solution.sol'))
        payload=dict(record=self.last if record is None else record,mesh_path=self.mesh_path,mesh_sha256=self.mesh_sha,base_design_physical=self.base.tolist(),design_physical=self.theta.tolist(),solution_sha256=hashlib.sha256((target/'solution.sol').read_bytes()).hexdigest(),representation='Reference H1 coefficients; physical gradient uses F inverse transpose, not raw reference gradient; first four radians, next four heights metres, last four horizontal metres')
        atomic_json(target/'checkpoint.json',payload);return payload
