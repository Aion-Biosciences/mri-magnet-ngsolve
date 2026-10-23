from common import *
from scipy.optimize import brentq
from radia.planar_materials import law_from_table
from netgen.geom2d import SplineGeometry
from radia import vim
from radia.planar_charges import magnet_field_cf,magnet_field
import importlib.util
data={'status':'running','scope':'same original H(B) and C1 high-B tail, copied read-only code, small bar geometry only'}
try:
    src=ROOT/'inputs'/'existing_reference'/'material_law.py'
    spec=importlib.util.spec_from_file_location('copied_material_law',src);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    law=module.SteelLaw('ma2015')
    # Invert the exact preserved law; do not fit a different spline B(H).
    def B_of_h(h):
        h=np.asarray(h,float)
        return np.array([0. if v==0 else brentq(lambda b:float(law.evaluate(b))-v,0,law.bh[-1,0]+MU0*v+1,xtol=1e-13,rtol=1e-13) for v in h.ravel()]).reshape(h.shape)
    def M_of_h(h):return B_of_h(h)/MU0-np.asarray(h)
    def chi(h):
        h=np.asarray(h,float);out=np.full_like(h,1/(MU0*float(law.evaluate(0.,1)))-1);active=h>1e-8;out[active]=M_of_h(h[active])/h[active];return out
    standard,standardchi,_=law_from_table(law.bh[:,::-1])
    H=np.r_[0,np.geomspace(1,1e6,240)];exact=B_of_h(H);standardB=MU0*(H+standard(H));back=np.asarray(law.evaluate(exact))
    data['law_check']={'max_abs_inversion_residual_A_m':np.max(np.abs(back-H)),'max_abs_B_difference_standard_table_T':np.max(np.abs(exact-standardB)),
        'within_original_table_max_abs_B_difference_T':np.max(np.abs(exact[H<=15000]-standardB[H<=15000])),'H_A_m':H,'exact_inverse_B_T':exact,'standard_B_T':standardB}
    g=SplineGeometry();g.AddRectangle((-.008,-.006),(.008,-.002),bc='iron');iron=ng.Mesh(g.GenerateMesh(maxh=.002))
    g=SplineGeometry();g.AddRectangle((-.002,.003),(.002,.007),bc='pm');pm=ng.Mesh(g.GenerateMesh(maxh=.004));magnets=[(pm,np.tile([0,1.2/MU0],(pm.ne,1)))]
    with ng.TaskManager():body=vim.PlanarDemagBody(iron,cg_tol=1e-11);ext=body.project(magnet_field_cf(magnets))
    P=np.array([[-.004,.018],[0,.018],[.004,.018]]);rows=[]
    for name,mfunc,chifunc in [('preserved_H_of_B_inverse',M_of_h,chi),('Radia_standard_table',standard,standardchi)]:
        t=time.perf_counter()
        with ng.TaskManager():
            m,_,it,res=body.solve_nonlinear(mfunc,chifunc,ext,tol=1e-7,maxit=100)
            B=MU0*(body.H_at(P,m)+magnet_field(magnets,P));He=body.elem_H(m,ext)
        rows.append({'law':name,'B_T':B,'iters':it,'residual':res,'elapsed_s':time.perf_counter()-t,'minmax_element_H_A_m':[np.min(np.linalg.norm(He,axis=1)),np.max(np.linalg.norm(He,axis=1))]})
        print(rows[-1],flush=True)
    data['cases']=rows;data['status']='completed'
except Exception:data['status']='failed';data['error']=traceback.format_exc()
finally:finish('material_adapter',data)
