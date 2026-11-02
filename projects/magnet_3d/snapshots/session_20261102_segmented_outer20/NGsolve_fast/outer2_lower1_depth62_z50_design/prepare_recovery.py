"""Versioned recovery: preserve v1, same geometry/bounds, boundary-only FD."""
import ast,hashlib,json,shutil,sys
from pathlib import Path
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent;N=P/'outer2_lower1_depth62_z50_boundary_design'
OLD='opt_outer2_lower1_depth62_z50_20261102_v1';NEW='opt_outer2_lower1_depth62_z50_20261102_v2'
S=P/'runs'/OLD;R=P/'runs'/NEW
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert not R.exists() and read(S/'validation/boundary_fd_validation.json')['passed']
sys.path.insert(0,str(P/'tools'))
from prepare_setup_optimization import prepare,DEFAULT_ENV
prepare(NEW,OLD,'gpu-assembly',DEFAULT_ENV,'gpu-assembly')
shutil.copy2(S/'code/run_optimize_cpu.py',R/'code/run_optimize_cpu.py')
shutil.copy2(S/'code/design3d_full30.py',R/'code/design3d_full30.py')
shutil.copytree(S/'inputs_2d',R/'inputs_2d',dirs_exist_ok=True)
for p in (S/'config').glob('*.json'):shutil.copy2(p,R/'config'/p.name)
shutil.copy2(S/'source/initial_depth60_z36_validated.json',R/'source/initial_depth60_z36_validated.json')
spec=read(R/'config/experiment.json');spec.update(resume_from_best=True,max_accepted_iterations=27,prior_optimization_iterations=3,total_iteration_budget=30,
 recovery_source_run=OLD,recovery_reason='Central outer angle reaches CAD topology boundary; exact shared-node ALE map undefined there; validated inward remeshed derivative only for such columns.')
write(R/'config/experiment.json',spec)
p=R/'code/adjoint_runtime.py';v=p.read_text()
v=v.replace("gradients={key:[] for key in rhs}","gradients={key:[] for key in rhs}\n        from design3d import HI\n        boundary_columns=[j for j in range(27,len(cfg['angles_rad'])) if HI-cfg['angles_rad'][j]<=1e-8]")
v=v.replace("d=np.eye(len(cfg['angles_rad']))[j];V=motion.make(direction=d)","if j in boundary_columns:\n                for key in gradients:gradients[key].append(None)\n                continue\n            d=np.eye(len(cfg['angles_rad']))[j];V=motion.make(direction=d)")
v=v.replace('return dict(complete=True,backend=backend','return dict(complete=not boundary_columns,boundary_fd_columns=boundary_columns,backend=backend')
p.write_text(v)
p=R/'code/evaluate_gpu_candidate.py';v=p.read_text().replace("ev.emit('gradient_complete',seconds=r['total_s'])","ev.emit('gradient_complete' if r['complete'] else 'partial_adjoint_at_CAD_boundary',seconds=r['total_s'],boundary_fd_columns=r.get('boundary_fd_columns',[]))");p.write_text(v)
p=R/'code/gpu_search.py';v=p.read_text()
needle="r=json.loads((folder/'gradient.json').read_text());assert r['complete']"
replacement="""r=json.loads((folder/'gradient.json').read_text())
        if not r['complete']:
            pending=r.get('boundary_fd_columns',[]);assert pending,'Incomplete adjoint with no diagnosed CAD boundary'
            if not (folder/'partial_adjoint.json').exists():save(folder/'partial_adjoint.json',r)
            records=[]
            for j in pending:
                h=np.deg2rad(self.spec['FD_step_deg']);rows={}
                for factor in (.5,1.,2.):
                    point=np.array(x,float);point[j]-=factor*h
                    if not valid(self.template,point):raise RuntimeError('No feasible inward CAD-boundary difference stencil')
                    rows[factor]=self.evaluate(point,f'boundary_fd{j}_{factor}')
                derivatives={}
                for key,metric,unit in [('J','J',1.),('mean_T','mean_mT',.001)]:
                    coarse=(3*center[metric]-4*rows[1.][metric]+rows[2.][metric])*unit/(2*h)
                    fine=(3*center[metric]-4*rows[.5][metric]+rows[1.][metric])*unit/h
                    error=abs(coarse-fine)/max(abs(fine),1e-12)
                    derivatives[key]=dict(coarse=coarse,fine=fine,relative_step_difference=error)
                    if error>=.03:
                        save(folder/'boundary_fd_failure.json',dict(variable=j,derivatives=derivatives))
                        raise RuntimeError('CAD-boundary finite difference not stable at original3% gradient validation gate')
                    r['gradients_per_radian'][key][j]=float(fine)
                records.append(dict(variable=j,h_deg=self.spec['FD_step_deg'],derivatives=derivatives,
                    stencil_sources={str(k):q['source_folder'] for k,q in rows.items()}))
            r.update(complete=True,boundary_fd_validation=records,
                method='Implicit adjoint except CAD topology-boundary outer columns: inward second-order remeshed differences with h/h2 stability check')
            save(folder/'gradient.json',r)
        assert r['complete']"""
