"""Explicit isolated overlay after tools/prepare_setup_optimization.py; no solve."""
import ast, hashlib, json, math, shutil, sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
RUN = PROJECT/'runs'/sys.argv[1]
assert RUN.parent == PROJECT/'runs' and (RUN/'prepared.json').is_file()
marker = RUN/'validation/segmented_configuration.json'
assert not marker.exists(), 'Never reconfigure an existing segmented experiment'

def read(p): return json.loads(p.read_text(encoding='utf8'))
def write(p, value): p.write_text(json.dumps(value, indent=2, allow_nan=False)+'\n', encoding='utf8')
def change(name, old, new):
    p = RUN/'code'/name; s = p.read_text(encoding='utf8')
    assert old in s, (name, old)
    p.write_text(s.replace(old, new), encoding='utf8', newline='\n')

shutil.copy2(RUN/'validation/code_manifest.json', RUN/'validation/inherited_code_manifest.json')
for name in ('design3d.py', 'roi_objective.py'):
    shutil.copy2(Path(__file__).parent/name, RUN/'code'/name)

active = ('run_optimize_cpu.py','gpu_search.py','evaluate_gpu_candidate.py','adjoint.py','adjoint_runtime.py')
for name in active:
    p = RUN/'code'/name; s = p.read_text()
    s = s.replace('angles10_rad', 'angles_rad').replace('angles10_deg', 'angles_deg')
    s = s.replace('weighted_RMS_ppm', 'objective_score_ppm')
    p.write_text(s, encoding='utf8', newline='\n')
change('geometry3d.py', "pts=[Pnt(x*.001,-depth*.0005,z*.001)",
       "low,high=data['y_interval_mm']; length=high-low\n        pts=[Pnt(x*.001,low*.001,z*.001)")
change('geometry3d.py', 'face.Extrude(Vec(0,depth*.001,0))', 'face.Extrude(Vec(0,length*.001,0))')
change('geometry3d.py', "polygon_area(data['vertices_mm'])*depth*1e-9", "polygon_area(data['vertices_mm'])*length*1e-9")
change('accelerated_solver.py', 'from roi_objective import analyze', 'from roi_objective import analyze, roi_points')
change('accelerated_solver.py', "pts,w=rings(z=cfg['ROI']['center_mm'][1])", 'pts,w=roi_points(cfg)')
change('accelerated_solver.py', 'analyze(B,w,pts,.4)', "analyze(B,w,pts,cfg['objective'])")
change('adjoint.py', 'from roi_objective import analyze', 'from roi_objective import analyze, roi_points, values_and_derivative')
change('adjoint.py', "self.points, self.weights = rings(z=cfg['ROI']['center_mm'][1])", "self.cfg = cfg\n        self.points, self.weights = roi_points(cfg)")
p=RUN/'code/adjoint.py';s=p.read_text()
begin=s.index('        p = self.points[:, [0, 2]]');end=s.index('        rhs = {}',begin)
s=s[:begin]+"        metrics, dJdm, w = values_and_derivative(B, w, self.points, self.cfg['objective'])\n        J = metrics['J']\n"+s[end:]
begin=s.index('        self.inner = {}');end=s.index('        self.base_polys', begin)
s=s[:begin]+"        self.inner = {name:(v['variable'], v['sign'], v['parent_index'])\n                      for name,v in cfg['segment_variables'].items()}\n"+s[end:]
p.write_text(s,encoding='utf8',newline='\n')
change('adjoint_runtime.py', 'range(10)', "range(len(cfg['angles_rad']))")
change('adjoint_runtime.py', 'np.eye(10)', "np.eye(len(cfg['angles_rad']))")
change('run_optimize_cpu.py', 'np.zeros(10)', 'np.zeros(len(self.x0))')
change('run_optimize_cpu.py', 'range(10)', 'range(len(self.x0))')
change('run_optimize_cpu.py', "bounds=[((v-math.pi-start_x[i])/unit,(v+math.pi-start_x[i])/unit) for i,v in enumerate(self.x0[:9])]+[((LO-start_x[-1])/unit,(HI-start_x[-1])/unit)]",
       "bounds=[((lo-start_x[i])/unit,(hi-start_x[i])/unit) for i,(lo,hi) in enumerate(self.spec['angle_bounds_rad'])]")
