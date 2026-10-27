"""Build an isolated EC2 handoff bundle; no network or numerical solve."""
from pathlib import Path
import ast,json,hashlib,shutil,csv,datetime,zipfile
C=Path(__file__).resolve().parents[1];R=C.parent;H=C/'handoff'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def put(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n',encoding='utf8')
def main():
    b=json.loads((C/'checkpoints/best.json').read_text())
    status=json.loads((C/'results/status.json').read_text())
    h=list(csv.DictReader((C/'results/continuation_history.csv').open()))
    old=json.loads((R/'results/optimizer_result.json').read_text())
    selected=dict(parameters=b['parameters'],record=b,selection='last completed feasible local polar checkpoint',
                  projection_test_performed=False,final_strength_disk_margin=b['minimum_strength_disk_margin'],
                  independent_cold_of_this_candidate_completed=False)
    put(H/'selected_candidate.json',selected)
    # An explicit, non-success terminal record is written after the owned process exited.
    stop=dict(stop_reason='User requested transition to existing EC2;owned execution interrupted after saved callback8',
        exit_code=1,owned_session_id=30945,optimizer_converged=False,local_optimizer_running=False,
        prior_iterations=23,continuation_iterations=len(h),total_completed_iterations=23+len(h),
        prior_completed_evaluations=24,continuation_completed_evaluations=b['evaluation'],
        total_completed_evaluations=24+b['evaluation'],interrupted_started_evaluations=1,
        interruption_stage='10th continuation request,Newton iteration0;not included in completed results',
        latest_completed_utc=b['utc'],latest_solver_log_utc=status['updated_utc'],
        RMS_ppm=b['RMS_ppm'],mean_mT=b['mean_B_T']*1000,center_mT=b['center_Bmag_T']*1000,
        nonlinear_relative_residual=b['state_solve']['final_relative_residual'],
        max_strength=max(b['strengths']),max_disk_violation=max(0,-b['minimum_strength_disk_margin']),
        disk_feasibility_tolerance=1e-12,projected_polar_gradient_inf_scaled=status['projected_gradient_inf_scaled'],
        target_gtol_scaled=1e-6,elapsed_completed_optimizer_s=float(h[-1]['elapsed_optimizer_s']),
        elapsed_completed_continuation_s=float(h[-1]['elapsed_optimizer_s'])-old['elapsed_optimizer_s'],
        stop_verified_by='owned exec session returned exit_code1;checkpoint/log hashes and timestamps unchanged on later reads',
        earlier_independent_validation='parent results/validation_base,refined,expanded.json;candidate39000.567229ppm',
        validation_to_redo_for_current_checkpoint=['independent cold','mesh refinement','boundary expansion','ROI integral/component convergence'],
        optimizer_memory_restored=False,proposed_resume='reinitialize L-BFGS-B at saved feasible physical state;keep exact objective and bounds')
    put(H/'stop_record.json',stop)
    # Preserve original checkpoints and compare handoff copies.
    for name in ('best.json','best.sol','latest_iteration.json'):
        assert sha(C/'checkpoints'/name)==sha(H/('checkpoint_'+name))
    source=json.loads((C/'config/optimization.json').read_text())
    A=Path(source['source_run']);payload=H/'minimum_resume_payload'
    if payload.exists():raise RuntimeError('Refuse overwriting prepared handoff payload')
    for folder in ('code','config','reference','results','checkpoints','logs','plots','inputs/source_run/config','inputs/source_run/meshes/base'):
        (payload/folder).mkdir(parents=True,exist_ok=True)
    # Include the transitive local imports only.
    required=set();todo=['run_polar_continuation']
    while todo:
        mod=todo.pop()
        if mod in required:continue
        p=C/'code'/(mod+'.py')
        if not p.exists():continue
        required.add(mod)
        for node in ast.walk(ast.parse(p.read_text(encoding='utf8'))):
            if isinstance(node,ast.ImportFrom) and node.module:todo.append(node.module.split('.')[0])
            elif isinstance(node,ast.Import):todo.extend(a.name.split('.')[0] for a in node.names)
    for mod in sorted(required):shutil.copy2(C/'code'/(mod+'.py'),payload/'code'/(mod+'.py'))
    for mod in ('validate_final','plot_results','build_final_report'):
        shutil.copy2(C/'code'/(mod+'.py'),payload/'code'/(mod+'.py'))
    shutil.copy2(C/'config/case.json',payload/'config/case.json')
    shutil.copy2(A/'config/case.json',payload/'inputs/source_run/config/case.json')
    for name in ('mesh.vol','mesh_metadata.json'):shutil.copy2(A/'meshes/base'/name,payload/'inputs/source_run/meshes/base'/name)
    shutil.copy2(C/'checkpoints/best.sol',payload/'inputs/resume.sol')
    shutil.copy2(R/'results/initial_savedmesh.sol',payload/'results/initial_savedmesh.sol')
    for name in ('initial_metrics.json','gradient_validation.json'):
        shutil.copy2(R/'results'/name,payload/'results'/name)
    aggregate=dict(old);aggregate.update(callback_iterations=stop['total_completed_iterations'],
        objective_evaluations=stop['total_completed_evaluations'],gradient_evaluations=stop['total_completed_evaluations'],
        elapsed_optimizer_s=stop['elapsed_completed_optimizer_s'],stop_reason=stop['stop_reason'],solver_success=False)
    put(payload/'reference/pre_continuation_optimizer.json',aggregate)
    put(payload/'reference/pre_continuation_candidate.json',selected)
    shutil.copy2(R/'results/validation_base.json',payload/'reference/pre_continuation_cold.json')
    # This cold record is only an arbitrary probe gradient for the coordinate map test.
    # Actual current gradient will be recomputed by the first warm evaluation.
    runner=payload/'code/run_polar_continuation.py';t=runner.read_text(encoding='utf8')
    t=t.replace("initial_projected_polar_gradient_inf_scaled=pg(p0,chain(p0,g0)*scale)",
                "coordinate_probe_gradient_inf_scaled=pg(p0,chain(p0,g0)*scale),coordinate_probe_is_current_FEM_gradient=False")
    t=t.replace("    def request(p):\n","    def request(p):\n        if (ROOT/'STOP_REQUESTED').exists():raise TimeGuard('Cooperative stop requested at evaluation boundary')\n")
    t=t.replace("    except TimeGuard as exc:reason=str(exc);exception='TimeGuard'",
                "    except KeyboardInterrupt:reason='Controlled keyboard interruption;best completed state retained';exception='KeyboardInterrupt'\n    except TimeGuard as exc:reason=str(exc);exception='TimeGuard'")
    ast.parse(t);runner.write_text(t,encoding='utf8')
    with (R/'results/optimizer_history.csv').open(newline='',encoding='utf8') as f:allrows=list(csv.DictReader(f))
    allrows.extend(h)
    with (payload/'reference/pre_continuation_history.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(allrows[0]));w.writeheader();w.writerows(allrows)
    source.update(mesh_file='inputs/source_run/meshes/base/mesh.vol',initial_solution='inputs/resume.sol',
        source_run='inputs/source_run',initial_parameters=b['parameters'],max_iterations=20,time_guard_seconds=2700,
        created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),optimizer_not_started=True,
        continuation_of='Deer completed31iterations;EC2 restarts limited-memory history',prior_callback_iterations=31,
        prior_objective_evaluations=33)
    put(payload/'config/optimization.json',source)
    put(payload/'reference/deer_stop_record.json',stop)
    spec=dict(geometry='42 inner3mm squares;21 LR pairs;fixed20x20mm mains outward15deg;12mm yoke and nonlinear steel wedges',
        ROI=dict(reference_surface_z_mm=0,center_xz_mm=[0,44],full_width_mm=10,full_thickness_mm=2,shape='ellipse',
                 area_weighting='Gauss squared radius100 xuniformazimuth400;40000points'),
        objective='variance(|B|)/mean(|B|)^2;reportedRMS/CVppm;no linear detrending',
        physical_constraints='21right angles in radians,21strengths0..3;left angle=-right;no mean field floor;no stationary-gradient constraints',
        stage='stage1 magnetization only;no body rotation or position changes',ndof=676060,element_order=3,
        outer_boundary_halfwidth_mm=960,nonlinear_residual_tolerance=2e-14,
        gradient='one consistent Jacobian factorization plus42 source tangent RHS;analytic polar chain rule',
        numerical_stopping=dict(objective_scale=old['actual_objective_scale'],gtol_scaled=1e-6,ftol_scaled=1e-11),
        material=dict(mur=1.05,Hc_A_per_m=969969,Br_T=1.279843943536,steel='ma2015 PCHIP H(B);1.91T endpoint;vacuum_c1 tail,0.05Ttransition'),
        compatibility='NGSolve6.2.2608,Python3.11.9 on Deer;Python/numpy/scipy/psutil/NGSolve required;test binary mesh/sol compatibility and676060DOF',
        independence='latestwarm candidate not cold/refinement/boundary validated;earlier39000.567candidate fully validated')
    put(payload/'reference/problem_spec.json',spec)
    # Separate optional validation bundle prevents unnecessary transfer for first start check.
    vzip=H/'optional_validation_meshes.zip'
    with zipfile.ZipFile(vzip,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for folder in ('mesh_refined','boundary_expanded'):
            for name in ('mesh.vol','mesh_metadata.json'):
                z.write(A/'meshes'/folder/name,'inputs/source_run/meshes/'+folder+'/'+name)
    with zipfile.ZipFile(vzip) as z:assert z.testzip() is None
    dependencies=[C/'checkpoints/best.json',C/'checkpoints/best.sol',C/'checkpoints/latest_iteration.json',A/'meshes/base/mesh.vol',A/'meshes/base/mesh_metadata.json']
    refs=[]
    for p in dependencies:refs.append(dict(path=str(p),bytes=p.stat().st_size,sha256=sha(p)))
    validations=[json.loads((R/'results'/('validation_'+k+'.json')).read_text()) for k in ('base','refined','expanded')]
    manifest=dict(source_root=str(R),latest_continuation_root=str(C),handoff_root=str(H),stop=stop,problem=spec,
        inputs=refs,validated_predecessor=[dict(case=v['case'],RMS_ppm=v['RMS_ppm'],mean_mT=v['mean_B_T']*1000,
          center_mT=v['center_Bmag_T']*1000,ndof=v['ndof'],relative_residual=v['state_solve']['final_relative_residual'],
          cold=True,wall_s=v['validation_wall_s']) for v in validations],
        optional_validation_mesh_bundle=dict(path=str(vzip),bytes=vzip.stat().st_size,sha256=sha(vzip)),
        no_transfer_performed=True,no_EC2_command_executed=True,no_local_numerical_process_remaining_in_owned_sessions=True)
    put(H/'HANDOFF.json',manifest)
    print(json.dumps(dict(handoff=str(H/'HANDOFF.json'),minimum_payload=str(payload),optional_mesh_zip=str(vzip),stop=stop)))
if __name__=='__main__':main()
