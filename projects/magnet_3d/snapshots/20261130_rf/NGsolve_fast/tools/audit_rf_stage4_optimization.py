"""Data-only audit of a completed RF optimization and its portable archive.

Reads JSON, checks SHA256, and streams ZIP members. Never imports NGSolve,
deserializes native fields, assembles a matrix, or launches a numerical worker.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def audit(job_id):
    sys.path.insert(0,str(ROOT/'gui'))
    from magnet_gui.jobs import read
    from magnet_gui.result_bundle import sha_file, read_record
    from magnet_gui.rf_device_results import load
    from magnet_gui.rf_results import digest
    started=time.perf_counter()
    run=(ROOT/'runs'/job_id).resolve()
    if run.parent!=ROOT/'runs' or not job_id.startswith('rf_'):
        raise ValueError('Use one managed RF run in this workspace')
    status=read(run/'rf_status.json'); host=read(run/'rf_host.json')
    assert status['status']=='completed' and host['owned_processes_stopped'] is True
    initial=read(run/'rf_design.json')['design']
    summary=read(run/'output/rf_optimization/result.json')
    assert summary['digest']==digest({k:v for k,v in summary.items() if k!='digest'})
    result=load(run)
    assert result['optimization']==summary
    assert result['design']==summary['selected_final']['design']
    assert result['nmr']['snr_terminal_ideal_t0']==summary['selected_final']['snr']
    manifest_counts={}
    for name in ('rf_input_manifest.json','rf_runtime_manifest.json'):
        manifest=read(run/'validation'/name)
        for relative,expected in manifest.items():
            assert sha_file(run/relative)==expected,(name,relative)
        manifest_counts[name]=len(manifest)
    checkpoint=read(run/'validation/rf_optimization_checkpoint.json')
    assert checkpoint['digest']==digest({k:v for k,v in checkpoint.items() if k!='digest'})
    base_project=sha_file(run/'rf_project.json')
    source_hashes={p.relative_to(run/'source_dc').as_posix():sha_file(p)
                   for p in (run/'source_dc').rglob('*') if p.is_file()}
    source_original=ROOT/'runs'/initial['source_dc']['result_id']
    original_fields=read(run/'source_dc/output/field_manifest.json')['files']
    original_verified=[]
    for item in original_fields:
        relative=item['path']; expected=item['sha256']
        assert sha_file(run/'source_dc'/relative)==expected
        if source_original.is_dir():
            assert sha_file(source_original/relative)==expected
            original_verified.append(relative)
    fixed=('source_dc','receiver','materials','coatings','litz','optimization')
    candidates=[]
    for item in checkpoint['cache'].values():
        if item['status']!='accepted':
            continue
        candidate=run/item['directory']; value=load(candidate)
        assert value['id']==item['report_id']
        assert sha_file(candidate/'rf_project.json')==base_project
        for relative,expected in source_hashes.items():
            assert sha_file(candidate/'source_dc'/relative)==expected,(candidate.name,relative)
        for key in fixed:
            assert value['design'][key]==initial[key],(candidate.name,key)
        assert value['design']['coil']['kind']==initial['coil']['kind']
        for key,number in initial['coil'].items():
            if key!='inner_diameter_m': assert value['design']['coil'][key]==number
        assert value['design']['pcb']==initial['pcb']
        for key,number in initial['numerics'].items():
            if item['phase'].startswith('refine_') and key in ('maxh_m','conductor_maxh_m','body_maxh_m','observation_maxh_m','domain_padding_m'):
                continue
            assert value['design']['numerics'][key]==number,(candidate.name,key)
        assert value['nmr']['excitation']['quadrature_convergence']['converged'] is True
        assert value['circuit']['interpolation']['verified'] is True
        candidates.append(dict(index=item['evaluation_index'],phase=item['phase'],
            diameter_mm=1000*value['design']['coil']['inner_diameter_m'],snr=item['snr'],
            Qinternal=item['Qinternal'],R_ohm=item['R_ohm'],elapsed_s=item['elapsed_s'],
            frequency_solutions=value['frequency_solutions'],native_file_count=len(value['files']),
            maximum_linear_residual=max(r['true_relative_residual'] for r in value['frequency_reports']),
            maximum_power_balance=max(r['power_balance_relative'] for r in value['frequency_reports']),
            maximum_eqs_residual=max(r['dielectric']['relative_residual'] for r in value['frequency_reports']),
            maximum_eqs_quadrature_change=max(r['dielectric']['quadrature_refinement_relative'] for r in value['frequency_reports'])))
    archive=read(run/'rf_archive.json')
    packages=list((ROOT/'gui').rglob(archive['filename']))
    if len(packages)!=1:raise ValueError('Expected exactly one named archive')
    package=packages[0]
    bundle=read_record(package)
    with zipfile.ZipFile(package) as zipped:
        for relative,item in bundle['files'].items():
            digestor=hashlib.sha256();size=0
            with zipped.open(relative) as stream:
                for block in iter(lambda:stream.read(1024**2),b''):
                    digestor.update(block);size+=len(block)
            assert size==item['bytes'] and digestor.hexdigest()==item['sha256'],relative
        portable=json.loads(zipped.read('output/rf_device/result.json'))
        best_record=json.loads(zipped.read('output/rf_design.json'))
        assert portable==result
        assert best_record['design']==summary['selected_final']['design']
        assert best_record['id']==result['design_id']==bundle['rf_design_id']
        assert json.loads(zipped.read('output/rf_device/optimization/initial_design.json'))==initial
        for role,relative in result['optimization_storage'].items():
            assert relative+'/native/solution.sol' in bundle['files']
            assert relative+'/native/eqs_potential.sol' in bundle['files']
            entry=summary[role if role!='best' else 'best']
            native_source=run/entry['directory']/'output/rf_device/native'
            for local in native_source.rglob('*'):
                if local.is_file():
                    name=relative+'/native/'+local.relative_to(native_source).as_posix()
                    assert bundle['files'][name]['sha256']==sha_file(local),(role,name)
        for item in original_fields:
            assert bundle['files'][item['path']]['sha256']==item['sha256']
    resources=read(run/'rf_resources.json',{})
    return dict(format='rf-stage4-data-audit/1.0',status='passed',job_id=job_id,
        result_id=result['id'],archive_id=archive['id'],archive_path=str(package),
        archive_bytes=package.stat().st_size,archive_uncompressed_bytes=sum(i['bytes'] for i in bundle['files'].values()),
        archive_all_members_sha256_verified=len(bundle['files']),run_result_files_sha256_verified=len(result['files']),
        input_runtime_manifest_files_verified=manifest_counts,candidate_count=len(candidates),
        original_dc_native_files_verified=len(original_verified),fixed_source_hashes=initial['source_dc'],
        fixed_project_sha256=base_project,fixed_design_sections=list(fixed),
        initial_condition_digest=digest(initial),final_condition_digest=digest(result['design']),
        portable_design_matches_selected_refined=True,full_native_roles=list(result['optimization_storage']),
        candidates=sorted(candidates,key=lambda x:x['index']),
        validation=summary['validation'],validated_final=summary['validated_final'],
        baseline_snr=summary['baseline']['snr'],search_best_snr=summary['best']['snr'],
        baseline_refined_snr=summary['baseline_refined']['snr'],selected_refined_snr=summary['selected_final']['snr'],
        solver_elapsed_s=summary['elapsed_s'],host_elapsed_s=host.get('elapsed_wall_seconds'),
        peak_accounted_bytes=resources.get('peak_accounted_bytes'),audit_elapsed_s=time.perf_counter()-started,
        numerical_recomputations=0,native_deserializations=0,
        note='Data-integrity audit; physical material uncertainty and independent mesh certification are reported separately')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job',required=True)
    parser.add_argument('--name',required=True)
    args=parser.parse_args()
    import manage
    destination=Path(manage.prepare(args.name,'local')['run'])
    result=audit(args.job)
    (destination/'validation/rf_optimization_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))


if __name__=='__main__':main()
