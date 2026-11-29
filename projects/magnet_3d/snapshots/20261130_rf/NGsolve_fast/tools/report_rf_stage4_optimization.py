"""Summarize already saved RF optimization jobs; never imports a FEM solver.

Default inputs are the five Chapter-four integration controls. Missing or
running controls remain explicitly pending. Output JSON/TXT are derived reports
only; source runs, snapshots, reference and result archives are never changed.
The separate workflow audit owns full archive/member/native SHA verification.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONTROLS = ('rf4_pcb_optimization_20261129_v1',
                    'rf4_pcb_optimization_fine_20261129_v1',
                    'rf4_litz_optimization_20261129_v1',
                    'rf4_pcb_optimization_finer_20261129_v1',
                    'rf4_pcb_optimization_p2_20261129_v1')
DEFAULT_OUTPUT = 'gui/validation/RF_STAGE4_INTEGRATION_20261129'
ACCELERATION = 'gui/validation/RF_STAGE4_ACCELERATION_20261129.json'
METRICS = ('snr_terminal', 'q_internal', 'resistance_ohm', 'inductance_H', 'terminal_signal_rms_V')
ROLES = ('baseline', 'best', 'baseline_refined', 'best_refined', 'selected_final')
FIXED_SECTIONS = ('source_dc', 'receiver', 'materials', 'coatings', 'litz', 'optimization')
TERMINAL = ('completed', 'failed', 'cancelled', 'interrupted')
TEST_LOGS = ('gui/validation/RF_STAGE4_RF_TESTS_FINAL_20261129.log',
             'gui/validation/RF_STAGE4_DC_COMPATIBILITY_20261129.log',
             'gui/validation/RF_STAGE4_DC_HTTP_RETEST_20261129.log',
             'runs/rf4_gpu_probe_20261129_v1/all_rf_frontend_tests.log')
GUI_QA = 'runs/rf4_gpu_probe_20261129_v1/gui_verification.json'
P2_DOF_PROBE = 'runs/rf4_p2_dof_probe_20261129_v1/validation/p2_space_counts.json'


def read(path, default=None):
    path = Path(path)
    if not path.is_file():
        return {} if default is None else default
    return json.loads(path.read_text(encoding='utf-8-sig'),
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError('Nonfinite JSON: '+value)))


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def sha_file(path):
    result = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024**2), b''):
            result.update(chunk)
    return result.hexdigest()


def contained(root, relative):
    if not isinstance(relative, str) or Path(relative).is_absolute() or '..' in Path(relative).parts:
        raise ValueError('Expected a workspace-relative data path')
    target = (root/relative).resolve()
    if not target.is_relative_to(root.resolve()) or (root/relative).is_symlink():
        raise ValueError('Data path escapes workspace: '+relative)
    return target


def proof(root, path):
    path = Path(path)
    return dict(path=path.relative_to(root).as_posix(), sha256=sha_file(path), bytes=path.stat().st_size) if path.is_file() else None


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def percent_change(before, after):
    return 100*(after/before-1) if finite(before) and finite(after) and before != 0 else None


def compact_item(item):
    if not item:
        return None
    design = item.get('design', {})
    return {**{key:item.get(key) for key in ('key','phase','evaluation_index','status','parameters','metrics',
                                           'report_id','directory','mesh_controls','elapsed_s')},
            'inner_diameter_mm':design.get('coil',{}).get('inner_diameter_m',0)*1000,
            'turns':design.get('coil',{}).get('turns'), 'design_digest':digest(design),
            'physical_design_digest':digest({key:value for key,value in design.items() if key not in ('numerics','optimization')})}


def maximum(reports, path):
    values=[]
    for item in reports:
        for part in path.split('.'):
            item=item.get(part) if isinstance(item,dict) else None
        if finite(item):values.append(item)
    return max(values) if values else None


def candidate_evidence(job, row, initial, project_hash):
    """Read signatures/metrics only. Native solutions are never deserialized."""
    if row.get('status') != 'accepted' or not isinstance(row.get('evaluation_index'), int):
        return None
    directory = job/'optimization_work'/f'eval_{row["evaluation_index"]:05d}'
    report_path = directory/'output/rf_device/result.json'
    report = read(report_path)
    if not report:
        return dict(index=row['evaluation_index'], available=False)
    design=report.get('design', {})
    reports=report.get('frequency_reports', [])
    signed=digest({key:value for key,value in report.items() if key!='id'})
    return dict(index=row['evaluation_index'],phase=row.get('phase'),available=True,
        report_sha256=sha_file(report_path),report_id=report.get('id'),
        sealed_report_digest_matches=report.get('id')=='rfresult_'+signed,
        design_id_matches=report.get('design_id')=='rfdesign_'+digest(design),
        fixed_design_sections={key:design.get(key)==initial.get(key) for key in FIXED_SECTIONS},
        fixed_project_matches=sha_file(directory/'rf_project.json')==project_hash,
        frequency_solutions=report.get('frequency_solutions'),new_FEM_solves=report.get('new_FEM_solves'),
        central_complex_dofs=report.get('em',{}).get('complex_dofs'),
        central_elements=report.get('em',{}).get('elements'),
        native_mesh_sha256=report.get('files',{}).get('output/rf_device/native/mesh.native.json',{}).get('sha256'),
        all_frequencies_accepted=bool(reports) and all(x.get('accepted') is True for x in reports),
        maximum_linear_residual=maximum(reports,'true_relative_residual'),
        maximum_power_balance=maximum(reports,'power_balance_relative'),
        maximum_eqs_residual=maximum(reports,'dielectric.relative_residual'),
        maximum_eqs_power_balance=maximum(reports,'dielectric.power_balance_relative'),
        maximum_eqs_floating_charge_balance=maximum(reports,'dielectric.floating_charge_balance_relative'),
        maximum_eqs_energy_quadrature_change=maximum(reports,'dielectric.quadrature_refinement_relative'),
        circuit_interpolation_verified=report.get('circuit',{}).get('interpolation',{}).get('verified'),
        roi_quadrature_converged=report.get('nmr',{}).get('excitation',{}).get('quadrature_convergence',{}).get('converged'))


def audit_index(root):
    values={}
    for path in sorted((root/'runs').glob('rf4_opt_audit_*/validation/rf_optimization_audit.json')):
        value=read(path)
        if value.get('job_id'):
            values[value['job_id']]=dict(evidence=proof(root,path),status=value.get('status'),
                archive_id=value.get('archive_id'),archive_all_members_sha256_verified=value.get('archive_all_members_sha256_verified'),
                run_result_files_sha256_verified=value.get('run_result_files_sha256_verified'),
                original_dc_native_files_verified=value.get('original_dc_native_files_verified'),
                portable_design_matches_selected_refined=value.get('portable_design_matches_selected_refined'),
                numerical_recomputations=value.get('numerical_recomputations'), native_deserializations=value.get('native_deserializations'))
    return values


def test_evidence(root):
    paths={root/name for name in TEST_LOGS}
    for pattern in ('RF_STAGE4*FRONTEND*.log','RF_STAGE4*UI*.log','RF_STAGE4*SAVEDRESULT*.log'):
        paths.update((root/'gui/validation').glob(pattern))
    rows=[]
    for path in sorted(paths):
        if not path.is_file():continue
        contents=path.read_text(encoding='utf-8-sig')
        lines=contents.splitlines()
        summaries=[line for line in lines if re.search(r'\d+ passed(?:,| in|$)',line)]
        summary=summaries[-1] if summaries else None
        counts={}
        for label,pattern in [('passed',r'(\d+) passed'),('failed',r'(\d+) failed'),('skipped',r'(\d+) skipped'),
                              ('subtests_passed',r'(\d+) subtests passed')]:
            matches=re.findall(pattern,summary or '')
            counts[label]=int(matches[-1]) if matches else 0
        if summary is None:
            for label in ('pass','fail','skipped'):
                match=re.findall(r'^(?:#|ℹ)\s+'+label+r' (\d+)$',contents,re.M)
                if match:counts[{'pass':'passed','fail':'failed','skipped':'skipped'}[label]]=int(match[-1])
        rows.append(dict(evidence=proof(root,path),summary=summary,counts=counts,
            environment_note=('One localhost HTTP test was blocked by sandbox WinError 10013 and rerun successfully in RF_STAGE4_DC_HTTP_RETEST_20261129.log; this is not a remaining failing application test.'
                if path.name=='RF_STAGE4_DC_COMPATIBILITY_20261129.log' else None)))
    latest='gui/validation/RF_STAGE4_ALL_FRONTEND_20261129.log'
    if (root/latest).is_file():
        for row in rows:
            name=row['evidence']['path']
            if 'frontend' in name.lower() and name != latest:
                row['superseded_by']=latest
    return rows


def summarize_control(root, name, audits):
    if not re.fullmatch(r'[A-Za-z0-9_-]+', name):
        raise ValueError('Invalid control run name')
    control=root/'runs'/name
    request=read(control/'validation/optimization_request.json')
    link=read(control/'validation/job.json')
    if not link.get('id'):
        return dict(control_run=name,status='not_started_or_queued',complete=False,
                    measured_whole_gui_elapsed_s=None,source_rf=request.get('source_rf'),
                    note='No completed managed-job link yet; no result or timing is inferred.')
    if not re.fullmatch(r'rf_[0-9]{8}_[0-9]{6}_[a-f0-9]{8}',link['id']):
        raise ValueError('Invalid managed RF job identifier')
    job=root/'runs'/link['id']
    state=read(job/'rf_status.json')
    host=read(control/'validation/host.json')
    child_host=read(job/'rf_host.json')
    summary_path=job/'output/rf_optimization/result.json'
    summary=read(summary_path)
    initial_record=read(job/'rf_design.json')
    initial=initial_record.get('design',{})
    project_path=job/'rf_project.json'
    project=read(project_path)
    result_path=job/'output/rf_device/result.json'
    result=read(result_path)
    finished=state.get('status') in TERMINAL and bool(host)
    status=state.get('status', 'queued')
    history=summary.get('history', [])
    project_hash=sha_file(project_path) if project_path.is_file() else None
    evidence=[candidate_evidence(job,row,initial,project_hash) for row in history]
    evidence=[row for row in evidence if row is not None]
    archive=read(job/'rf_archive.json')
    archive_info=None
    if archive:
        path=contained(root,'gui/projects/'+archive['filename'])
        archive_info={**archive,'artifact':proof(root,path),
                      'artifact_size_matches':path.is_file() and path.stat().st_size==archive.get('bytes'),
                      'full_member_integrity_audit':audits.get(link['id'])}
    validation=summary.get('validation',{})
    failed=[]
    for group in ('baseline_changes','best_changes'):
        for metric,value in validation.get(group,{}).items():
            if finite(value) and value>validation.get('relative_tolerance',.01):
                failed.append(dict(role=group,metric=metric,relative_change_percent=100*value,
                                   tolerance_percent=100*validation.get('relative_tolerance',.01)))
    items={key:compact_item(summary.get(key)) for key in ROLES}
    metrics=lambda role: (items.get(role) or {}).get('metrics') or {}
    improvement={pair:{metric:percent_change(metrics(before).get(metric),metrics(after).get(metric)) for metric in METRICS}
                 for pair,before,after in [('search_coarse','baseline','best'),('independent_refined','baseline_refined','best_refined')]}
    searched=sorted([row for row in history if row.get('status')=='accepted' and row.get('phase') in ('baseline','search')],
                    key=lambda row:row.get('snr') or -math.inf,reverse=True)
    separation=None
    if len(searched)>1 and finite(searched[0].get('snr')) and searched[0]['snr']>0:
        separation=dict(first_parameters=searched[0]['parameters'],second_parameters=searched[1]['parameters'],
            relative_snr_gap_percent=100*(searched[0]['snr']-searched[1]['snr'])/searched[0]['snr'],
            certification='Not a certified ranking of near-tied candidates: only initial and chosen designs receive final independent refinement.')
    parameters=[dict(p,initial_value=_get_path(initial,p['path'])) for p in initial.get('optimization',{}).get('parameters',[]) if p.get('enabled')]
    selected=summary.get('selected_final') or {}
    output_matches=(bool(result) and result.get('design')==selected.get('design') and
                    result.get('nmr',{}).get('snr_terminal_ideal_t0')==(selected.get('metrics')or{}).get('snr_terminal'))
    return dict(control_run=name,job_id=link['id'],status=status,complete=finished,
        termination_reason=summary.get('termination_reason'),validated_final=summary.get('validated_final',False),
        measured_whole_gui_elapsed_s=host.get('elapsed_s') if finished else None,
        whole_gui_timing_scope='The same App.rf.optimize service used by the GUI: direct API call through preparation, CAD/remeshing, search, two refinements, archive publication and lease release. Browser rendering and HTTP transport are not timed.',
        optimizer_checkpoint_elapsed_s=summary.get('elapsed_s'),child_host_elapsed_s=child_host.get('elapsed_wall_seconds'),
        total_optimizer_speedup_vs_serial=None,serial_optimizer_reference_executed=False,
        evaluations=summary.get('evaluations',0),max_evaluations=initial.get('optimization',{}).get('max_evaluations'),
        max_seconds=initial.get('optimization',{}).get('max_seconds'),
        budget_outcome='budget-limited; not optimizer convergence' if summary.get('termination_reason')=='budget_exhausted' else summary.get('termination_reason'),
        exit_evidence=dict(control_host_status=host.get('status'),worker_status=status,
            worker_error=state.get('error'),host_cleanup_pending=child_host.get('cleanup_pending'),
            owned_processes_stopped=child_host.get('owned_processes_stopped'),external_cleanup_confirmed=child_host.get('external_cleanup_confirmed'),
            numeric_exit_code=child_host.get('returncode'),numeric_exit_code_recorded='returncode' in child_host),
        source_rf=request.get('source_rf'),static_FEM_solves=host.get('static_FEM_solves'),
        model=dict(kind=initial.get('coil',{}).get('kind'),coil=initial.get('coil'),pcb=initial.get('pcb'),litz=initial.get('litz'),
                   roi=project.get('roi'),body_count=len(project.get('bodies',[])),
                   scope='Small synthetic Chapter-three fixture, not the user\'s complete production magnet array or a measured RF coil'),
        execution=dict(backend=initial.get('numerics',{}).get('linear_backend'),threads=initial.get('numerics',{}).get('worker_threads'),
                       finite_element_order=initial.get('numerics',{}).get('order'),
                       max_complex_dofs=initial.get('numerics',{}).get('max_complex_dofs'),
                       reuse_eqs_order=initial.get('numerics',{}).get('reuse_eqs_order'),
                       request_arguments=request.get('arguments'),runtime=read(job/'validation/rf_worker_runtime.json')),
        parameters=parameters,fixed_source=dict(source_dc=initial.get('source_dc'),project_file_sha256=project_hash,
            section_digests={key:digest(initial.get(key)) for key in FIXED_SECTIONS},
            all_recorded_candidate_sections_equal=all(all(row.get('fixed_design_sections',{}).values()) and row.get('fixed_project_matches') for row in evidence) if evidence else None),
        results=items,improvement_percent=improvement,
        selected_parameters_changed=(items['baseline']['parameters']!=items['best']['parameters']) if items['baseline'] and items['best'] else None,
        nearby_candidate_separation=separation,
        numerical_validation=validation,refinement_changes_percent={group:{key:value*100 for key,value in validation.get(group,{}).items()}
                                                                  for group in ('baseline_changes','best_changes')},
        refinement_metrics_exceeding_one_percent=failed,history=history,numerical_acceptance=evidence,
        saved_result=dict(result_id=result.get('id'),selected_refined_matches_output=output_matches,
            optimization_summary_matches_output=result.get('optimization')==summary if result else None,
            summary_digest_matches=summary.get('digest')==digest({k:v for k,v in summary.items() if k!='digest'}) if summary else None,
            selected_phase=selected.get('phase'),archive=archive_info,audit=audits.get(link['id'])),
        evidence={key:proof(root,path) for key,path in [('control_host',control/'validation/host.json'),
             ('optimization_request',control/'validation/optimization_request.json'),('summary',summary_path),
             ('result',result_path),('initial_design',job/'rf_design.json'),('runtime_manifest',job/'validation/rf_runtime_manifest.json')]})


def _get_path(value,path):
    for part in path.split('.'):
        value=value[int(part)] if isinstance(value,list) else value[part]
    return value


def remeshing_observations(jobs):
    """Compare nominally equivalent remeshing controls without calling them one mesh."""
    observations=[]
    for i,old in enumerate(jobs):
        for new in jobs[i+1:]:
            if not old.get('results') or not new.get('results') or old.get('source_rf')!=new.get('source_rf'):
                continue
            if old.get('execution',{}).get('finite_element_order')!=new.get('execution',{}).get('finite_element_order'):
                continue
            fixed_a=old.get('fixed_source',{}).get('section_digests',{})
            fixed_b=new.get('fixed_source',{}).get('section_digests',{})
            if any(fixed_a.get(key)!=fixed_b.get(key) for key in FIXED_SECTIONS if key!='optimization'):
                continue
            for old_role,new_role in [('baseline_refined','baseline'),('best_refined','best')]:
                a,b=old['results'].get(old_role),new['results'].get(new_role)
                if not a or not b or a.get('status')!='accepted' or b.get('status')!='accepted' or a.get('parameters')!=b.get('parameters'):
                    continue
                if a.get('physical_design_digest')!=b.get('physical_design_digest'):
                    continue
                ac,bc=a.get('mesh_controls')or{},b.get('mesh_controls')or{}
                if not ac or set(ac)!=set(bc) or not all(finite(value) and finite(bc[key]) and math.isclose(value,bc[key],rel_tol=1e-14,abs_tol=0.) for key,value in ac.items()):
                    continue
                ae=next((x for x in old['numerical_acceptance'] if x['index']==a['evaluation_index']),{})
                be=next((x for x in new['numerical_acceptance'] if x['index']==b['evaluation_index']),{})
                observations.append(dict(previous_control=old['control_run'],new_control=new['control_run'],
                    previous_role=old_role,new_role=new_role,parameters=a['parameters'],
                    nominal_mesh_controls_match=True,mesh_controls_bitwise_equal=ac==bc,
                    previous_mesh_controls=ac,new_mesh_controls=bc,
                    previous_complex_dofs=ae.get('central_complex_dofs'),new_complex_dofs=be.get('central_complex_dofs'),
                    previous_elements=ae.get('central_elements'),new_elements=be.get('central_elements'),
                    previous_native_mesh_sha256=ae.get('native_mesh_sha256'),new_native_mesh_sha256=be.get('native_mesh_sha256'),
                    saved_mesh_hashes_equal=ae.get('native_mesh_sha256')==be.get('native_mesh_sha256'),
                    metric_changes_percent={key:percent_change((a.get('metrics')or{}).get(key),(b.get('metrics')or{}).get(key)) for key in METRICS},
                    interpretation='Independent remeshing at nominally equal h can differ; it is not the same-mesh solver-equivalence test. Float rounding differences are recorded, not proven to be the sole cause.'))
    return observations


def discretization_series(jobs):
    """Keep p/h observations for each physical design, without claiming convergence."""
    groups={}
    for job in jobs:
        if not job.get('results'):
            continue
        seen=set()
        for role in ('baseline','best','baseline_refined','best_refined'):
            row=job['results'].get(role)
            if not row or row.get('status')!='accepted' or row['evaluation_index'] in seen:
                continue
            seen.add(row['evaluation_index'])
            physical=dict(source_rf=job['source_rf'],parameters=row['parameters'],
                physical_design_digest=row['physical_design_digest'],
                project_file_sha256=job['fixed_source']['project_file_sha256'],
                fixed_sections={k:v for k,v in job['fixed_source']['section_digests'].items() if k!='optimization'})
            key=digest(physical)
            group=groups.setdefault(key,dict(kind=job['model']['kind'],parameters=row['parameters'],
                source_rf=job['source_rf'],observations=[]))
            evidence=next((x for x in job['numerical_acceptance'] if x['index']==row['evaluation_index']),{})
            group['observations'].append(dict(control=job['control_run'],role=role,
                evaluation_index=row['evaluation_index'],order=job['execution']['finite_element_order'],
                mesh_controls=row.get('mesh_controls'),complex_dofs=evidence.get('central_complex_dofs'),
                metrics=row.get('metrics'),native_mesh_sha256=evidence.get('native_mesh_sha256')))
    return [value for value in groups.values() if len(value['observations'])>1]


def latest_numerical_findings(jobs):
    latest={}
    for job in jobs:
        kind=job.get('model',{}).get('kind')
        if not kind:
            continue
        latest[kind]=dict(kind=kind,control=job['control_run'],job_id=job.get('job_id'),
            complete=job['complete'],validated_final=job['validated_final'],
            order=job['execution']['finite_element_order'],
            refinement_metrics_exceeding_tolerance=job['refinement_metrics_exceeding_one_percent'],
            conclusion=('Refinement still pending; no accuracy acceptance is inferred.' if not job['complete'] else
                'Initial and selected designs passed the configured refinement comparison; physical validation remains separate.' if job['validated_final'] else
                'Optimization workflow completed but the requested discretization target was not met. Results remain provisional; further mesh and loss convergence assessment is required.'))
    return list(latest.values())


def study_totals(jobs):
    totals={}
    for job in jobs:
        kind=job.get('model',{}).get('kind')
        if not kind:
            continue
        row=totals.setdefault(kind,dict(kind=kind,completed_jobs=0,evaluations=0,measured_elapsed_s=0.,controls=[]))
        if job['complete'] and finite(job.get('measured_whole_gui_elapsed_s')):
            row['completed_jobs']+=1
            row['evaluations']+=job['evaluations']
            row['measured_elapsed_s']+=job['measured_whole_gui_elapsed_s']
            row['controls'].append(job['control_run'])
            row['latest_completed_job']=dict(control=job['control_run'],evaluations=job['evaluations'],
                measured_elapsed_s=job['measured_whole_gui_elapsed_s'],order=job['execution']['finite_element_order'])
    return list(totals.values())


def build_report(root=ROOT, controls=DEFAULT_CONTROLS):
    root=Path(root).resolve()
    acceleration=read(root/ACCELERATION)
    comparisons=[]
    for row in acceleration.get('rows',[]):
        if row.get('mode')=='pipeline':
            comparison={key:row.get(key) for key in ('run','kind','source_rf','complex_dofs','backend','threads','elapsed_s',
                               'baseline_run','speedup_vs_same_mesh_umfpack1','full_pipeline_snr','Qinternal')}
            source_id=row.get('source_rf')
            if isinstance(source_id,str) and re.fullmatch(r'rf_[0-9]{8}_[0-9]{6}_[a-f0-9]{8}',source_id):
                comparison['finite_element_order']=read(root/'runs'/source_id/'rf_design.json').get('design',{}).get('numerics',{}).get('order')
            comparisons.append(comparison)
    audits=audit_index(root)
    jobs=[summarize_control(root,name,audits) for name in controls]
    return dict(format='rf-stage4-integration/1.0',generated_at=datetime.now(timezone.utc).isoformat(),
        data_only=True,new_FEM_solves=0,native_deserializations=0,
        all_requested_jobs_finished=all(row['complete'] for row in jobs),
        scope='Measured whole managed-GUI optimization elapsed time and numerical checks of existing results',
        whole_optimizer_speedup=dict(measured=False,value=None,reason='No serial CPU rerun of the entire optimizer with identical candidate/remesh/refinement history has been performed.'),
        separate_same_mesh_pipeline_acceleration=dict(evidence=proof(root,root/ACCELERATION),
            scope=acceleration.get('scope'),comparisons=comparisons,
            warning='These speedup ratios apply to one full RF evaluation on the same saved mesh; they are not measured speedup ratios of the full optimizer.'),
        jobs=jobs,independent_remeshing_observations=remeshing_observations(jobs),
        discretization_series=discretization_series(jobs),
        latest_numerical_findings=latest_numerical_findings(jobs),
        study_totals=study_totals(jobs),
        study_total_scope='Sum of the measured API job windows, including additional independent convergence-study reruns. It is not the duration of one optimizer job; idle gaps and manual investigation are excluded.',
        p2_dof_only_probe=dict(evidence=proof(root,root/P2_DOF_PROBE),results=read(root/P2_DOF_PROBE)),
        software_tests=test_evidence(root),test_count_note='Overlapping suites and retests are linked, not added into a cumulative pass count.',
        graphical_integration_qa=dict(evidence=proof(root,root/GUI_QA),results=read(root/GUI_QA)),limitations=[
            'All completed example searches are budget limited unless an explicit local_pattern_complete reason is recorded; no global optimum is established.',
            'Independent refinement compares only the initial and selected candidates. Close search candidates are not separately ranked with certified mesh accuracy.',
            'A 1% refinement check is a discretization check, not an accuracy guarantee for RF material laws, plating, manufacturing or measurements.',
            'The examples use a compact synthetic DC fixture, not the full user magnet assembly or a measured production coil.',
            'The same-mesh backend speedups were measured at the reported source polynomial order; they are not measured speedups of a higher-order optimization run.',
            'PCB and Litz cases have different copper cross sections, positions and modeling assumptions; their absolute SNR/Q cannot establish technology superiority.',
            'VNA validation and material/product identification are not performed. Litz strand/product properties remain fixed assumptions.',
            'Archive/member/native-file hash integrity is audited separately; this report links those audit records and records the complete archive artifact SHA256.'])


def fmt(value, digits=6):
    return format(value,f'.{digits}g') if finite(value) else '未取得'


def duration_text(value):
    if not finite(value):
        return '未取得'
    minutes,seconds=divmod(value,60)
    return f'{int(minutes)}分{seconds:.1f}秒'


def render_text(report):
    lines=['RF第4章 GUI最適化 統合検証（保存済みデータからの集計）',
           '作成UTC: '+report['generated_at'],
           'この集計による新規FEM求解: 0 / ネイティブ場の読込: 0',
           '全対象の終了: '+('確認済み' if report['all_requested_jobs_finished'] else '未完了の実行を含む')]
    for finding in report.get('latest_numerical_findings',[]):
        if not finding['complete']:
            verdict='最終細分化評価中。精度合格とは判定しない。'
        elif finding['validated_final']:
            verdict='初期・選択候補の細分化比較に合格。実物との一致保証は別。'
        else:
            verdict='精度未認定。受理場と探索結果は保存したが、1%の細分化目標は未達。メッシュ・損失の追加収束検討が必要。'
        lines.append(f"最新の{finding['kind'].upper()}判定（RF次数{finding['order']}）: {verdict}")
    for total in report.get('study_totals',[]):
        lines.append(f"{total['kind'].upper()}の実行合計: {total['completed_jobs']}ジョブ / {total['evaluations']}評価 / {duration_text(total['measured_elapsed_s'])}（{fmt(total['measured_elapsed_s'],10)}秒）。")
        latest=total.get('latest_completed_job')
        if latest and total['completed_jobs']>1:
            lines.append(f"  うち最終ジョブ: RF次数{latest['order']} / {latest['evaluations']}評価 / {duration_text(latest['measured_elapsed_s'])}。")
    lines.append('合計は追加の収束検討を含む各APIジョブの計時区間の和。単一の最適化時間ではなく、ジョブ間の待機・手動調査も含まない。')
    lines += ['',
           '計時の範囲',
           '主値はGUIと同じApp.rf.optimize API呼出から、条件準備・CAD/再メッシュ・全候補・初期/最良の細分化・保存・ロック解放までの実測。',
           'ブラウザの描画・HTTP通信時間は含まない。既存の静磁場を固定して利用し、静磁場の再計算は行わない。',
           'CPU1で同じ最適化履歴を再実行していないため、最適化全体の高速化倍率は未測定。',
           '別途測定した同一メッシュでの1候補全RF評価の倍率を、最適化全体の倍率として扱わない。','',
           '別測定: 同一メッシュの1候補全RF評価',
           '保存メッシュの読込後から周波数掃引・回路・NMR・保存を計時。CAD/メッシュ生成とメッシュ読込はこの比較の計時に含まない。']
    for row in report['separate_same_mesh_pipeline_acceleration']['comparisons']:
        lines.append(f"  {row['kind']} {row['backend']}/{row['threads']}thread / RF次数{row.get('finite_element_order')}: {fmt(row['elapsed_s'])}秒 / CPU1比 {fmt(row['speedup_vs_same_mesh_umfpack1'])}倍")
    lines.append('  この倍率を異なる次数（P2）の最適化や別規模のモデルへそのまま適用しない。')
    for job in report['jobs']:
        lines += ['', '実行: '+job['control_run'], '状態: '+job['status']]
        if not job.get('job_id'):
            lines += ['開始またはmanaged jobの保存待ち。数値・時間は推定しない。'];continue
        lines += ['managed job: '+job['job_id'],
                  'GUI全体実測: '+fmt(job['measured_whole_gui_elapsed_s'])+'秒 / worker探索・検証: '+fmt(job['optimizer_checkpoint_elapsed_s'])+'秒',
                  f"予算/探索停止理由: {job['evaluations']}/{job['max_evaluations']}評価、時間上限{fmt(job['max_seconds'])}秒、理由={job['termination_reason']}",
                  '数値精度: '+('初期/選択候補の細分化チェックを通過' if job['validated_final'] else '未認定' if job['complete'] else '評価中・未認定'),
                  '実行: '+str(job['execution']['backend'])+' / '+str(job['execution']['threads'])+' threads / RF次数 '+str(job['execution']['finite_element_order']),
                  '固定DC: '+str((job['fixed_source']['source_dc']or{}).get('result_id')),
                  '条件固定照合: '+str(job['fixed_source']['all_recorded_candidate_sections_equal']),
                  '候補                 内径mm        SNR          Qinternal      R[ohm]       L[H]']
        for role in ROLES:
            item=job['results'][role]
            if not item:continue
            metrics=item.get('metrics') or {}
            lines.append(f"  {role:18} {fmt(item['inner_diameter_mm']):>8} {fmt(metrics.get('snr_terminal')):>13} {fmt(metrics.get('q_internal')):>13} {fmt(metrics.get('resistance_ohm')):>13} {fmt(metrics.get('inductance_H')):>13}")
        fine_improvement=job['improvement_percent']['independent_refined']['snr_terminal']
        fine_improvement_display=0. if finite(fine_improvement) and abs(fine_improvement)<1e-8 else fine_improvement
        lines += ['SNR改善: 探索メッシュ '+fmt(job['improvement_percent']['search_coarse']['snr_terminal'])+'% / 独立細分化どうし '+fmt(fine_improvement_display)+'%',
                  '最終表示はselected_final。受理済みならrefine_bestの場・条件を保存。探索bestとは区別する。']
        if job.get('selected_parameters_changed') is False:
            lines.append('探索で初期寸法を維持し、設計改善は得ていない。同じ形状を独立再評価した丸め誤差を改善と解釈しない。')
        for group,changes in job['refinement_changes_percent'].items():
            if changes:lines.append('  '+group+' [%]: '+', '.join(key+'='+fmt(value) for key,value in changes.items()))
        validation=job['numerical_validation']
        lines += ['  順位反転='+str(validation.get('rank_reversed'))+' / 初期に対する改善が推定離散化差を超える='+str(validation.get('improvement_exceeds_discretization_uncertainty'))]
        if job['refinement_metrics_exceeding_one_percent']:
            lines.append('  1%超過: '+', '.join(row['role']+'/'+row['metric']+'='+fmt(row['relative_change_percent'])+'%' for row in job['refinement_metrics_exceeding_one_percent']))
        near=job['nearby_candidate_separation']
        if near:
            lines.append('  探索上位2候補のSNR差='+fmt(near['relative_snr_gap_percent'])+'%。上位候補すべての細分化比較ではなく、僅差の順位は認定しない。')
        saved=job['saved_result']
        lines.append('最終条件/場対応='+str(saved['selected_refined_matches_output'])+' / summary対応='+str(saved['optimization_summary_matches_output']))
        if saved['archive']:
            archive=saved['archive'];artifact=archive.get('artifact') or {}
            lines += ['保存: '+archive['filename'], '  archive SHA256: '+str(artifact.get('sha256')),
                      '  保存データ監査: '+str((saved.get('audit')or{}).get('status')),
                      '  監査記録: '+str(((saved.get('audit')or{}).get('evidence')or{}).get('path'))]
    if report.get('discretization_series'):
        lines += ['', '同じ物理設計での次数・メッシュ寸法の評価履歴']
        for series in report['discretization_series']:
            lines.append('  '+series['kind']+' / '+json.dumps(series['parameters'],ensure_ascii=False))
            lines.append('    control / role: 次数 / maxh[mm] / DOF / SNR / Q / R[ohm] / L[H]')
            for row in series['observations']:
                metrics=row.get('metrics')or{}
                maxh=(row.get('mesh_controls')or{}).get('maxh_m')
                lines.append('    '+row['control']+'/'+row['role']+': '+str(row['order'])+' / '+fmt(maxh*1000 if finite(maxh) else None)+' / '+str(row['complex_dofs'])+' / '+' / '.join(fmt(metrics.get(key)) for key in ('snr_terminal','q_internal','resistance_ohm','inductance_H')))
        lines.append('  次数とhが両方異なる行の差は、次数変更だけの効果ではない。履歴の差から未完了の細分化判定を推定しない。')
        lines.append('  連続した1回のh細分化での1%判定と、異なる次数・より細かい離散化まで含む厳密な収束保証は異なる。')
    if report.get('independent_remeshing_observations'):
        lines += ['', '名目同寸法での独立再メッシュの確認']
        for item in report['independent_remeshing_observations']:
            changes=item['metric_changes_percent']
            lines.append(f"  {item['previous_control']}/{item['previous_role']} → {item['new_control']}/{item['new_role']}: DOF {item['previous_complex_dofs']}→{item['new_complex_dofs']}, SNR差{fmt(changes['snr_terminal'])}%, Q差{fmt(changes['q_internal'])}%")
            lines.append('    hのビット一致='+str(item['mesh_controls_bitwise_equal'])+' / 保存メッシュSHA一致='+str(item['saved_mesh_hashes_equal']))
        lines.append('  名目同じメッシュ寸法の再生成でもメッシュが異なる場合がある。同じ保存メッシュ上でのソルバー数値一致と区別する。')
        lines.append('  浮動小数点末尾の寸法差は記録するが、それだけがメッシュ差の原因とは断定しない。')
    probe=report.get('p2_dof_only_probe',{})
    if probe.get('evidence'):
        lines += ['', 'P2空間の自由度確認（保存メッシュの読込・空間構築のみ）']
        for row in probe.get('results',{}).get('rows',[]):
            p2=next((space for space in row.get('spaces',[]) if space.get('order')==2),{})
            lines.append('  '+row['label']+': MQS '+str(p2.get('magnetic_complex_dofs'))+' / EQS '+str(p2.get('eqs_complex_dofs'))+' DOF')
        lines.append('  組立・求解・再メッシュ各0。500k DOF制限内でも因子化メモリや数値収束は別途確認が必要。')
    lines += ['', 'ソフトウェア検証']
    for test in report.get('software_tests',[]):
        if test.get('superseded_by'):continue
        lines.append('  '+test['evidence']['path']+': '+(test['summary'] or str(test['counts'])))
        if test.get('environment_note'):
            lines.append('    localhost HTTP 1件はsandboxのWinError 10013。環境を切り分けた同一テスト再実行は合格（上記RETEST記録）。')
    qa=report.get('graphical_integration_qa',{}).get('evidence')
    if qa:lines.append('  実GUI操作・アーカイブ再読込の検証: '+qa['path'])
    lines.append('  重複する部分テストや再実行の件数は合算しない。frontendは最新の全体実行を主記録とする。')
    lines += ['', '適用範囲・限界',
              '小規模の合成モデルによる動作・数値検証。ユーザーの実機磁石配列の絶対Q/SNR保証ではない。',
              '評価回数上限で終了した探索は収束や大域最適性を意味しない。',
              '1%判定は初期と選択候補の離散化差の確認。材料、めっき、製造、実測との誤差は別に残る。',
              'PCBとリッツ線は銅量・配置・仮定が異なるため、絶対SNR/Q比から製法の優劣を結論しない。',
              'VNAによる検証・材料同定は未実施。',
              '保存ファイル全件のSHA監査は別担当のaudit記録を参照。']
    return '\n'.join(lines)+'\n'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--controls',nargs='+',default=DEFAULT_CONTROLS)
    parser.add_argument('--output-prefix',default=DEFAULT_OUTPUT)
    args=parser.parse_args()
    output=contained(ROOT,args.output_prefix)
    if not output.is_relative_to(ROOT/'gui/validation'):
        raise ValueError('Derived integration reports must stay under gui/validation')
    report=build_report(ROOT,args.controls)
    output.parent.mkdir(parents=True,exist_ok=True)
    output.with_suffix('.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    output.with_suffix('.txt').write_text(render_text(report),encoding='utf-8')
    print(json.dumps(dict(json=str(output.with_suffix('.json')),text=str(output.with_suffix('.txt')),
                         all_jobs_finished=report['all_requested_jobs_finished'],new_FEM_solves=0)))


if __name__=='__main__':
    main()
