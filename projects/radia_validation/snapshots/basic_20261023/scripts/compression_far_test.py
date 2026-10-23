from common import *
from netgen.geom2d import SplineGeometry
from radia import vim
data={'status':'running','scope':'two separated material islands to activate low-rank blocks; test only'}
try:
    geo=SplineGeometry()
    geo.AddRectangle((-.034,-.004),(-.026,.004),bc='left',leftdomain=1)
    geo.AddRectangle((.026,-.004),(.034,.004),bc='right',leftdomain=2)
    mesh=ng.Mesh(geo.GenerateMesh(maxh=.0015));fes=ng.HDiv(mesh,order=1)
    mesh.ngmesh.Save(str(ROOT/'inputs'/'compression_far.vol'))
    x=np.random.default_rng(4321).normal(size=fes.ndof);rows=[]
    for eps in [1e-3,1e-5,1e-7]:
        t=time.perf_counter()
        with ng.TaskManager():
            B,G,M=vim.ChargeGram(fes,eps=eps);n=np.asarray(G.apply_configured_demag(x,True));stats=dict(G.stats())
            elapsed=time.perf_counter()-t;info=dict(G.build_exact_dense_normalized_gram(maximum_memory_mb=64));ref=np.asarray(G.apply_configured_demag(x,True))
        rows.append({'eps':eps,'ndof':fes.ndof,'n_charge':B.shape[0],'hmat_build_and_action_s':elapsed,'hmat_stats':stats,'exact_dense_info':info,'relative_demag_action_error':np.linalg.norm(n-ref)/np.linalg.norm(ref)})
    data.update(status='completed',cases=rows)
except Exception:data['status']='failed';data['error']=traceback.format_exc()
finally:finish('compression_far',data)
