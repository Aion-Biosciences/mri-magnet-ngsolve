"""Discrete nonlinear adjoint for the exact 10-coefficient / 49-line face.

Reference-mesh pullback T(r,z)=(r,z+d(r,z)); d=0 in the ROI, magnet,
back face and far field. No remeshing occurs along a derivative path.
Every objective evaluation retains the native fixed physical quadrature.
"""
import os
os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1'
import time,json
import numpy as np
from scipy.interpolate import BSpline
from scipy.sparse import csr_matrix
import ngsolve as ng
import axisym as a
from shape_safety import inspect_shape,ShapeSafetyError

def face_map():
    cfg=json.loads((a.BASE/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json').read_text())['parameterization']
    raw=np.zeros((12,10));raw[0,0]=raw[1,0]=1
    for i in range(1,10):raw[i+1,i]=1
    return np.asarray(cfg['render_u']),BSpline(cfg['knot_vector_u'],raw,3)(cfg['render_u'])

def point_matrices(mesh,fes,r,z):
    rr=[];cc=[];vr=[];vz=[]
    for k,(x,y) in enumerate(zip(r,z)):
        mp=mesh(float(x),float(y));eid=ng.ElementId(ng.VOL,mp.nr);fe=fes.GetFE(eid)
        shape=np.array(fe.CalcShape(*mp.pnt));ds=np.array(fe.CalcDShape(*mp.pnt))
        pts=np.array([mesh[v].point for v in mesh[eid].vertices]);jac=np.column_stack((pts[0]-pts[2],pts[1]-pts[2]));ds=ds@np.linalg.inv(jac)
        ids=np.array(fes.GetDofNrs(eid));keep=ids>=0
        rr.extend([k]*sum(keep));cc.extend(ids[keep]);vr.extend((-x*ds[:,1])[keep]);vz.extend((2*shape+x*ds[:,0])[keep])
    shape=(len(r),fes.ndof)
    return csr_matrix((vr,(rr,cc)),shape=shape),csr_matrix((vz,(rr,cc)),shape=shape)

class Model:
    def __init__(self,h=1,order=3,L=3.84,n=24,tol=1e-11,steel_law=None,case_name='D80_H25_flat'):
        ts=time.perf_counter();self.steel_law=steel_law;self.n=n;self.case=a.BASE/'inputs'/case_name;self.mesh,self.ref=a.geometry(self.case,L,h,order=order);self.h=h;self.order=order;self.L=L;self.tol=tol
        self.radius_mm=float(self.ref['radius_mm']);self.H_mm=float(self.ref['H_mm']);self.initial_thickness_mm=float(self.ref.get('initial_pole_thickness_mm',5.));self.back_z_mm=-self.initial_thickness_mm
        self.fes=ng.H1(self.mesh,order=order,dirichlet='outer');self.g=ng.GridFunction(self.fes);self.free=np.array(self.fes.FreeDofs(),bool)
        self.dspace=ng.H1(self.mesh,order=1);self.pars=[ng.Parameter(0) for _ in range(10)];self.shapes=[];self.u49,self.M49=face_map()
        for j in range(10):
            gf=ng.GridFunction(self.dspace)
            for vtx in self.mesh.vertices:
                r,z=vtx.point;back_m=self.back_z_mm*.001;thickness_m=self.initial_thickness_mm*.001;f=max(0.,min((z-back_m)/thickness_m,1-z/.012)) if z>=back_m else 0.
                val=np.interp(r/(.001*self.radius_mm),self.u49,self.M49[:,j],left=self.M49[0,j],right=0.)*.001*f
                gf.vec[self.dspace.GetDofNrs(vtx)[0]]=val
            self.shapes.append(gf)
        self.disp=ng.GridFunction(self.dspace);self.direction=ng.GridFunction(self.dspace);self.theta=ng.Parameter(0.)
        self.shape_vectors=np.array([s.vec.FV().NumPy().copy() for s in self.shapes]).T
        self.d=self.disp+self.theta*self.direction;self.dd=ng.grad(self.disp)+self.theta*ng.grad(self.direction);self.det=1+self.dd[1]
        ctr=np.array([np.mean([self.mesh[v].point for v in el.vertices],axis=0) for el in self.mesh.Elements()]);mp=self.mesh(ctr[:,0],ctr[:,1]);self.det_basis=np.array([np.asarray(ng.grad(s)[1](mp)) for s in self.shapes]).T
        bh,mur,hc=a.material_data(self.case/'initial_model.fem');curve=a.make_curve(bh);sp=BSpline.from_power_basis(curve,bc_type='natural');self.spline=ng.BSpline(4,sp.t.tolist(),sp.c.tolist());self.bh=bh;self.end_slope=float(curve(bh[-1,0],1));self.mur=mur;self.hc=hc
        u,v=self.fes.TnT();self.form=ng.BilinearForm(self.fes,symmetric=True);self.form+=self.eq(u,v).Compile()*ng.dx(bonus_intorder=4)
        self.res=self.g.vec.CreateVector();self.tmp=self.g.vec.CreateVector();self.delta=self.g.vec.CreateVector()
        self.form.Apply(self.g.vec,self.res);self.rscale=np.linalg.norm(self.res.FV().NumPy()[self.free])
        self.data=np.genfromtxt(self.case/f'femm_{n}.csv',names=True,delimiter=',');self.w=self.data['weight_mm3'];self.w=self.w/self.w.sum()
        self.X=np.c_[np.ones(len(self.w)),self.data['z_mm']*.001-self.H_mm*.001];self.proj=np.linalg.solve(self.X.T@(self.w[:,None]*self.X),self.X.T*self.w)
        self.Pr,self.Pz=point_matrices(self.mesh,self.fes,self.data['r_mm']*.001,self.data['z_mm']*.001)
        _,self.Cz=point_matrices(self.mesh,self.fes,[0.],[self.H_mm*.001]);self.current=np.zeros(10);self.setup_s=time.perf_counter()-ts
        # Prove exact evaluator agrees with NGSolve on arbitrary coefficients.
        rng=np.random.default_rng(817);self.g.vec.FV().NumPy()[:]=rng.normal(size=self.fes.ndof)
        native=np.asarray(a.B(self.g)(self.mesh(self.data['r_mm']*.001,self.data['z_mm']*.001)))
        calc=np.c_[self.Pr@self.g.vec.FV().NumPy(),self.Pz@self.g.vec.FV().NumPy()]
        self.evaluator_error=float(np.max(abs(calc-native))/np.max(abs(native)));assert self.evaluator_error<1e-12
        self.g.vec[:]=0

    def Bp(self,u):
        uz=ng.grad(u)[1]/self.det;ur=ng.grad(u)[0]-self.dd[0]*uz
        return ng.CF((-ng.x*uz,2*u+ng.x*ur))

    def eq(self,u,v):
        bu=self.Bp(u);bv=self.Bp(v);mag=ng.sqrt(bu*bu+1e-24)
        Hs=ng.IfPos(mag-self.bh[-1,0],self.bh[-1,1]+self.end_slope*(mag-self.bh[-1,0]),self.spline(mag))
        if self.steel_law is not None:Hs=self.steel_law.cf(mag)
        nu=self.mesh.MaterialCF({'steel':Hs/mag,'magnet':1/(a.MU0*self.mur)},default=1/a.MU0)
        source=self.mesh.MaterialCF({'magnet':self.hc},default=0)
        return a.MU0*ng.x*self.det*(nu*bu*bv-source*bv[1])

    def solve(self,p,zero=False):
        ts=time.perf_counter();p=np.asarray(p)
        safety=inspect_shape(p,self.M49,self.u49,self.det_basis,R=self.radius_mm,H=self.H_mm,back_z_mm=self.back_z_mm)
        if safety['action']!='solve':raise ShapeSafetyError(safety)
        self.current=p.copy()
        self.disp.vec.FV().NumPy()[:]=self.shape_vectors@p
        if zero:self.g.vec[:]=0
        # Exact elementwise determinant for the P1 vertical displacement.
        dvals=1+self.det_basis@p
        if dvals.min()<=0:raise ValueError('Inverted or zero-thickness mesh; topology change unsupported')
        hist=[]
        for k in range(40):
            self.form.Apply(self.g.vec,self.res);rn=np.linalg.norm(self.res.FV().NumPy()[self.free]);hist.append(float(rn/self.rscale))
            if rn/self.rscale<self.tol:break
            self.form.AssembleLinearization(self.g.vec);inv=self.form.mat.Inverse(self.fes.FreeDofs(),inverse='sparsecholesky');self.delta.data=inv*self.res;old=self.g.vec.FV().NumPy().copy();alpha=1.
            for _ in range(18):
                self.g.vec.FV().NumPy()[:]=old-alpha*self.delta.FV().NumPy();self.form.Apply(self.g.vec,self.tmp)
                if np.linalg.norm(self.tmp.FV().NumPy()[self.free])<rn*(1-1e-4*alpha):break
                alpha*=.5
            else:raise RuntimeError('line search failed')
        else:raise RuntimeError('Newton failed')
        vec=self.g.vec.FV().NumPy();br=self.Pr@vec;bz=self.Pz@vec;m=np.hypot(br,bz);C=abs(float((self.Cz@vec)[0]))
        if not np.isfinite(C) or C<=0:raise ValueError('Nonpositive/nonfinite normalization; no positive field floor is imposed')
        coef=self.proj@m;e=m-self.X@coef;J=1e8*(self.w@e**2)/C**2
        self.fields=(br,bz,m,C,e);self.metrics={'J':float(J),'rms_ppm':float(100*np.sqrt(J)),'center_T':C,'gradient_T_m':float(coef[1]),'min_thickness_mm':float((self.initial_thickness_mm+self.M49@p).min()),'min_det':float(dvals.min()),'iterations':hist,'solve_s':time.perf_counter()-ts}
        return self.metrics.copy()

    def adjoints(self):
        ts=time.perf_counter();br,bz,m,C,e=self.fields;J=self.metrics['J']
        def pull(q):return self.Pr.T@(q*br/m)+self.Pz.T@(q*bz/m)
        cgrad=np.sign(float((self.Cz@self.g.vec.FV().NumPy())[0]))*self.Cz.toarray().ravel();jgrad=pull(2e8*self.w*e/C**2)-2*J/C*cgrad;ggrad=pull(self.proj[1])
        self.form.AssembleLinearization(self.g.vec);inv=self.form.mat.Inverse(self.fes.FreeDofs(),inverse='sparsecholesky');factor_s=time.perf_counter()-ts;rows={};solve_times={}
        for name,rhs in [('J',jgrad),('center_T',cgrad),('gradient_T_m',ggrad)]:
            tt=time.perf_counter();b=self.g.vec.CreateVector();b.FV().NumPy()[:]=-rhs;adj=ng.GridFunction(self.fes);adj.vec.data=inv*b;gr=[]
            dlag=self.eq(self.g,adj).Diff(self.theta,ng.CF(1)).Compile()*ng.dx(bonus_intorder=4)
            for shape in self.shapes:
                self.direction.vec.data=shape.vec
                gr.append(float(ng.Integrate(dlag,self.mesh)))
            rows[name]=gr;solve_times[name]=time.perf_counter()-tt
        return rows,{'factor_s':factor_s,'adjoint_and_contractions_s':solve_times,'total_s':time.perf_counter()-ts}

if __name__=='__main__':
    dest=a.BASE/'adjoint';dest.mkdir(exist_ok=True);m=Model();out=m.solve(np.zeros(10));print(out,flush=True);grad,t=m.adjoints();print(grad,flush=True);print(t,flush=True)
    (dest/'first_gradient.json').write_text(json.dumps({'metrics':out,'gradient':grad,'times':t,'setup_s':m.setup_s,'evaluator_error':m.evaluator_error},indent=2))
