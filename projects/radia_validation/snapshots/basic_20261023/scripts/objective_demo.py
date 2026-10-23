from common import *
from netgen.geom2d import SplineGeometry
from radia import vim
from radia.planar_charges import magnet_field_cf,magnet_field
from radia.planar_materials import law_from_table
from scipy.optimize import minimize
data={'status':'running','scope':'toy 2D magnet plus synthetic bar; two variables only; not production 12-variable optimum'}
try:
    tab=np.array(json.loads((ROOT/'inputs'/'synthetic_bh.json').read_text()));mof,chi,_=law_from_table(tab)
    g=SplineGeometry();g.AddRectangle((-.008,-.006),(.008,-.002),bc='outer');iron=ng.Mesh(g.GenerateMesh(maxh=.002))
    t=time.perf_counter()
    with ng.TaskManager():body=vim.PlanarDemagBody(iron,cg_tol=1e-11)
    data['body_build_s']=time.perf_counter()-t
    # Polar area quadrature: u=r^2 uniform, hence equal angular weights.
    x,w=np.polynomial.legendre.leggauss(5);rr=np.sqrt((x+1)/2);phi=np.linspace(0,2*np.pi,32,endpoint=False)
    P=np.array([[.005*r*np.cos(a),.018+.001*r*np.sin(a)] for r in rr for a in phi]);W=np.repeat(w/2/32,32)
    save('objective_demo.json',{'roi_center_m':[0,.018],'roi_semiaxes_m':[.005,.001],'points_m':P,'weights':W,'variables':['body_and_M_angle_rad','x_mm'],'initial':[.2,1.0],'bounds':[[-.5,.5],[-2,2]],'objective':'1e6*sqrt(sum(w*(abs(B)-mean)**2))/mean; no detrending; no mean-field constraint'},'inputs')
    history=[]
    def calculate(v):
        start=time.perf_counter();angle,xmm=v;R=np.array([[np.cos(angle),-np.sin(angle)],[np.sin(angle),np.cos(angle)]])
        corners=np.array([[-.002,-.002],[.002,-.002],[.002,.002],[-.002,.002]])@R.T+[xmm*.001,.005]
        geo=SplineGeometry();ids=[geo.AppendPoint(*p) for p in corners]
        for j in range(4):geo.Append(['line',ids[j],ids[(j+1)%4]],bc='pm')
        mesh=ng.Mesh(geo.GenerateMesh(maxh=.004));magnets=[(mesh,np.tile(R@np.array([0,1.2/MU0]),(mesh.ne,1)))]
        with ng.TaskManager():
            ext=body.project(magnet_field_cf(magnets));m,_,it,res=body.solve_nonlinear(mof,chi,ext,tol=1e-9)
            field=MU0*(body.H_at(P,m)+magnet_field(magnets,P))
        norm=np.linalg.norm(field,axis=1);mean=float(W@norm);cv=float(1e6*np.sqrt(W@((norm-mean)**2))/mean)
        history.append({'v':np.array(v),'cv_ppm':cv,'mean_T':mean,'elapsed_s':time.perf_counter()-start,'iterations':it,'residual':res})
        return cv
    base=np.array([.2,1.]);calculate(base);derivs=[]
    for h in [1e-3,3e-4,1e-4]:
        d=[]
        for j in range(2):
            step=np.eye(2)[j]*h;d.append((calculate(base+step)-calculate(base-step))/(2*h))
        derivs.append({'step_rad_or_mm':h,'dCV_dangle_and_dxmm':d})
    opt=minimize(calculate,base,method='L-BFGS-B',bounds=[(-.5,.5),(-2,2)],options={'maxiter':8,'maxfun':42,'ftol':1e-9,'eps':1e-4})
    data.update(finite_difference=derivs,optimization={'x':opt.x,'objective':opt.fun,'success':bool(opt.success),'message':str(opt.message),'nit':opt.nit,'nfev':opt.nfev},history=history,status='completed')
except Exception:data['status']='failed';data['error']=traceback.format_exc()
finally:finish('objective_demo',data)
