"""Four rigid-body angle derivatives on a fixed reference tetrahedral mesh.

Pullback of the full scalar-potential residual: det(F), F^-T grad(phi),
F^-T grad(v) and rotated Br. Fixed steel/main/ROI/outer vertices; FP64.
The central-plane objective is provisional, not a prescribed volume ROI.
"""
import os,time
ANGLE_ENTRY=time.perf_counter()
for key in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[key]='1'
import argparse,json,sys,traceback
from pathlib import Path
import numpy as np
import ngsolve as ng
from ngsolve.krylovspace import CGSolver
from benchmark import Benchmark,ROOT,dump,utc,MU0
sys.path.insert(0,str(ROOT/'inputs_2d'))
from case_spec import layout

class ShapeBenchmark(Benchmark):
    def create_cg(self,matrix,**kwargs):return CGSolver(matrix,**kwargs)
    def prepare_shape(self):
        with self.timed('deformation_basis_setup'):
            mesh=self.mesh;nv=mesh.nv;self.vertices=np.array([v.point for v in mesh.vertices]);els=list(mesh.Elements(ng.VOL));self.elements=els
            tet=np.array([[v.nr for v in e.vertices] for e in els]);self.tet=tet
            assert tet.shape==(mesh.ne,4)
            members={name:set() for name in mesh.GetMaterials()}
            for e in els:members[e.mat].update(v.nr for v in e.vertices)
            fixed=set()
            for n in ['steel','mag_left','mag_right','air_roi','air_far']:fixed.update(members[n])
            self.fixed_vertices=np.array(sorted(fixed),dtype=int)
            p1=ng.H1(mesh,order=1);assert p1.ndof==nv
            dofs=np.array([p1.GetDofNrs(v)[0] for v in mesh.vertices]);self.p1=p1;self.basis=[];self.basis_nodes=[]
            self.params=[ng.Parameter(0.) for i in range(4)];disp=[ng.CF(0.) for j in range(3)];dispgrad=[[ng.CF(0.) for k in range(3)] for j in range(3)]
            a0=np.radians(self.config['angles_deg']);self.angles0=a0
            for i,(cx,cz,size,theta) in enumerate(zip(self.config['centers_x_mm'],self.config['centers_z_mm'],self.config['sizes_mm'],a0)):
                rel=self.vertices-np.array([cx*.001,0,cz*.001]);rx,ry,rz=rel.T
                local=np.c_[np.cos(theta)*rx+np.sin(theta)*rz,ry,-np.sin(theta)*rx+np.cos(theta)*rz]
                dist=np.linalg.norm(np.maximum(np.abs(local)-[size*.0005,.03,size*.0005],0),axis=1)
                q=np.clip(dist/.003,0,1);weight=1-3*q*q+2*q*q*q
                weight[self.fixed_vertices]=0
                for j in range(4):
                    if j!=i:weight[list(members[f'mag_inner_{j}'])]=0
                weight[list(members[f'mag_inner_{i}'])]=1
                radial=weight[:,None]*np.c_[rx,np.zeros(nv),rz];tangent=weight[:,None]*np.c_[-rz,np.zeros(nv),rx]
                self.basis_nodes.append((radial,tangent));pair=[]
                for nodes in [radial,tangent]:
                    fields=[]
                    for j in range(3):
                        g=ng.GridFunction(p1);g.vec.FV().NumPy()[dofs]=nodes[:,j];fields.append(g)
                    pair.append(fields)
                self.basis.append(pair)
                for j in range(3):
                    disp[j]+=(ng.cos(self.params[i])-1)*pair[0][j]+ng.sin(self.params[i])*pair[1][j]
                    for k in range(3):dispgrad[j][k]+=(ng.cos(self.params[i])-1)*ng.grad(pair[0][j])[k]+ng.sin(self.params[i])*ng.grad(pair[1][j])[k]
            self.disp=ng.CF(tuple(disp));dF=ng.CF(tuple(dispgrad[i][j] for i in range(3) for j in range(3)),dims=(3,3))
            self.F=ng.Id(3)+dF;self.detF=ng.Det(self.F);self.iFT=ng.Inv(self.F).trans
            nonzero=np.zeros(nv,bool)
            for a,b in self.basis_nodes:nonzero|=np.any(a!=0,axis=1)|np.any(b!=0,axis=1)
            active=np.any(nonzero[tet],axis=1)
            for k,e in enumerate(els):
                if e.mat in ['steel','mag_left','mag_right','air_roi','air_far']:assert not active[k],('fixed material moved',e.mat)
            self.active_np=active;self.active=ng.BitArray(mesh.ne);self.active[:]=False
            self.fixed_linear=ng.BitArray(mesh.ne);self.fixed_linear[:]=False
            for k,e in enumerate(els):
                self.active[k]=bool(active[k]);self.fixed_linear[k]=bool(not active[k] and e.mat!='steel')
            verts=self.vertices[tet];self.invJ=np.linalg.inv(np.transpose(verts[:,:3]-verts[:,3,None,:],(0,2,1)))
            # Fixed air ROI cells give exactly zero direct shape derivative of J and G.
            for p in self.points:assert not active[int(p['nr'])]
            self.mr=mesh.MaterialCF({n:self.mur for n in self.geo['directions_xyz']},default=1.)
            directions={'mag_left':ng.CF((0,0,1)),'mag_right':ng.CF((0,0,-1))}
            for i in range(4):directions[f'mag_inner_{i}']=ng.CF((ng.cos(a0[i]+self.params[i]),0,ng.sin(a0[i]+self.params[i])))
            self.rotBr=mesh.MaterialCF({n:self.config['Br_T']*v for n,v in directions.items()},default=ng.CF((0,0,0)))
            self.a=self.shape_form();self.pre=ng.Preconditioner(self.a,'bddc');self.a_only=self.shape_form()
            self.derivative_forms=[]
            du=self.iFT*ng.grad(self.phi);dv=self.iFT*ng.grad(self.v)
            expression=self.detF*(self.mr*du*dv-self.rotBr/MU0*dv)
            for p in self.params:
                f=ng.LinearForm(self.fes);f+=expression.Diff(p).Compile()*ng.dx(definedonelements=self.active,bonus_intorder=2);self.derivative_forms.append(f)
        self.delta_angles=np.zeros(4);self.source_norm=self.model['source_norm']
        info={'active_tetrahedra':int(active.sum()),'total_tetrahedra':mesh.ne,'deformation_order':1,'rigid_rotation_inside_magnets':True,'fixed_materials':['steel','mag_left','mag_right','air_roi','air_far'],'max_angle_change_per_reference_rad':.08,'method':'Exact sin/cos nodal rotation + local P1 air extension. Reference-domain F^-T/det pullback and rotated Br. Steel tangent remains fully nonlinear.'}
        dump(self.out/'deformation.json',info);self.emit('deformation_prepared',**info)
        r=self.phi.vec.CreateVector();s=r.CreateVector();self.a.Apply(self.phi.vec,r);self.split.Apply(self.phi.vec,s)
        diff=float(np.linalg.norm((r.FV().NumPy()-s.FV().NumPy())[self.free])/self.source_norm)
        assert diff<1e-12,diff;self.emit('reference_residual_reproduced',scaled_difference=diff)
    def shape_form(self):
        u,v=self.u,self.v;du=ng.grad(u);dv=ng.grad(v);a=ng.BilinearForm(self.fes,symmetric=True)
        a+=((self.mr*du*dv-self.br/MU0*dv).Compile())*ng.dx(definedonelements=self.fixed_linear,bonus_intorder=2)
        qu=self.iFT*du;qv=self.iFT*dv
        a+=(self.detF*(self.mr*qu*qv-self.rotBr/MU0*qv)).Compile()*ng.dx(definedonelements=self.active,bonus_intorder=2)
        h=ng.sqrt(du*du+1e-16)
        a+=((self.inv.cf(h)/(MU0*h))*du*dv).Compile()*ng.dx(definedon=self.mesh.Materials('steel'),bonus_intorder=2)
        return a
    def set_angles(self,delta):
        delta=np.asarray(delta,dtype=float);assert delta.shape==(4,) and np.all(np.isfinite(delta))
        if np.max(abs(delta))>.08:raise ValueError('Reference rotation trust region exceeded; remesh/rebase required')
        plan=layout(self.config['source_config'],np.degrees(self.angles0+delta).tolist(),self.config['centers_z_mm'],self.config['centers_x_mm'])
        if plan['minimum_clearance_mm']<.02:raise ValueError('Collision clearance below .02 mm')
        disp=np.zeros_like(self.vertices)
        for t,(a,b) in zip(delta,self.basis_nodes):disp+=(np.cos(t)-1)*a+np.sin(t)*b
        assert np.max(abs(disp[self.fixed_vertices]))==0
        dt=disp[self.tet];DF=np.einsum('eij,ejk->eik',np.transpose(dt[:,:3]-dt[:,3,None,:],(0,2,1)),self.invJ)
        F=np.eye(3)+DF;det=np.linalg.det(F);cond=np.linalg.cond(F[self.active_np]);mindet=float(det.min())
        if mindet<.4 or np.max(cond)>4:raise ValueError('Unsafe deformed mesh quality')
        for p,t in zip(self.params,delta):p.Set(float(t))
        self.delta_angles=delta.copy();self.quality={'minimum_detF':mindet,'maximum_condF':float(np.max(cond)),'minimum_clearance_mm':plan['minimum_clearance_mm']}
        return self.quality
    def solve(self,delta,initial='reference',state=None):
        begin=time.perf_counter();before=dict(self.times);self.set_angles(delta)
        if initial=='cold':self.phi.vec[:]=0
        elif initial=='reference':self.phi.vec.FV().NumPy()[:]=self.base
        elif state is not None:self.phi.vec.FV().NumPy()[:]=state
        else:raise ValueError('Explicit initial state required')
        r=self.phi.vec.CreateVector();tmp=r.CreateVector();hist=[];refresh_count=0;cg_total=0;force=False
        for it in range(35):
            with self.timed('forward_residual'):self.a.Apply(self.phi.vec,r)
            norm=float(np.linalg.norm(r.FV().NumPy()[self.free]));rel=norm/self.source_norm
            if rel<1e-12:break
            refresh=(it%2==0) or force
            with self.timed('forward_tangent_BDDC' if refresh else 'forward_tangent_reuse'):
                form=self.a if refresh else self.a_only;form.AssembleLinearization(self.phi.vec);K=form.mat
            if refresh:refresh_count+=1
            tol=min(1e-4,max(1e-12,.1*rel))
            with self.timed('forward_CG'):
                cg=self.create_cg(K,pre=self.pre.mat,tol=tol,maxiter=900,printrates=False);d=cg.Solve(r);cg_total+=cg.iterations
                tmp.data=K*d-r;lrel=float(np.linalg.norm(tmp.FV().NumPy()[self.free])/norm)
            if lrel>max(1e-8,10*tol):raise RuntimeError(f'Linear residual {lrel}')
            force=cg.iterations>160;old=self.phi.vec.FV().NumPy().copy();alpha=1.
            for ls in range(18):
                self.phi.vec.FV().NumPy()[:]=old-alpha*d.FV().NumPy()
                with self.timed('forward_line_search_residual'):self.a.Apply(self.phi.vec,tmp)
                if np.linalg.norm(tmp.FV().NumPy()[self.free])<norm*(1-1e-4*alpha):break
                alpha*=.5
            else:raise RuntimeError('Newton line search failed')
            row={'Newton':it+1,'rel_before':rel,'alpha':alpha,'CG':cg.iterations,'linear_residual':lrel,'BDDC_refresh':refresh};hist.append(row)
            self.emit('Newton_update',delta_rad=delta.tolist() if hasattr(delta,'tolist') else list(delta),**row)
        else:raise RuntimeError('Newton limit')
        with self.timed('objective_ROI'):
            coeff=self.phi.vec.FV().NumPy().copy();J,rhs,B=self.objective_gradient(coeff);metrics=self.metrics(B)
        out={'delta_angles_rad':np.asarray(delta).tolist(),'angles_deg':np.degrees(self.angles0+delta).tolist(),'initial_state':initial,'J':J,**metrics,'nonlinear_residual':rel,'Newton_updates':len(hist),'CG_total':cg_total,'BDDC_refreshes':refresh_count,'history':hist,'quality':self.quality,'wall_s':time.perf_counter()-begin,'timing_s':{k:v-before.get(k,0.) for k,v in self.times.items() if v-before.get(k,0.)>0}}
        self.emit('forward_complete',**{k:v for k,v in out.items() if k not in ['history','timing_s']})
        return out,coeff,rhs
    def gradient(self,rhs,repeat_derivatives=1):
        start=time.perf_counter();before=dict(self.times)
        with self.timed('adjoint_final_tangent_BDDC'):self.a.AssembleLinearization(self.phi.vec)
        b=self.phi.vec.CreateVector();b.FV().NumPy()[:]=rhs;b.FV().NumPy()[~self.free]=0
        with self.timed('adjoint_CG'):
            cg=self.create_cg(self.a.mat,pre=self.pre.mat,tol=1e-12,maxiter=900,printrates=False);lam=cg.Solve(b)
            tmp=b.CreateVector();tmp.data=self.a.mat*lam-b
            rel=float(np.linalg.norm(tmp.FV().NumPy()[self.free])/np.linalg.norm(b.FV().NumPy()[self.free]))
        assert rel<1e-8;g=[];dr=[];timings=[]
        for i,f in enumerate(self.derivative_forms):
            samples=[]
            for k in range(repeat_derivatives):
                t=time.perf_counter()
                with self.timed('four_residual_shape_material_derivatives'):f.Assemble()
                samples.append(time.perf_counter()-t)
            vec=f.vec.FV().NumPy().copy();vec[~self.free]=0;dr.append(vec);g.append(-float(lam.FV().NumPy()@vec));timings.append(samples)
        self.last_derivatives=np.asarray(dr);self.adjoint=lam.FV().NumPy().copy();self.last_rhs=rhs.copy()
        out={'gradient_per_rad':g,'adjoint_residual':rel,'adjoint_CG_iterations':cg.iterations,'derivative_samples_s':timings,'wall_s':time.perf_counter()-start,'timing_s':{k:v-before.get(k,0.) for k,v in self.times.items() if v-before.get(k,0.)>0},'direct_ROI_shape_term':0.,'includes_shape_and_Br_rotation':True}
        self.emit('four_angle_gradient',**out);return out
    def residual_direction_check(self,d,h=1e-5):
        zero=self.delta_angles.copy();r=self.phi.vec.CreateVector();vec=[]
        for sign in [1,-1]:
            self.set_angles(zero+sign*h*d);self.a.Apply(self.phi.vec,r);vec.append(r.FV().NumPy().copy())
        self.set_angles(zero);fd=(vec[0]-vec[1])/(2*h);ad=d@self.last_derivatives
        rel=float(np.linalg.norm((fd-ad)[self.free])/np.linalg.norm(ad[self.free]));assert rel<1e-5,rel
        out={'h_rad':h,'direction':d.tolist(),'relative_error':rel};self.emit('residual_derivative_check',**out);return out
    def native_pullback_check(self):
        delta=np.array([.003,-.002,.001,-.0025]);self.set_angles(delta)
        r=self.phi.vec.CreateVector();s=r.CreateVector();self.a.Apply(self.phi.vec,r)
        nodes=np.zeros_like(self.vertices)
        for t,(a,b) in zip(delta,self.basis_nodes):nodes+=(np.cos(t)-1)*a+np.sin(t)*b
        vf=ng.VectorH1(self.mesh,order=1);deformation=ng.GridFunction(vf)
        for j in range(3):
            dofs=np.array([deformation.components[j].space.GetDofNrs(v)[0] for v in self.mesh.vertices]);deformation.components[j].vec.FV().NumPy()[dofs]=nodes[:,j]
        oldbr=self.br;self.br=self.rotBr;native=self.form('split');self.br=oldbr
        try:
            self.mesh.SetDeformation(deformation);native.Apply(self.phi.vec,s)
        finally:self.mesh.UnsetDeformation()
        err=float(np.linalg.norm((r.FV().NumPy()-s.FV().NumPy())[self.free])/self.source_norm)
        self.set_angles(np.zeros(4));assert err<1e-11,err
        result={'delta_angles_rad':delta.tolist(),'native_deformed_mesh_vs_reference_pullback_residual_scaled_error':err,'mesh_connectivity_unchanged':True}
        self.emit('native_pullback_check',**result);return result

