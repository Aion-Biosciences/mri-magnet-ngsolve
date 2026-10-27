"""Time fresh geometry/meshing separately; never replace the frozen benchmark mesh."""
import hashlib,json,sys,time
from pathlib import Path
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE/'case/code'))
import ngsolve as ng
from geometry3d import make_geometry
out=BASE/'results/new_mesh_profile'
out.mkdir(exist_ok=False)
cfg=json.loads((BASE/'case/config/case3d.json').read_text())
ng.SetNumThreads(1);start=time.perf_counter()
def emit(stage,**values):print(json.dumps({'stage':stage,**values}),flush=True)
with ng.TaskManager():mesh,record=make_geometry(cfg,480.,1.6,emit)
elapsed=time.perf_counter()-start
mesh.ngmesh.Save(str(out/'mesh.vol'))
record.update(total_geometry_and_meshing_wall_s=elapsed,NGSolve=ng.__version__,threads=1,
              source_config_sha256=hashlib.sha256((BASE/'case/config/case3d.json').read_bytes()).hexdigest(),
              generated_mesh_sha256=hashlib.sha256((out/'mesh.vol').read_bytes()).hexdigest(),
              elements=mesh.ne,used_for_performance_baseline=False,
              scope='Separate geometry/mesh-generation measurement; frozen original mesh stays the PDE benchmark input.')
(out/'result.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record),flush=True)
