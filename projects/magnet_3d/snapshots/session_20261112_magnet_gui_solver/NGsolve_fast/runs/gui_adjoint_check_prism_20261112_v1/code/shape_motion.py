"""Harmonic ALE extension; exact analytic material velocities at vertices."""
import numpy as np
from arc_motion import prescribed

def boundary_columns(cfg):
    return []  # outer/yoke fixed; no moving-contact topology boundary

class GeometryMotion:
    def __init__(self,mesh,cfg,roi_elements):
        import ngsolve as ng
        self.ng=ng;self.mesh=mesh;self.cfg=cfg;self.coords=np.array([v.point for v in mesh.vertices])
        self.scalar=ng.H1(mesh,order=1,dirichlet='outer');self.vector=ng.VectorH1(mesh,order=1)
        self.vertex_dof=np.array([self.scalar.GetDofNrs(ng.NodeId(ng.VERTEX,v.nr))[0] for v in mesh.vertices])
        self.solid_nodes={};self.roi_nodes=set();roi_elements=set(int(i) for i in roi_elements)
        for el in mesh.Elements(ng.VOL):
            nodes=[v.nr for v in el.vertices]
            if el.mat=='steel' or el.mat in cfg['magnets']:self.solid_nodes.setdefault(el.mat,set()).update(nodes)
            if el.nr in roi_elements:self.roi_nodes.update(nodes)
        self.solid_nodes={n:np.array(sorted(nodes),int) for n,nodes in self.solid_nodes.items()}
        assert not self.roi_nodes.intersection(set().union(*(set(v) for v in self.solid_nodes.values())))
        self.free=ng.BitArray(self.scalar.FreeDofs())
        for nodes in list(self.solid_nodes.values())+[self.roi_nodes]:
            for n in nodes:self.free[int(self.vertex_dof[n])]=False
        u,v=self.scalar.TnT();self.laplace=ng.BilinearForm(self.scalar,symmetric=True)
        self.laplace+=ng.grad(u)*ng.grad(v)*ng.dx;self.laplace.Assemble()
        self.inverse=self.laplace.mat.Inverse(self.free,inverse='sparsecholesky')

    def make(self,j):
        ng=self.ng;prescribed_values=np.zeros((self.scalar.ndof,3));done={}
        for name,nodes in self.solid_nodes.items():
            values=prescribed(self.cfg,name,self.coords[nodes],j)
            for n,val in zip(nodes,values):
                if int(n) in done:np.testing.assert_allclose(val,done[int(n)],atol=1e-10,rtol=0)
                done[int(n)]=val
            prescribed_values[self.vertex_dof[nodes],0]=values[:,0];prescribed_values[self.vertex_dof[nodes],2]=values[:,1]
        gf=ng.GridFunction(self.vector)
        for k in (0,2):
            b=ng.GridFunction(self.scalar);b.vec.FV().NumPy()[:]=prescribed_values[:,k]
            r=b.vec.CreateVector();r.data=self.laplace.mat*b.vec;b.vec.data-=self.inverse*r;gf.components[k].vec.data=b.vec
            assert np.max(abs(gf.components[k].vec.FV().NumPy()[self.vertex_dof[list(self.roi_nodes)]]))<1e-15
        return gf
