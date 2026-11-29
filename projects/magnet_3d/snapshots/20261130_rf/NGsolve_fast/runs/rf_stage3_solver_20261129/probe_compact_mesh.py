import json,sys,time
from pathlib import Path
import ngsolve as ng
ng.SetNumThreads(1)
from magnet_gui.rf_device_geometry import build_device_mesh
from magnet_gui.rf_device_solver import _spaces
root=Path(__file__).resolve().parents[2]
source=root/'runs/rf_20261129_193342_b53ddd2d'
project=json.loads((source/'rf_project.json').read_text(encoding='utf-8'))
design=json.loads((source/'rf_design.json').read_text(encoding='utf-8'))['design']
h=float(sys.argv[1])*.001
sample='--no-sample' not in sys.argv
if '--analytic-sphere' in sys.argv:
    import magnet_gui.geometry as geometries
    def analytic_sphere(roi,occ):
        center=roi['center_mm'];radius=roi['full_dimensions_mm'][0]/2
        assert len(set(roi['full_dimensions_mm']))==1
        return occ.Sphere(occ.Pnt(*center),radius),[[x-radius for x in center],[x+radius for x in center]]
    geometries._roi_shape=analytic_sphere
started=time.perf_counter()
coarse='--coarse' in sys.argv
mesh,geometry=build_device_mesh(project,design,maxh_m=.003 if coarse else .002,conductor_maxh_m=h,
    body_maxh_m=.0015 if coarse else .001,observation_maxh_m=.0002,domain_padding_m=.009 if coarse else .012,order=1,
    include_sample=sample,
    progress=lambda x:print(json.dumps(x),flush=True))
config=dict(kind='pcb',order=1,include_sample=sample,water_sigma_S_m=.05,bodies=geometry['bodies'])
space,_,_=_spaces(mesh,config)
print(json.dumps(dict(h=h,elements=mesh.ne,dofs=space.ndof,seconds=time.perf_counter()-started)),flush=True)
