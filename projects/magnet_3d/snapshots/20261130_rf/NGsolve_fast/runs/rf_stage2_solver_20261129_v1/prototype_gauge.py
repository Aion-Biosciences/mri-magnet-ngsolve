import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
import ngsolve as ng
from netgen.occ import Cylinder,Pnt,Vec,Glue,OCCGeometry,Z
import numpy as np,time
ng.SetNumThreads(1)
r=.0001;b=.0004;length=.0004;h=.00012;omega=2*np.pi*2e6;sig=5.8e7;mu=4*np.pi*1e-7;scale=r
coil=Cylinder(Pnt(0,0,0),Vec(0,0,1),r,length).mat('copper')
coil.faces.name='interface';coil.faces.Min(Z).name='port_high';coil.faces.Max(Z).name='port_low'
whole=Cylinder(Pnt(0,0,0),Vec(0,0,1),b,length)
whole.faces.name='outer'
air=(whole-coil).mat('air')
coil.maxh=h/2
mesh=ng.Mesh(OCCGeometry(Glue([coil,air])).GenerateMesh(maxh=h))
mesh.Curve(3)
print(mesh.ne,mesh.GetMaterials(),mesh.GetBoundaries(),flush=True)
H=ng.HCurl(mesh,order=2,nograds=True,complex=True,dirichlet='outer|port_high|port_low')
V=ng.H1(mesh,order=3,complex=True,definedon=mesh.Materials('copper'),dirichlet='port_high|port_low')
G=ng.H1(mesh,order=1,complex=True,dirichlet='outer|port_high|port_low')
F=H*V*G
(a,v,p),(t,q,s)=F.TnT()
k=sig
form=ng.BilinearForm(F,symmetric=True)
form+=1/(1j*omega*mu)*ng.curl(a)*ng.curl(t)*ng.dx
form+=sig*(a+scale*ng.grad(v))*(t+scale*ng.grad(q))*ng.dx('copper')
form+=k*scale*(a*ng.grad(s)+t*ng.grad(p))*ng.dx
f=ng.LinearForm(F);f.Assemble();form.Assemble()
sol=ng.GridFunction(F)
sol.components[1].Set(1/scale,definedon=mesh.Boundaries('port_high'))
rhs=f.vec.CreateVector();rhs.data=f.vec-form.mat*sol.vec
print('DOF',F.ndof,flush=True)
start=time.time();sol.vec.data+=form.mat.Inverse(F.FreeDofs(),inverse='umfpack')*rhs
print('solve',time.time()-start,flush=True)
res=f.vec.CreateVector();res.data=form.mat*sol.vec-f.vec
mask=np.array(list(F.FreeDofs()),dtype=bool)
print('res',np.linalg.norm(res.FV().NumPy()[mask])/np.linalg.norm(rhs.FV().NumPy()[mask]))
lift=ng.GridFunction(F);lift.components[1].Set(1/scale,definedon=mesh.Boundaries('port_high'))
I=np.dot(lift.vec.FV().NumPy(),res.FV().NumPy())
E=-sol.components[0]-scale*ng.grad(sol.components[1]);B=ng.curl(sol.components[0])/(1j*omega)
power=ng.Integrate(sig*ng.InnerProduct(E,ng.Conj(E)),mesh,definedon=mesh.Materials('copper'))
print('I,Z,P',I,1/I,power,'input',I.conjugate())
print('fields',B(mesh(r*1.5,0,length/2)),E(mesh(0,0,length/2)))


