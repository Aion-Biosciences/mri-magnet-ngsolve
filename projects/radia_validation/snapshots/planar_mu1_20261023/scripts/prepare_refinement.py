"""Prepare bounded additional tests without solving; preserve prior records."""
import datetime,hashlib,json,pathlib,shutil
ROOT=pathlib.Path(__file__).resolve().parents[1];DEST=ROOT/'refinement_20261023'
DEST.mkdir(exist_ok=False)
for name in ('inputs','runs','results','figures','metadata'):(DEST/name).mkdir()
base=json.loads((ROOT/'inputs/case.json').read_text());case=json.loads(json.dumps(base))
raw=pathlib.Path(r'C:\Users\shiro\Documents\Codex\2026-10-20\task-3\A60_stage2_angle_x_height12_ROI10x2_opt30_20261022\evaluations\final_cold')
expected='da2c412fa1dcb872a7c88f285c6c560b7ec5e20c147dc549b76df5bc11e921cc'
assert hashlib.sha256((raw/'mesh.vol').read_bytes()).hexdigest()==expected
source=[]
for name in ('mesh.vol','request.json','result.json'):
    target=DEST/'inputs'/('production_'+name);shutil.copyfile(raw/name,target)
    source.append({'source':str(raw/name),'copy':str(target.relative_to(DEST)),'sha256':hashlib.sha256(target.read_bytes()).hexdigest()})
case['status']='ADDITIONAL_CONVERGENCE_TEST';case['fem'].update(order=3,h_factor=.65,edge_h_m=.00045*.65,iron_h_m=.00065*.65,magnet_h_m=.0008*.65,air_near_h_m=.0012*.65,air_far_h_m=.025*.65,max_dofs=400000)
case['fem']['mesh_source']='Read-only copy of saved final_cold mesh, hash matched; no remesh'
case['radia'].update(iron_h_m=.0005,max_dofs=14000,max_charges=6000,repeated_same_configuration_evaluations=0)
case['execution'].update(released=True,reason='Parent explicitly requested one production-resolution FEM and one 0.5mm Radia step; performance measurements ended.',ngsolve_threads=8,blas_threads=1,wall_limit_s=600,process_tree_RSS_limit_MiB=8192,optimization=False)
case['execution']['new_physical_candidate_count']=0
case['comparison_axes']={'FEM':'P3 fixed, saved production mesh versus prior coarse P3; same outer boundary, material law and ROI',
    'Radia':'BDM1 fixed; maxh 2/1/0.5 mm; same exact PM source, material adapter, quadrature and nonlinear/CG tolerances',
    'thread_change':'New runs use 8 NGSolve workers, BLAS 1; prior runs used 1. Not a speed comparison.'}
for name,obj in [('case.json',case),('release.json',{'released':True,'reason':case['execution']['reason'],'utc':datetime.datetime.now(datetime.timezone.utc).isoformat()})]:
    (DEST/'inputs'/name).write_text(json.dumps(obj,indent=2),encoding='utf-8')
(DEST/'metadata/source_manifest.json').write_text(json.dumps(source,indent=2),encoding='utf-8')
# Frozen copy of the existing FEM equations; replace only the mesh-loading entry.
old=(ROOT/'scripts/fem_backend.py').read_text(encoding='utf-8')
needle="spec=case['fem'];timing={};t=time.perf_counter();mesh,areas=build_mesh(case);timing['mesh_s']=time.perf_counter()-t"
replacement="spec=case['fem'];timing={};t=time.perf_counter();mesh=ng.Mesh(str(ROOT/'refinement_20261023/inputs/production_mesh.vol'));areas={name:float(ng.Integrate(1,mesh,definedon=mesh.Materials(name))) for name in mesh.GetMaterials()};timing['mesh_load_and_area_check_s']=time.perf_counter()-t"
assert old.count(needle)==1
new=old.replace(needle,replacement).replace('Prepared coarse FEM; adapted from frozen mesh_kernel/evaluate_stage2 without original I/O.','Same FEM equations as coarse comparison; load exact saved production mesh.')
(ROOT/'scripts/fem_refinement_backend.py').write_text(new,encoding='utf-8')
print(json.dumps({'prepared':str(DEST),'source_files':source,'threads':case['execution']['ngsolve_threads']},indent=2))
