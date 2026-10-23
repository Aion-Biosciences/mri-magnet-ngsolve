from common import *
from radia import vim
from netgen.geom2d import SplineGeometry
from radia.planar_materials import law_from_table
from radia.planar_charges import magnet_field,magnet_field_cf
from scipy.optimize import brentq
data={'status':'running','scope':'small synthetic 2D tests, NOT the production material or geometry'}
save('planar.json',{'disk_radius_m':.005,'H_ext_A_m':[0,3e5],'M_s_A_m':1.2e6,'H_s_A_m':1e5,
    'BH_definition':'B=mu0*(H+Ms*tanh(H/Hs)) at supplied knots; Radia PCHIP B(H) and constant M beyond final H',
    'disk_maxh_m':[.004,.0025,.0015],'bar_bounds_m':[-.008,-.006,.008,-.002],
    'pm_bounds_m':[-.002,.003,.002,.007],'pm_Br_T':[0,1.2],'recoil_mu_r':1,
    'probe_points_m':[[-.004,.018],[0,.018],[.004,.018]]},'inputs')
try:
    H=np.r_[0,np.geomspace(1,1e7,100)]
    tab=np.c_[H,MU0*(H+1.2e6*np.tanh(H/1e5))]
    save('synthetic_bh.json',tab,'inputs')
    mof,chi,chi0=law_from_table(tab)
    target=brentq(lambda m:m-float(mof(np.array([3e5-m/2]))[0]),0,6e5)
    data['disk_exact_M_A_m']=target
    cases=[]
    for h in [.004,.0025,.0015]:
        t=time.perf_counter();geo=SplineGeometry();geo.AddCircle((0,0),.005,bc='outer');mesh=ng.Mesh(geo.GenerateMesh(maxh=h));mesh.Curve(2)
        mesh.ngmesh.Save(str(ROOT/'inputs'/('disk_'+str(h)+'.vol')))
        with ng.TaskManager():r=vim.PlanarSolve(mesh,H_ext=ng.CF((0,3e5)),bh_table=tab,nl_tol=1e-7,cg_tol=1e-11)
        row={k:r[k] for k in ['M_avg','demag_factors','ndof','n_el','n_charge','iters','residual','linear_iterations','field_evaluator_stats']}
        row.update(maxh_m=h,elapsed_s=time.perf_counter()-t,relative_vector_error=float(np.linalg.norm(r['M_avg']-[0,target])/target))
        cases.append(row);save('planar-progress.json',{'disk':cases});print('disk',h,row,flush=True)
    data['disk']=cases
    def rect(bounds,h):
        g=SplineGeometry();g.AddRectangle(bounds[:2],bounds[2:],bc='outer');return ng.Mesh(g.GenerateMesh(maxh=h))
    def pm(angle=0,x=0):
        # New magnet mesh; rotation acts on geometry and M together.
        c=np.array([x,.005]);a=angle;R=np.array([[np.cos(a),-np.sin(a)],[np.sin(a),np.cos(a)]])
        corners=np.array([[-.002,-.002],[.002,-.002],[.002,.002],[-.002,.002]])@R.T+c
        g=SplineGeometry();ids=[g.AppendPoint(*p) for p in corners]
        for j in range(4):g.Append(['line',ids[j],ids[(j+1)%4]],bc='pm')
        m=ng.Mesh(g.GenerateMesh(maxh=.004))
        return [(m,np.tile(R@np.array([0,1.2/MU0]),(m.ne,1)))]
    P=np.array([[-.004,.018],[0,.018],[.004,.018]])
    bars=[]
    for h in [.004,.002,.001]:
        iron=rect([-.008,-.006,.008,-.002],h);magnets=pm();t=time.perf_counter()
        with ng.TaskManager():r=vim.PlanarSolve(iron,H_ext=ng.CF((0,0)),bh_table=tab,magnets=magnets,nl_tol=1e-7,cg_tol=1e-11)
        with ng.TaskManager():B=MU0*(r['body'].H_at(P,r['m'])+magnet_field(magnets,P))
        row={k:r[k] for k in ['M_avg','ndof','n_el','n_charge','iters','residual']};row.update(maxh_m=h,elapsed_s=time.perf_counter()-t,B_T=B)
        bars.append(row);save('planar-progress.json',{'disk':cases,'bar':bars});print('bar',h,row,flush=True)
        if h==.002:reuse=(iron,magnets,r)
    data['magnet_iron']=bars
    iron,magnets,base=reuse;body=base['body'];trials=[]
    for angle,x in [(0,0),(.1,.001),(-.2,-.001)]:
        newmagnets=pm(angle,x);t=time.perf_counter()
        with ng.TaskManager():
            ext=body.project(magnet_field_cf(newmagnets));m,_,iters,res=body.solve_nonlinear(mof,chi,ext,tol=1e-7)
            B=MU0*(body.H_at(P,m)+magnet_field(newmagnets,P))
        elapsed=time.perf_counter()-t;t=time.perf_counter()
        with ng.TaskManager():
            fresh=vim.PlanarSolve(iron,H_ext=ng.CF((0,0)),bh_table=tab,magnets=newmagnets,nl_tol=1e-7,cg_tol=1e-11)
            Bfresh=MU0*(fresh['body'].H_at(P,fresh['m'])+magnet_field(newmagnets,P))
        trials.append({'angle_rad':angle,'x_m':x,'reuse_projection_solve_field_s':elapsed,'fresh_solve_field_s':time.perf_counter()-t,'iters':iters,'residual':res,'B_T':B,'reuse_fresh_max_abs_T':np.max(np.abs(B-Bfresh))})
    data['reuse']=trials
    tolerances=[]
    ext=body.project(magnet_field_cf(magnets))
    for tol in [1e-4,1e-6,1e-8]:
        t=time.perf_counter()
        with ng.TaskManager():
            m,_,it,res=body.solve_nonlinear(mof,chi,ext,tol=tol)
            B=MU0*(body.H_at(P,m)+magnet_field(magnets,P))
        tolerances.append({'nl_tol':tol,'iters':it,'residual':res,'B_T':B,'elapsed_s':time.perf_counter()-t})
    data['nonlinear_tolerance']=tolerances
    data['gram_methods']=[x for x in dir(body.G) if any(k in x.lower() for k in ['dense','stats','memory','matvec'])]
    data['status']='completed'
except Exception:data['status']='failed';data['error']=traceback.format_exc()
finally:finish('planar',data)
