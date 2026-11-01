import ngsolve as ng
from collections import Counter
from netgen.occ import Box,Pnt
ng.SetNumThreads(1)
s=Box(Pnt(0,0,0),Pnt(1,1,1))
print([q for q in dir(s) if not q.startswith('_')])
for name in ('mass','solids','shells','faces','Check','Properties','WriteBrep','WriteStep'):
 if hasattr(s,name):print(name,str(getattr(s,name))[:500])
b=Box(Pnt(1,0,0),Pnt(2,1,1));u=s+b;c=s*b
edgekeys=Counter()
for face in u.faces:
 for edge in face.edges:
  edgekeys[tuple(sorted(tuple(round(float(v.p[i]),12) for i in range(3)) for v in edge.vertices))]+=1
print(dict(fused_solids=len(u.solids),fused_shells=len(u.shells),fused_volume=u.mass,touch_distance=s.Distance(b),common_solids=len(c.solids),common_faces=len(c.faces),edge_incidences=list(set(edgekeys.values()))))
assert set(edgekeys.values())=={2}
v=list(u.vertices)[0]
print('VERTEX',[name for name in dir(v) if not name.startswith('_')],str(v))
for name in ('p','point','center'):
 if hasattr(v,name):print(name,getattr(v,name))