assert needle in v;v=v.replace(needle,replacement);p.write_text(v)
for p in (R/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
N.mkdir(exist_ok=False)
for p in D.glob('*.py'):
 if p.name in ('prepare.py','prepare_recovery.py'):continue
 v=p.read_text(encoding='utf8').replace(OLD,NEW).replace(D.name,N.name)
 if p.name=='run_study.py':v=v.replace("assert not spec['objective_weight_pending_initial_evaluation']","assert not spec['objective_weight_pending_initial_evaluation']\n    assert read(R/'validation/boundary_recovery_regression.json')['passed']")
 (N/p.name).write_text(v,encoding='utf8')
for name in ['initial_mapping.json','segmented_configuration.json','geometry_static.json','lower_row_clearances.json','slit_scope.json','reused_geometry_cases.json',
 'yoke_connection_audit.json','geometry_mesh.json','yoke_symmetry.json','segmented_gradient_validation.json','initial_gradient.json','Taylor_checks.json',
 'initial_ROI_quadrature.json','stage_initial.begin','stage_initial.end','stage_baseline.begin','stage_baseline.end','stage_gradient.begin','stage_gradient.end',
 'motion_boundary_failure.json','boundary_fd_validation.json']:
 shutil.copy2(S/'validation'/name,R/'validation'/name)
shutil.copytree(S/'validation/slit_geometry',R/'validation/slit_geometry')
for p in (S/'output').glob('initial*.json'):shutil.copy2(p,R/'output'/p.name)
sys.path.insert(0,str(R/'code'))
from gpu_search import prepare_field
posix=lambda p:'/mnt/c/'+p.relative_to(Path('C:/')).as_posix()
provenance=[]
def transfer(src,dst):
 row=read(src/'fit_result.json');prepare_field(dst,row['angles_rad'],spec,read(R/'config/geometry_template.json'))
 shutil.copytree(src/'results/field',dst/'results/field')
 row.update(source_folder=posix(dst),reused_converged_field_source=posix(src),field_reuse_reason='Identical physical geometry,materials,accuracy; only gradient boundary handling changed')
 write(dst/'fit_result.json',row)
 if (src/'axis.csv').exists():shutil.copy2(src/'axis.csv',dst/'axis.csv')
 provenance.append(dict(source=posix(src),destination=posix(dst),field_files={p.name:sha(p) for p in (dst/'results/field').iterdir() if p.is_file()}))
transfer(S/'initial_evaluation',R/'initial_evaluation');transfer(S/'baseline',R/'baseline')
seed=S/'evaluations/eval_0003_3d21893f2cd4ed24_linesearch';transfer(seed,R/'evaluations/eval_0001_3d21893f2cd4ed24_recovery_seed')
for i,factor in enumerate((.5,1.,2.),2):transfer(S/'validation/boundary_fd'/('step_'+str(factor)),R/'evaluations'/f'eval_{i:04d}_boundary_fd_seed_{factor}')
write(R/'validation/field_reuse_provenance.json',provenance)
write(R/'validation/recovery_from_v1.json',dict(source_run=OLD,source_candidate=seed.name,original_initial_comparison_preserved=True,
 starting_angles_rad=read(seed/'fit_result.json')['angles_rad'],prior_iterations=3,remaining_iterations=27,physical_conditions_and_tolerances_unchanged=True,
 new_gradient_rule='Only outer CAD topology boundary columns: validated inward second-order remeshed FD; all other columns retain exact adjoint',boundary_FD_relative_validation_gate=.03))
clock=read(S/'task_timing.json');q=read(S/'validation/boundary_fd_validation.json');clock['stages'].append(dict(stage='boundary_fd_validation',attempt=1,started_utc=q['started_utc'],finished_utc=q['finished_utc'],wall_s=q['elapsed_s'],exit_code=0,status='completed'))
clock['scope']+=' Includes original failed optimization and numerical recovery; no physical/tolerance relaxation.';write(R/'task_timing.json',clock)
write(R/'validation/previous_designs_before.json',{p.relative_to(P).as_posix():sha(p) for root in (S/'code',S/'config',S/'output',D) for p in root.rglob('*') if p.is_file()})
write(R/'validation/code_manifest.json',{p.relative_to(R).as_posix():sha(p) for p in (R/'code').iterdir() if p.is_file()})
print(json.dumps(dict(run=NEW,drivers=str(N),remaining_iterations=27,reused_converged_fields=len(provenance),new_field_solves=0)))
