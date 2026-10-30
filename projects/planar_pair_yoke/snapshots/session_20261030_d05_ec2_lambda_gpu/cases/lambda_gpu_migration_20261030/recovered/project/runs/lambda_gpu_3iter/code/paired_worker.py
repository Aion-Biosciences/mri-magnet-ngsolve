"""Lambda preflight: unchanged same-mesh cold solver and two adjoints."""
import argparse, hashlib, json, time
import numpy as np
import ngsolve as ng
from accelerated_solver import ROOT, Events, load_case, solve
from adjoint_runtime import gradient
from forward3d import dump

args=argparse.ArgumentParser();args.add_argument('--backend',choices=['cpu','gpu'],required=True);a=args.parse_args()
ng.SetNumThreads(8)
ev=Events(ROOT/'results'/('paired_'+a.backend));t=time.monotonic()
try:
    mesh,fes,cfg,settings,meshfile=load_case('baseline')
    spec=json.loads((ROOT/'config/experiment.json').read_text())
    assert np.max(np.abs(np.array(cfg['angles10_rad'])-spec['initial_x_rad']))<1e-12
    assert cfg['ROI']['center_mm']==[0.,35.] and cfg['depth_mm']==60. and cfg['mean_floor_T']==.028
    dump(ev.folder/'settings.json',dict(backend=a.backend,threads=8,BLAS=1,cold_start=True,mesh_sha256=hashlib.sha256(meshfile.read_bytes()).hexdigest(),order=fes.globalorder,DOF=fes.ndof))
    with ng.TaskManager():
        phi,result=solve(mesh,fes,cfg,backend=a.backend,events=ev)
        with np.load(ev.folder/'ROI.npz') as saved:samples={k:saved[k] for k in saved.files}
        grad=gradient(mesh,fes,cfg,phi,backend=a.backend,emit=ev.emit,compare_cpu=a.backend=='gpu',mapped_points=samples)
        dump(ev.folder/'gradient.json',grad)
    dump(ev.folder/'paired_complete.json',dict(complete=True,elapsed_s=time.monotonic()-t,note='GPU adjoint timing includes an additional CPU solution comparison; do not treat it as GPU-only runtime.'))
finally:ev.close()
