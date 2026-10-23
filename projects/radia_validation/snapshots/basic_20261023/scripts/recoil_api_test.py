from common import *
from radia import vim
from netgen.geom2d import SplineGeometry
data={'status':'running','scope':'2D single-body recoil probe; coupled production magnets+iron still untested'}
try:
    geo=SplineGeometry();geo.AddCircle((0,0),.005,bc='outer');mesh=ng.Mesh(geo.GenerateMesh(maxh=.0015));mesh.Curve(2)
    with ng.TaskManager():r=vim.Solve(mesh,mu_r=1.05,B_r=(0.,1.2),tol=1e-11)
    exact=(1.2/MU0)/(1+.05/2)
    data['single_2d_recoil']={'M_avg_A_m':r['M_avg'],'analytic_M_y_A_m':exact,'relative_vector_error':np.linalg.norm(r['M_avg']-[0,exact])/exact,'ndof':r['ndof']}
    try:
        c=vim.CoupledBody(mesh=mesh,name='pm',mu_r=1.05,B_r=(0.,1.2))
        data['coupled_body_2d_constructor']={'status':'accepted','type':str(type(c))}
    except Exception as e:data['coupled_body_2d_constructor']={'status':'rejected','error':str(e),'exception_type':type(e).__name__}
    data['status']='completed'
except Exception:data['status']='failed';data['error']=traceback.format_exc()
finally:finish('recoil_api',data)
