"""Run only after initial worker terminates; identical P1 values, fewer Python loops."""
from pathlib import Path
R=Path(__file__).resolve().parent;p=R/'code/shape_adjoint.py';s=p.read_text()
assert 'dofs_by_vertex' not in s
s=s.replace("centers=self.config['geometry_mm']['inner_centers_xz_mm'];sizes=self.config['geometry_mm']['inner_sizes_mm']", "centers=self.config['geometry_mm']['inner_centers_xz_mm'];sizes=self.config['geometry_mm']['inner_sizes_mm']\n        dofs_by_vertex=np.array([f1.GetDofNrs(v)[0] for v in mesh.vertices]);assert len(np.unique(dofs_by_vertex))==len(self.vertices)\n        plan=layout(self.config,np.rad2deg(self.base))")
s=s.replace("            plan=layout(self.config,np.rad2deg(self.base))\n", "            status(stage='operator_setup',substage='shape_map',magnet=i+1,total=len(centers))\n")
s=s.replace("                    for vert in mesh.vertices:g.vec[f1.GetDofNrs(vert)[0]]=data[vert.nr,j]", "                    g.vec.FV().NumPy()[dofs_by_vertex]=data[:,j]")
s=s.replace("self._build_map();self._build_form()", "self._build_map();status(stage='operator_setup',substage='symbolic_form');self._build_form()")
s=s.replace("        for p in self.params:\n            f=", "        for ip,p in enumerate(self.params):\n            status(stage='operator_setup',substage='symbolic_sensitivity',parameter=ip+1,total=len(self.params))\n            f=")
p.write_text(s,encoding='utf8')
print('P1 map assignment vectorized; values unchanged. Structural exact-rigidity assertions retained.')
