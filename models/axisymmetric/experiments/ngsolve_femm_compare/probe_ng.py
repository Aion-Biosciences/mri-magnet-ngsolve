import axisym as a
import ngsolve as ng
mesh,ref=a.geometry(a.BASE/'inputs/D80_H25_flat',3.84,1)
fes=ng.H1(mesh,order=3,dirichlet='outer');mp=mesh(.003,.025)
print('mp',mp,'attrs',dir(mp));print('point',mp.pnt,'nr',mp.nr)
fe=fes.GetFE(ng.ElementId(ng.VOL,mp.nr));print('fe',fe,'methods',dir(fe))
for name in ['CalcShape','CalcDShape']:
    try:print(name,getattr(fe,name)(*mp.pnt))
    except Exception as e:print(type(e),e)
print('Element',mesh[ng.ElementId(ng.VOL,mp.nr)])
trafo=mesh.GetTrafo(ng.ElementId(ng.VOL,mp.nr));print('trafo attrs',dir(trafo))
print('vertices',[mesh[v].point for v in mesh[ng.ElementId(ng.VOL,mp.nr)].vertices])
ip=ng.IntegrationPoint(*mp.pnt);mip=trafo(ip);print('mapped',dir(mip))
print('mappedD',fe.CalcDShape(mip));print('mappedcoords',ng.CF((ng.x,ng.y))(mip))