change('gpu_search.py', "order=4,scale=1.3,extent=480.,threads=spec['worker_threads']", "order=spec['order'],scale=spec['scale'],extent=spec['extent'],threads=spec['worker_threads']")

old = read(PROJECT/'runs/opt_reuse_gpu_20261030_v1/config/experiment.json')
previous=PROJECT/'runs/opt_segment5_ellipsoid_20261031_v1'
best = read(previous/'results/selected_candidate.json')
initial = best['angles_rad'].copy()
bounds = [[theta-math.pi,theta+math.pi] for theta in old['initial_x_rad'][:9] for _ in range(3)]
bounds += [[math.radians(7),math.asin(.45)]]
spec=read(RUN/'config/experiment.json')
spec.update(initial_x_rad=initial, angle_bounds_rad=bounds, max_accepted_iterations=30,
            initial_J=None, initial_mean_mT=None, resume_from_best=False, continuation_phase=1,
            total_iteration_budget=30, initial_design_source='runs/opt_segment5_ellipsoid_20261031_v1/results/selected_candidate.json',
            initial_mapping='Exact 28-angle transfer from five-segment 60 mm best feasible; center/near/end group identities unchanged. All magnets and yoke lengthened to 80 mm.',
            worker_threads=8,maximum_concurrent_workers=1, BLAS_threads=1,
            memory_before_eval_gib=16,memory_reserve_gib=6,max_worker_RSS_gib=24,
            evaluation_timeout_s=1800, objective_weight_pending_initial_evaluation=False,
            gradient_target_T_m=1.,gradient_target_is_hard_constraint=False,
            changed_physics=['All solids depth 60 to 80 mm; inner 15.2 mm x5 and four 1 mm gaps; outer magnets and yoke depth80'], physical_depth_mm=80., depth_mm=80.,
            inherited_physics=['volume ellipsoid ROI 15x10x3 mm','fixed 3D fitted-gradient soft penalty'],
            variable_count=28, magnet_count=92)
write(RUN/'config/experiment.json', spec)
t=read(RUN/'config/geometry_template.json')
t['physical_depth_mm']=80.
t['ROI'].update(shape='ellipsoid', center_xyz_mm=[0.,0.,35.], full_dimensions_xyz_mm=[15.,10.,3.],
                volume_quadrature=[24,32,64],weighting='uniform physical volume')
t['optimization_objective']=dict(formula='volume_mean(residual**2)/mean_B**2 + lambda*dot(g,g)/(1 T/m)**2',
                                gradient_weight=4.562227340614752e-5,gradient_reference_T_m=1., weight_pending=False,
                                selection_rule='Fixed from three-segment initial evaluation; no recalibration in five-segment study',
                                gradient_soft_target_only=True)
write(RUN/'config/geometry_template.json',t)
for p in (RUN/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf8'),filename=str(p))
write(marker,dict(source_run='reuse_accel_20261030_v1',new_solves=0,installs=0,
                  variables='[pair1_center,pair1_near,pair1_outer,...,pair9_center,pair9_near,pair9_outer,main_alpha]',
                  original_inner_bounds_preserved=True,initial_angles_rad=initial,
                  permitted_scope='Local Deer RTX5090 five-segment depth80 initial evaluation, fixed weight optimization and final checks'))
manifest={p.relative_to(RUN).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
          for p in sorted((RUN/'code').iterdir()) if p.is_file()}
write(RUN/'validation/code_manifest.json',manifest)
preserve={p.relative_to(PROJECT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
          for base in (previous,PROJECT/'segmented5_design',PROJECT/'runs/opt_segment3_ellipsoid_20261031_v1',PROJECT/'segmented_design') for p in base.rglob('*') if p.is_file()}
write(RUN/'validation/previous_designs_before.json',preserve)
write(RUN/'validation/initial_mapping.json',dict(rule=spec['initial_mapping'],new_centers_y_mm=[-32.4,-16.2,0.,16.2,32.4],
      old_depth_mm=60.,new_depth_mm=80.,inner_volume_before_mm3=19824.,inner_volume_after_mm3=26904.,
      inner_volume_increase_percent=100*(76/56-1),outer_volume_before_mm3=48000.,outer_volume_after_mm3=64000.,
      yoke_volume_ratio_at_same_angle=80/60,total_magnet_volume_before_mm3=67824.,total_magnet_volume_after_mm3=90904.))
print(json.dumps(dict(run=str(RUN),variables=len(initial),code_files=len(manifest),new_solves=0)))
