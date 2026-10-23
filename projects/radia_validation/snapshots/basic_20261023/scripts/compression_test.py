from common import *
from netgen.geom2d import SplineGeometry
from radia import vim
data={'status':'running','scope':'operator compression at fixed small mesh, no discretization-error claim'}
try:
    geo=SplineGeometry();geo.AddRectangle((-.008,-.002),(.008,.002),bc='outer')
    mesh=ng.Mesh(geo.GenerateMesh(maxh=.001));fes=ng.HDiv(mesh,order=1)
    mesh.ngmesh.Save(str(ROOT/'inputs'/'compression.vol'))
    rng=np.random.default_rng(1234);x=rng.normal(size=fes.ndof)
    rows=[]
    for eps in [1e-3,1e-5,1e-7]:
        t=time.perf_counter()
        with ng.TaskManager():B,G,M=vim.ChargeGram(fes,eps=eps)
        elapsed=time.perf_counter()-t
        q=np.asarray(B@x).reshape(-1)
        with ng.TaskManager():
            approx=np.asarray(G.matvec_sym(q));n_approx=np.asarray(G.apply_configured_demag(x,True))
            stats=dict(G.stats());active=dict(G.configured_active_hmatrix_stats())
            info=dict(G.build_exact_dense_normalized_gram(maximum_memory_mb=64))
            n_exact=np.asarray(G.apply_configured_demag(x,True))
        rows.append({'eps':eps,'ndof':fes.ndof,'n_charge':len(q),'build_s':elapsed,'hmat_stats':stats,'active_stats':active,'exact_dense_info':info,
            'relative_demag_action_error':np.linalg.norm(n_approx-n_exact)/np.linalg.norm(n_exact),'exact_dense_active':G.uses_exact_dense_normalized_gram,
            'theoretical_raw_gram_dense_bytes':len(q)**2*8})
        print(rows[-1],flush=True)
    data['cases']=rows;data['status']='completed'
except Exception:data['status']='failed';data['error']=traceback.format_exc()
finally:finish('compression',data)
