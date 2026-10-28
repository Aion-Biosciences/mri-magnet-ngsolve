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
from case_spec import read_case,layout,gap_records,solids
from mesh_kernel import B,magnetic_source,geometry
from material_law import SteelLaw,MU0
from roi_evaluation import quadrature
from objective import value_and_derivative
from telemetry import ROOT,utc,emit,status,atomic_json
from runtime_policy import resource_policy
from roundoff_gate import CEILING,LIMITS,accepted as accept_roundoff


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
    def __init__(self,mesh_path=None,solution_path=None,base_angles=None,epoch=0,h_factor=.65,L_mm=960.):
        self.policy=resource_policy();self.config=read_case();self.epoch=epoch;self.started=time.perf_counter();self.eval_count=0
        self.base=np.deg2rad(self.config['angles']['initial_deg_left_to_right']) if base_angles is None else np.asarray(base_angles,dtype=float)
        self.theta=self.base.copy();self.h_factor=h_factor;self.L_mm=L_mm
        t=time.perf_counter();status(stage='meshing',epoch=epoch)
        if mesh_path is None:
            plan=layout(self.config,np.rad2deg(self.base));self.mesh,areas=geometry(self.config,plan,L_mm*.001,h_factor)
            mesh_path=ROOT/'meshes'/f'epoch_{epoch}.vol';self.mesh.ngmesh.Save(str(mesh_path))
        else:
            self.mesh=ng.Mesh(str(mesh_path));areas=None
            # Windows VOL CRLF labels retain CR in the Linux Netgen reader.
            # Normalize only material/boundary strings, never geometry/indices.
            materials=self.mesh.GetMaterials();boundaries=self.mesh.GetBoundaries()
            if any(n.endswith('\r') for n in materials+boundaries):
                nm=self.mesh.ngmesh
                for i,n in enumerate(materials):nm.SetMaterial(i+1,n.rstrip('\r'))
                for i,n in enumerate(boundaries):nm.SetBCName(i,n.rstrip('\r'))
                self.mesh=ng.Mesh(nm)
                assert self.mesh.GetMaterials()==tuple(n.rstrip('\r') for n in materials)
                assert self.mesh.GetBoundaries()==tuple(n.rstrip('\r') for n in boundaries)

        self.mesh_path=str(mesh_path);self.mesh_s=time.perf_counter()-t
        self.mesh_sha=hashlib.sha256(Path(mesh_path).read_bytes()).hexdigest()
        self.fes=ng.H1(self.mesh,order=self.config['numerics']['order'],dirichlet='outer');self.u=ng.GridFunction(self.fes)
        if solution_path:self.u.Load(str(solution_path))
        else:self.u.vec[:]=0
        self.free=np.asarray(self.fes.FreeDofs(),dtype=bool);self.res=self.u.vec.CreateVector();self.tmp=self.u.vec.CreateVector()
        self.vertices=np.asarray([v.point for v in self.mesh.vertices]);self.cells=np.asarray([[v.nr for v in e.vertices] for e in self.mesh.Elements(ng.VOL)])
        status(stage='operator_setup',substage='shape_map_and_symbolic_form');self._build_map();status(stage='operator_setup',substage='symbolic_form');self._build_form()
        t=time.perf_counter();x,z,w=quadrature(self.config['ROI'],nradius=100,nangle=400);self.weights=w.ravel()
        self.G,self.points,self.roi_elements=roi_matrix(self.mesh,self.fes,x*.001,z*.001)
        self.coordinates_mm=np.column_stack((x.ravel(),z.ravel()))
        self.objective_kwargs=dict(coordinates_mm=self.coordinates_mm,center_mm=self.config['ROI']['center_mm'],slope_weight=self.config['ROI']['slope_weight'])
        self.Gcenter,centerpoints,ce=roi_matrix(self.mesh,self.fes,np.array([self.config['ROI']['center_mm'][0]*.001]),np.array([self.config['ROI']['center_mm'][1]*.001]))
        fixed_vertices=np.unique(self.cells[np.r_[self.roi_elements,ce]].ravel())
        assert np.max(np.abs(self.A[:,fixed_vertices]))==0 and np.max(np.abs(self.C[:,fixed_vertices]))==0,'ROI elements must remain EXACTLY fixed'
        self.operator_s=time.perf_counter()-t
        self.last=None;self.inverse=None;self.cached_theta=None
        emit('shape_evaluator_ready',epoch=epoch,ndof=self.fes.ndof,ne=self.mesh.ne,mesh_s=self.mesh_s,ROI_operator_s=self.operator_s,base_angles_deg=np.rad2deg(self.base).tolist())

    def _build_map(self):
        mesh=self.mesh;f1=ng.H1(mesh,order=1);self.map_gridfunctions=[];self.A=[];self.C=[];self.basis_grads=[]
        centers=self.config['geometry_mm']['inner_centers_xz_mm'];sizes=self.config['geometry_mm']['inner_sizes_mm']
        dofs_by_vertex=np.array([f1.GetDofNrs(v)[0] for v in mesh.vertices]);assert len(np.unique(dofs_by_vertex))==len(self.vertices)
        plan=layout(self.config,np.rad2deg(self.base))
        for i,(center,size) in enumerate(zip(centers,sizes)):
            q=self.vertices-np.array(center)*.001
            # Polygon-distance extension is required here: circumcircles overlap,
            # but the actual square polygons have the prescribed positive gap.
            status(stage='operator_setup',substage='shape_map',magnet=i+1,total=len(centers))
            poly=np.array(plan['solids'][i+3]['vertices_mm'])*.001
            dist=np.full(len(q),np.inf);inside=np.ones(len(q),dtype=bool)
            for aa,bb in zip(poly,np.roll(poly,-1,axis=0)):
                edge=bb-aa;delta=self.vertices-aa
                tt=np.clip(delta@edge/(edge@edge),0.,1.)
                dist=np.minimum(dist,np.linalg.norm(delta-tt[:,None]*edge,axis=1))
                inside &= edge[0]*delta[:,1]-edge[1]*delta[:,0]>=-1e-13
            dist[inside]=0.
            relevant=[r['distance_mm'] for r in plan['gaps'] if r['a']==f'M{i+1}' or r['b']==f'M{i+1}']
            width=min(.0013,.48*min(relevant)*.001)
            t=np.clip(dist/width,0,1);w=1-3*t*t+2*t*t*t
            a=w[:,None]*q;c=w[:,None]*np.column_stack((-q[:,1],q[:,0]));self.A.append(a);self.C.append(c)
            gradients=[]
            for data in (a,c):
                pair=[]
                for j in range(2):
                    g=ng.GridFunction(f1)
                    g.vec.FV().NumPy()[dofs_by_vertex]=data[:,j]
                    self.map_gridfunctions.append(g);pair.append(ng.grad(g))
                gradients.append(ng.CF((pair[0][0],pair[0][1],pair[1][0],pair[1][1]),dims=(2,2)))
            self.basis_grads.append(gradients)
        self.A=np.asarray(self.A);self.C=np.asarray(self.C)
        fixed=[e.nr for e in mesh.Elements(ng.VOL) if e.mat in ('steel','mag_left','mag_right','air_far','air_local')]
        fixedv=np.unique(self.cells[fixed].ravel());assert np.max(abs(self.A[:,fixedv]))==0
        # Exact rigid motion throughout each magnetic material, including shared nodes.
        for i,center in enumerate(centers):
            els=[e.nr for e in mesh.Elements(ng.VOL) if e.mat==f'mag_inner_{i}'];v=np.unique(self.cells[els].ravel());q=self.vertices[v]-np.array(center)*.001
            assert np.max(abs(self.A[i,v]-q))<1e-16
            for j in range(len(centers)):
                if i!=j:assert np.max(abs(self.A[j,v]))==0

    def _build_form(self):
        self.params,sx,sz=magnetic_source(self.mesh,self.config,np.rad2deg(self.base))
        F=ng.Id(2)
        for i,p in enumerate(self.params):
            delta=p-float(self.base[i]);ga,gc=self.basis_grads[i]
            F=F+(ng.cos(delta)-1)*ga+ng.sin(delta)*gc
        self.F=F;self.detF=ng.Det(F);self.invFt=ng.Inv(F).trans
        u,v=self.fes.TnT();gu=self.invFt*ng.grad(u);gv=self.invFt*ng.grad(v)
        bu=ng.CF((-gu[1],gu[0]));bv=ng.CF((-gv[1],gv[0]));mag=ng.sqrt(bu*bu+1e-24)
        self.law=SteelLaw(self.config['steel']['selected'],self.config['steel']['tail'],self.config['steel']['tail_transition_T'])
        nu=self.mesh.MaterialCF({'steel':self.law.cf(mag)/mag,**{n:1/(MU0*self.config['magnet']['mur']) for n in self.mesh.GetMaterials() if n.startswith('mag_')}},default=1/MU0)
        integrand=MU0*(nu*(bu*bv)-sx*bv[0]-sz*bv[1])*self.detF
        self.unpartitioned_integrand=integrand
        bg=ng.CF((-ng.grad(u)[1],ng.grad(u)[0]));vg=ng.CF((-ng.grad(v)[1],ng.grad(v)[0]));bm=ng.sqrt(bg*bg+1e-24)
        fixed_nu=self.mesh.MaterialCF({'steel':self.law.cf(bm)/bm,**{n:1/(MU0*self.config['magnet']['mur']) for n in self.mesh.GetMaterials() if n.startswith('mag_')}},default=1/MU0)
        self.fixed_form_integrand=MU0*(fixed_nu*(bg*vg)-sx*vg[0]-sz*vg[1])
        self.fixed_region=self.mesh.Materials('steel|mag_left|mag_right|air_far|air_local')
        self.moving_region=self.mesh.Materials('air_near|mag_inner_.*')
        self.form=ng.BilinearForm(self.fes,symmetric=True)
        self.form+=self.fixed_form_integrand.Compile()*ng.dx(definedon=self.fixed_region,bonus_intorder=6)
        self.form+=integrand.Compile()*ng.dx(definedon=self.moving_region,bonus_intorder=6)
        self.partial=[]
        for ip,p in enumerate(self.params):
            status(stage='operator_setup',substage='symbolic_sensitivity',parameter=ip+1,total=len(self.params))
            f=ng.BilinearForm(self.fes);f+=integrand.Diff(p).Compile()*ng.dx(definedon=self.moving_region,bonus_intorder=6);self.partial.append(f)
        self.physical_B=ng.CF((-(self.invFt*ng.grad(self.u))[1],(self.invFt*ng.grad(self.u))[0]))
        # Fixed source norm for convergence comparisons: physical source is rotated but equal strength.
        old=self.u.vec.FV().NumPy().copy();self.u.vec[:]=0;self.form.Apply(self.u.vec,self.res)
        self.res_scale=float(np.linalg.norm(self.res.FV().NumPy()[self.free]));self.u.vec.FV().NumPy()[:]=old
        assert self.res_scale>0

    def quality(self,theta):
        d=np.asarray(theta)-self.base
        disp=np.einsum('i,ivk->vk',np.cos(d)-1,self.A)+np.einsum('i,ivk->vk',np.sin(d),self.C)
        old=self.vertices[self.cells];new=(self.vertices+disp)[self.cells]
        J0=np.stack((old[:,0]-old[:,2],old[:,1]-old[:,2]),axis=-1);J1=np.stack((new[:,0]-new[:,2],new[:,1]-new[:,2]),axis=-1)
        F=J1@np.linalg.inv(J0);det=np.linalg.det(F);sv=np.linalg.svd(F,compute_uv=False)
        return dict(min_det=float(det.min()),max_det=float(det.max()),max_relative_condition=float((sv[:,0]/sv[:,1]).max()),max_angle_from_base_deg=float(np.max(abs(np.rad2deg(d)))))

    def set_theta(self,theta,check=True):
        theta=np.asarray(theta,dtype=float)
        if theta.shape!=(len(self.base),) or not np.all(np.isfinite(theta)):raise ValueError('Wrong physical angle vector')
        if check:layout(self.config,np.rad2deg(theta))
        q=self.quality(theta)
        if check and (q['min_det']<.3 or q['max_relative_condition']>8):raise ValueError('Mesh map rejected by determinant/condition quality gate: '+str(q))
        for p,a in zip(self.params,theta):p.Set(float(a))
        self.theta=theta.copy();return q

    def solve_state(self,theta,label='',cold=False):
        quality=self.set_theta(theta);self.inverse=None;t=time.perf_counter()
        if cold:self.u.vec[:]=0
        old0=self.u.vec.FV().NumPy().copy();self.u.vec[:]=0;self.form.Apply(self.u.vec,self.res);scale=float(np.linalg.norm(self.res.FV().NumPy()[self.free]));self.u.vec.FV().NumPy()[:]=old0
        hist=[];roundoff=None;strict=self.config['numerics']['nonlinear_relative_residual']
        for it in range(self.config['numerics']['max_iterations']):
            self.form.Apply(self.u.vec,self.res);norm=float(np.linalg.norm(self.res.FV().NumPy()[self.free]));rel=norm/scale
            hist.append(dict(iteration=it,relative_residual=rel));status(stage='state_solve',label=label,Newton_iteration=it,relative_residual=rel)
            if rel<strict:break
            status(stage='state_solve',substage='Newton_factorization',label=label,Newton_iteration=it,relative_residual=rel);self.form.AssembleLinearization(self.u.vec);inv=self.form.mat.Inverse(self.fes.FreeDofs(),inverse='sparsecholesky');step=self.u.vec.CreateVector();step.data=inv*self.res
            before=self.u.vec.FV().NumPy().copy();alpha=1.
            if rel<=CEILING:
                J0,m0,B0=self.metrics();repeats=[]
                for unused in range(2):self.form.Apply(self.u.vec,self.tmp);repeats.append(float(np.linalg.norm(self.tmp.FV().NumPy()[self.free]))/scale)
                self.u.vec.FV().NumPy()[:]=before-step.FV().NumPy();self.form.Apply(self.u.vec,self.tmp);newrel=float(np.linalg.norm(self.tmp.FV().NumPy()[self.free]))/scale
                J1,m1,B1=self.metrics()
                d=dict(strict_target=strict,before_relative_residual=rel,corrected_relative_residual=newrel,recomputed_relative_residuals=repeats,correction_relative=float(np.linalg.norm(step.FV().NumPy()[self.free])/max(np.linalg.norm(before[self.free]),1e-300)),ROI_vector_change_relative=float(np.max(np.linalg.norm(B1-B0,axis=1))/m0['mean_B_T']),CV_change_ppm=abs(m1['RMS_ppm']-m0['RMS_ppm']),objective_change_relative=abs(J1-J0)/max(abs(J0),1e-300),limits=LIMITS,residual_cap=CEILING)
                if accept_roundoff(d):
                    roundoff=d
                    if newrel<rel:rel=newrel
                    else:self.u.vec.FV().NumPy()[:]=before
                    break
                self.u.vec.FV().NumPy()[:]=before
            for j in range(20):
                self.u.vec.FV().NumPy()[:]=before-alpha*step.FV().NumPy();self.form.Apply(self.u.vec,self.tmp)
                if np.linalg.norm(self.tmp.FV().NumPy()[self.free])<norm*(1-1e-4*alpha):break
                alpha*=.5
            else:self.u.vec.FV().NumPy()[:]=before;raise RuntimeError('Nonlinear backtracking failed')
            hist[-1]['step']=alpha
        else:raise RuntimeError('Nonlinear solve iteration limit')
        return dict(nonlinear_solve_s=time.perf_counter()-t,Newton_updates=len(hist)-1,history=hist,final_relative_residual=rel,cold_start=cold,mesh_quality=quality,strict_residual_target_met=rel<strict,roundoff_limited_accepted=roundoff is not None and rel>=strict,roundoff_evidence=roundoff)

    def metrics(self):
        vectors=(self.G@self.u.vec.FV().NumPy()).reshape((-1,2));J,m=value_and_derivative(vectors,self.weights,**self.objective_kwargs)
        center=(self.Gcenter@self.u.vec.FV().NumPy()).reshape(2);m.update(center_Bx_Bz_T=center.tolist(),center_Bmag_T=float(np.linalg.norm(center)),sampled_p2p_mean_ppm=float(np.ptp(np.linalg.norm(vectors,axis=1))/m['mean_B_T']*1e6))
        return J,m,vectors

    def objective_rhs(self,vectors,mean_only=False):
        b=np.linalg.norm(vectors,axis=1);w=self.weights;mean=float(w@b)
        if mean<=0 or np.any(b==0):raise FloatingPointError('Undefined norm derivative')
        if mean_only:db=w
        else:
            xy=(self.coordinates_mm-np.array(self.config['ROI']['center_mm']))*.001
            xy-=w@xy;v=b-mean;g=np.linalg.solve(xy.T@(w[:,None]*xy),xy.T@(w*v));slope=xy@g;res=v-slope
            lam=self.config['ROI']['slope_weight'];N=float(w@(res*res+lam*slope*slope))
            db=2*w*((res+lam*slope)/mean**2-N/mean**3)
        q=(db[:,None]*vectors/b[:,None]).ravel()
        rhs=self.u.vec.CreateVector();rhs.FV().NumPy()[:]=self.G.T@q;return rhs

    def gradient(self,vectors=None,tangents=False):
        if vectors is None:_,_,vectors=self.metrics()
        status(stage='sensitivity',substage='tangent_factorization');t=time.perf_counter();self.form.AssembleLinearization(self.u.vec);self.inverse=self.form.mat.Inverse(self.fes.FreeDofs(),inverse='sparsecholesky');factor_s=time.perf_counter()-t
        t=time.perf_counter();rhs=self.objective_rhs(vectors);mrhs=self.objective_rhs(vectors,True);adj=self.u.vec.CreateVector();madj=self.u.vec.CreateVector();adj.data=self.inverse*rhs;madj.data=self.inverse*mrhs;adjoint_s=time.perf_counter()-t
        grad=[];mg=[];partials=[];tgrad=[];t=time.perf_counter()
        for f in self.partial:
            rp=self.u.vec.CreateVector();f.Apply(self.u.vec,rp);partials.append(rp)
            grad.append(-float(ng.InnerProduct(adj,rp)));mg.append(-float(ng.InnerProduct(madj,rp)))
            if tangents:
                du=self.u.vec.CreateVector();du.data=-self.inverse*rp;tgrad.append(float(ng.InnerProduct(rhs,du)))
        return np.asarray(grad),dict(factor_s=factor_s,adjoint_s=adjoint_s,shape_partial_and_contraction_s=time.perf_counter()-t,mean_gradient_per_rad=mg,tangent_gradient=tgrad,adjoint_tangent_max_abs=float(np.max(abs(np.array(grad)-tgrad))) if tangents else None),partials

    def evaluate(self,theta,label='',want_gradient=True,cold=False):
        status(stage='evaluation_started',label=label,evaluation=self.eval_count+1);t=time.perf_counter();state=self.solve_state(theta,label,cold);tr=time.perf_counter();J,m,Bv=self.metrics();roi_s=time.perf_counter()-tr
        gradient,gtime,_=self.gradient(Bv) if want_gradient else (None,{},None)
        self.eval_count+=1
        record=dict(utc=utc(),label=label,epoch=self.epoch,evaluation=self.eval_count,angles_rad=np.asarray(theta).tolist(),angles_deg=np.rad2deg(theta).tolist(),**m,state=state,timing_s=dict(state_s=state['nonlinear_solve_s'],ROI_s=roi_s,**gtime,total_s=time.perf_counter()-t),gradient_per_rad=None if gradient is None else gradient.tolist(),mesh_sha256=self.mesh_sha,base_angles_rad=self.base.tolist())
        self.last=record
        atomic_json(ROOT/'results'/('evaluation_record_'+str(time.time_ns())+'.json'),record)
        with (ROOT/'results/shape_evaluations.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(record)+'\n');f.flush()
        emit('shape_evaluation',**record)
        status(stage='evaluation_complete',**{k:v for k,v in record.items() if k not in ('utc','state')});return J,gradient,record

    def save_checkpoint(self,name,record=None):
        target=ROOT/'checkpoints'/name;target.mkdir(exist_ok=True,parents=True);self.u.Save(str(target/'solution.sol'))
        payload=dict(record=self.last if record is None else record,mesh_path=self.mesh_path,mesh_sha256=self.mesh_sha,base_angles_rad=self.base.tolist(),angles_rad=self.theta.tolist(),solution_sha256=hashlib.sha256((target/'solution.sol').read_bytes()).hexdigest(),representation='Reference H1 coefficients; physical gradient uses F inverse transpose, not raw reference gradient')
        atomic_json(target/'checkpoint.json',payload);return payload
