import json,time
import numpy as np
import ngsolve as ng
import axisym as a
for boundary,L in [('finite',3.84),('finite',7.68),('femm_kelvin',.192)]:
    t0=time.perf_counter();mesh,ref=a.geometry(a.BASE/'inputs/D80_H40_flat',L,.5,boundary,4)
    fes=ng.H1(mesh,order=4,dirichlet='outer');u,v=fes.TnT();g=ng.GridFunction(fes)
    nu=mesh.MaterialCF({'kelvin':(ng.x**2+ng.y**2)*.096/.192**3},default=1) if boundary=='femm_kelvin' else 1
    form=ng.BilinearForm(fes,symmetric=True);form+=ng.x*nu*a.B(u)*a.B(v)*ng.dx(bonus_intorder=4)
    f=ng.LinearForm(fes);f+=a.MU0*ng.x*mesh.MaterialCF({'magnet':969969},default=0)*a.B(v)[1]*ng.dx
    form.Assemble();f.Assemble();g.vec.data=form.mat.Inverse(fes.FreeDofs(),inverse='sparsecholesky')*f.vec
    zs=np.array([.025,.04,.06]);actual=np.array([a.B(g)(mesh(0,z))[1] for z in zs]);analytic=a.MU0*969969/2*((zs+.015)/np.sqrt((zs+.015)**2+.04**2)-(zs+.005)/np.sqrt((zs+.005)**2+.04**2))
    data=np.genfromtxt(a.BASE/'inputs/D80_H40_flat/femm_192.csv',names=True,delimiter=',');vals=np.asarray(a.B(g)(mesh(data['r_mm']*.001,data['z_mm']*.001)));m,r=a.fit_metrics(data,vals[:,0],vals[:,1],actual[1],40)
    out={'boundary':boundary,'L_m':L,'h':.5,'p':4,'metrics':m,'z_m':zs.tolist(),'actual_T':actual.tolist(),'analytic_T':analytic.tolist(),'error_ppm':((actual/analytic-1)*1e6).tolist(),'ndof':fes.ndof,'wall_s':time.perf_counter()-t0}
    dest=a.BASE/'diagnosis'/f'ng_disk_{boundary}_L{L:g}';dest.mkdir(exist_ok=True,parents=True);(dest/'result.json').write_text(json.dumps(out,indent=2));np.savez_compressed(dest/'field.npz',Br_T=vals[:,0],Bz_T=vals[:,1],residual_ppm=r)
    print(json.dumps(out),flush=True)