def close(b):
    b.stop.set();b.watchthread.join()
    mem=b.proc.memory_info();return {'peak_RSS_bytes':mem.peak_wset,'peak_private_bytes':mem.peak_pagefile}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--tag',required=True);ap.add_argument('--model',default='depth60_coarse_p2');ap.add_argument('--threads',type=int,default=8);ap.add_argument('--mode',choices=['prepare','validate','production','evaluate','benchmark'],default='validate');ap.add_argument('--delta',nargs=4,type=float,default=[0]*4);ap.add_argument('--cold',action='store_true');a=ap.parse_args()
    ng.SetNumThreads(a.threads);b=ShapeBenchmark(a)
    try:
        with ng.TaskManager():
            b.setup();b.make_roi();b.prepare_shape()
            if a.mode=='prepare':result={'complete':True,'preparation_only':True}
            else:
                base,state,rhs=b.solve(np.array(a.delta),initial='cold' if a.cold else 'reference')
                result={'complete':True,'base':base,'DOF':b.fes.ndof,'threads':a.threads,'gradient':None}
                if a.mode!='evaluate':
                    grad=b.gradient(rhs);result['gradient']=grad
                    np.savez_compressed(b.out/'adjoint_and_residual_derivatives.npz',adjoint=b.adjoint,derivatives=b.last_derivatives,rhs=b.last_rhs)
                    direction=np.array([.5,-.3,.7,-.4]);direction/=np.linalg.norm(direction)
                    if a.mode!='benchmark':result['residual_mixed_check']=b.residual_direction_check(direction)
                    if a.mode=='validate':
                        checks=[];g=np.array(grad['gradient_per_rad']);eps=.001
                        for i in range(4):
                            d=np.eye(4)[i];p,_,_=b.solve(eps*d,'reference');m,_,_=b.solve(-eps*d,'reference');fd=(p['J']-m['J'])/(2*eps)
                            rec={'component':i,'epsilon_rad':eps,'analytic':g[i],'FD':fd,'relative_error':abs(fd-g[i])/max(abs(g[i]),1e-12),'plus':p,'minus':m};checks.append(rec)
                            dump(b.out/'component_checks.json',checks);b.emit('objective_component_check',**{k:v for k,v in rec.items() if k not in ['plus','minus']})
                        result['component_checks']=checks;taylor=[];gd=float(g@direction)
                        for h in [.01,.005,.0025]:
                            p,_,_=b.solve(h*direction,'reference');m,_,_=b.solve(-h*direction,'reference');fd=(p['J']-m['J'])/(2*h)
                            taylor.append({'h_rad':h,'FD':fd,'analytic':gd,'relative_error':abs(fd-gd)/abs(gd),'Taylor_remainder':abs(p['J']-base['J']-h*gd),'plus':p,'minus':m});dump(b.out/'mixed_Taylor.json',taylor)
                        result['mixed_Taylor']=taylor
                    elif a.mode=='production':
                        h=.001;g=np.array(grad['gradient_per_rad']);p,_,_=b.solve(np.array(a.delta)+h*direction,'reference');m,_,_=b.solve(np.array(a.delta)-h*direction,'reference');fd=(p['J']-m['J'])/(2*h);gd=float(g@direction)
                        result['mixed_FD']={'h_rad':h,'FD':fd,'analytic':gd,'relative_error':abs(fd-gd)/abs(gd),'plus':p,'minus':m}
                b.set_angles(np.array(a.delta));b.phi.vec.FV().NumPy()[:]=state;b.phi.Save(str(b.out/'base.sol'));np.savez_compressed(b.out/'base_data.npz',coeff=state,rhs=rhs)
                result['timing_all_s']=dict(b.times)
            result['memory']=close(b);result['utc']=utc();result['module_entry_total_s']=time.perf_counter()-ANGLE_ENTRY
            cpu=b.proc.cpu_times();result['process_CPU_seconds']=cpu.user+cpu.system
            result['scope']='Forward+gradient timers exclude imports, mesh/FES/ROI/basis setup and final outputs; module total includes these but not interpreter startup or final JSON write. Saved mesh loaded; no new meshing.'
            dump(b.out/'result.json',result);b.emit('complete',DOF=b.fes.ndof)
    except BaseException as exc:
        close(b);dump(b.out/'failure.json',{'utc':utc(),'error':repr(exc),'timing_s':dict(b.times)});(b.out/'failure.log').write_text(traceback.format_exc());b.emit('failed',error=repr(exc));raise

if __name__=='__main__':main()
