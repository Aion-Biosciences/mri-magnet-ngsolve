"""Exact domain partition: zero shape map in steel/main/far/ROI air.
Apply only after the initial worker has completed. No change of quadrature or law.
"""
from pathlib import Path
R=Path(__file__).resolve().parent;p=R/'code/shape_adjoint.py';s=p.read_text()
assert 'fixed_form_integrand' not in s
s=s.replace("e.mat in ('steel','mag_left','mag_right')]", "e.mat in ('steel','mag_left','mag_right','air_far','air_local')]")
old="self.form=ng.BilinearForm(self.fes,symmetric=True);self.form+=integrand.Compile()*ng.dx(bonus_intorder=6)"
new="""self.unpartitioned_integrand=integrand
        bg=ng.CF((-ng.grad(u)[1],ng.grad(u)[0]));vg=ng.CF((-ng.grad(v)[1],ng.grad(v)[0]));bm=ng.sqrt(bg*bg+1e-24)
        fixed_nu=self.mesh.MaterialCF({'steel':self.law.cf(bm)/bm,**{n:1/(MU0*self.config['magnet']['mur']) for n in self.mesh.GetMaterials() if n.startswith('mag_')}},default=1/MU0)
        self.fixed_form_integrand=MU0*(fixed_nu*(bg*vg)-sx*vg[0]-sz*vg[1])
        self.fixed_region=self.mesh.Materials('steel|mag_left|mag_right|air_far|air_local')
        self.moving_region=self.mesh.Materials('air_near|mag_inner_.*')
        self.form=ng.BilinearForm(self.fes,symmetric=True)
        self.form+=self.fixed_form_integrand.Compile()*ng.dx(definedon=self.fixed_region,bonus_intorder=6)
        self.form+=integrand.Compile()*ng.dx(definedon=self.moving_region,bonus_intorder=6)"""
assert old in s;s=s.replace(old,new)
s=s.replace("f+=integrand.Diff(p).Compile()*ng.dx(bonus_intorder=6)","f+=integrand.Diff(p).Compile()*ng.dx(definedon=self.moving_region,bonus_intorder=6)")
p.write_text(s,encoding='utf8')
# Restore the original2deg epoch range, retaining per-trial determinant/condition gates.
p=R/'code/run_stage2.py';s=p.read_text().replace('>=.65','>=1.75').replace('np.deg2rad(.65)','np.deg2rad(1.75)').replace('radius=np.deg2rad(.75)','radius=np.deg2rad(2)');p.write_text(s,encoding='utf8')
print('Exact fixed/moving domain split installed; run algebraic consistency check before optimizer')
