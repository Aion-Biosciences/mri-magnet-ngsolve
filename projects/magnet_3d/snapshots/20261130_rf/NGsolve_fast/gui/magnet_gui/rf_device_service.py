"""Managed actual-device RF jobs; source DC is copied, never edited."""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil
import tempfile
import threading
import uuid

from .jobs import control_lock, read, write
from .result_bundle import read_record, sha_file, publish
from .rf_results import SECTION_FORMAT, digest, encoded, make_record, source_matches, utc, validate_record
from .rf_device_results import RESULT_PATH, load


def start(service, result_id, design):
    payload = service.preview(result_id, design)
    design = payload['design']
    readiness=payload['execution_readiness']
    if not readiness['ready']:
        raise ValueError('RF解析の入力条件を確認してください: '+' / '.join(row['message'] for row in readiness['issues']))
    if payload['geometry']['validation']['status'] != 'passed':
        raise ValueError('RF形状の配置エラーを修正してください。')
    saved = service.save(result_id, design)
    # This immutable package supplies all source fields even if the original
    # result is subsequently moved. It does not launch any DC computation.
    packaged = service.export(result_id, saved['design_id'])
    mounted = service.repository.bundles.mount(packaged['id'])
    base_record = read_record(service.repository.bundles.find(packaged['id']))
    return start_snapshot(service, saved, mounted, base_record)


def start_snapshot(service, saved, mounted, base_record, *, action='solve_device',
                   optimization_request=None, resume_inputs=None):
    """Launch from verified data-only inputs; never change a prior run snapshot.

    The optimization service validates its specification and resume closure
    before entering here. ``resume_inputs`` maps approved relative paths to
    already verified source files; these join the immutable input manifest.
    """
    if action not in ('solve_device', 'optimize_device'):
        raise ValueError('RFジョブの実行方式が不正です。')
    design = saved['design']
    mode = 'rf_optimize' if action == 'optimize_device' else 'rf_single'
    base_record = copy.deepcopy(base_record)
    mounted = Path(mounted).resolve()
    name = 'rf_'+datetime.now(timezone(timedelta(hours=9))).strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8]
    manager = service.jobs
    with manager.lock, control_lock(service.root):
        manager._acquire(name)
        try:
            run = manager._prepare(name, saved, mode)
            # Only the validated, data-only source archive is copied.
            for relative, item in base_record['files'].items():
                if relative.startswith('output/rf_device/'):
                    continue
                source, target = mounted/relative, run/'source_dc'/relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
                if sha_file(target)!=item['sha256']:
                    raise ValueError('静磁場のスナップショットが一致しません。')
            base_record.pop('rf_simulation',None)
            base_record['files'] = {k:v for k,v in base_record['files'].items() if not k.startswith('output/rf_device/')}
            write(run/'source_dc/bundle_record.json',base_record)
            request = read(run/'config/rf_request.json',{})
            request.update(action=action,backend=design['numerics']['backend'],source_directory='source_dc',
                           threads=design['numerics']['worker_threads'], BLAS_threads=1,
                           linear_backend=design['numerics']['linear_backend'])
            request.pop('new_FEM_solves',None)
            if optimization_request is not None:
                write(run/'config/rf_optimization_request.json', optimization_request)
                request['optimization_request'] = 'config/rf_optimization_request.json'
            write(run/'config/rf_request.json',request)
            for relative, item in (resume_inputs or {}).items():
                target = run/relative
                if (not relative.startswith('resume_source/') or not target.resolve().is_relative_to(run) or
                        '..' in Path(relative).parts or not isinstance(item, dict)):
                    raise ValueError('RF最適化の再開入力パスが不正です。')
                source = Path(item['source'])
                if source.is_symlink() or sha_file(source) != item['sha256']:
                    raise ValueError('RF最適化の再開入力が変更されています。')
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
                if sha_file(target) != item['sha256']:
                    raise ValueError('RF最適化の再開スナップショットが一致しません。')
            inputs = {name:sha_file(run/name) for name in ('rf_design.json','rf_project.json','config/rf_request.json')}
            inputs.update({p.relative_to(run).as_posix():sha_file(p) for p in sorted((run/'source_dc').rglob('*')) if p.is_file()})
            if optimization_request is not None:
                inputs['config/rf_optimization_request.json'] = sha_file(run/'config/rf_optimization_request.json')
            inputs.update({name:sha_file(run/name) for name in (resume_inputs or {})})
            write(run/'validation/rf_input_manifest.json',inputs)
            job = read(run/'rf_job.json',{})
            job.update(action=action,backend=design['numerics']['backend'],
                       profile=design['numerics']['profile'],threads=design['numerics']['worker_threads'],
                       linear_backend=design['numerics']['linear_backend'],
                       message='磁石・B0・ROIを固定してRFコイルのSNRを最適化します。' if action=='optimize_device' else '保存静磁場に対応するRFコイルを解析します。',
                       user_coil_result=True,new_FEM_solves=None)
            if optimization_request is not None:
                job['optimization_request'] = optimization_request
            write(run/'rf_job.json',job)
            threading.Thread(target=manager._launch,args=(run,),daemon=False,name='rf-device-'+name[-8:]).start()
        except BaseException:
            lease = service.root/'gui/solver.active'
            if lease.is_file() and lease.read_text(encoding='utf-8').strip()==name:
                lease.unlink()
            raise
    return manager.get(name)


def report(service, identifier):
    if isinstance(identifier,str) and identifier.startswith('bundle_'):
        run = service.repository.bundles.mount(identifier)
    else:
        run = service.jobs._run(identifier)
        if read(run/'rf_status.json',{}).get('status') != 'completed':
            raise ValueError('このRFジョブの解析は完了していません。')
    return load(run)


def catalog(service, result_id):
    _,_,source = service._context(result_id)
    rows, seen = [],set()
    candidates = [(p.parent,p.parent.name) for p in sorted((service.root/'runs').glob('rf_*/rf_job.json'),reverse=True)
                  if read(p,{}).get('action') in ('solve_device','optimize_device') and read(p.parent/'rf_status.json',{}).get('status')=='completed']
    if result_id.startswith('bundle_'):
        candidates.insert(0,(service.repository.bundles.mount(result_id),result_id))
    for run,identifier in candidates:
        if not (run/RESULT_PATH).is_file():
            continue
        try:
            value=load(run,source)
            if value['id'] in seen: continue
            seen.add(value['id'])
            archive=read(run/'rf_archive.json',None)
            if identifier.startswith('bundle_'):
                base=read(run/'bundle_record.json',{})
                archive=dict(id=identifier,filename=base.get('result_archive',{}).get('filename',''),
                             download_url='/api/results/'+identifier+'/download')
            rows.append(dict(identifier=identifier,id=value['id'],created_at=value['created_at'],
                             design=value['design'],em=value['em'],circuit=value.get('circuit'),
                             nmr=value.get('nmr'),verification=value['verification'],
                             runtime_manifest=value.get('runtime_manifest'),
                             postprocessing_runtime_manifest=value.get('postprocessing_runtime_manifest'),
                             field_origin=value.get('field_origin'),evaluation_kind=value.get('evaluation_kind'),
                             optimization=value.get('optimization'),
                             archive=archive,archive_error=read(run/'rf_status.json',{}).get('archive_error')))
        except (ValueError,OSError,KeyError,TypeError):
            continue
    return dict(results=rows, source_dc=source)


def publish_result(service, run):
    """Called after accepted fields are saved, before releasing the job lease."""
    run = Path(run).resolve()
    value = load(run)
    base = read(run/'source_dc/bundle_record.json',{})
    if not source_matches(value['source_dc'],value['design']['source_dc']):
        raise ValueError('RF保存時の静磁場参照が一致しません。')
    new = copy.deepcopy(base)
    new.pop('files',None)
    identifier = 'bundle_'+digest(dict(base=base['id'],simulation=value['id']))
    kind = value['design']['coil']['kind'].upper()
    optimization = value.get('optimization')
    if optimization is not None and (not isinstance(optimization,dict) or optimization.get('status') != 'completed'):
        raise ValueError('中断した最適化の暫定結果は完成した計算結果として保存できません。')
    started=read(run/'rf_job.json',{}).get('created_at',value['created_at'])
    stamp = datetime.fromisoformat(started).astimezone(timezone(timedelta(hours=9)))
    coil=value['design']['coil'];detail=('L'+str(value['design']['pcb']['layers']) if kind=='PCB' else 'N'+str(value['design']['litz']['strands']))
    q=value.get('circuit',{}).get('Qinternal');snr=value.get('nmr',{}).get('snr_terminal_ideal_t0')
    token=lambda number:'NA' if number is None else format(number,'.5g').replace('+','')
    prefix = 'RFOPT' if optimization is not None else 'RF'
    if optimization is not None and optimization.get('validated_final') is not True:
        prefix += '_UNVERIFIED'
    filename=f'{prefix}_{stamp:%Y%m%d_%H%M%S}_JST_{kind}_T{coil["turns"]}_ID{coil["inner_diameter_m"]*1000:.4g}mm_{detail}_Q{token(q)}_SNR{token(snr)}_{value["id"][-12:]}.magnetresult'
    destination=service.repository.bundles.directory/filename
    if destination.exists():
        existing=read_record(destination)
        if existing.get('id')!=identifier or existing.get('rf_simulation',{}).get('id')!=value['id']:
            raise ValueError('同名のRF結果一式が別の計算に対応しています。')
        if load(service.repository.bundles.mount(identifier))['id']!=value['id']:
            raise ValueError('保存済みRF結果一式の再読込検証に失敗しました。')
        result=dict(id=identifier,filename=filename,download_url='/api/results/'+identifier+'/download',bytes=destination.stat().st_size)
        write(run/'rf_archive.json',result)
        return result
    new.update(id=identifier,saved_at=utc(),rf_simulation=dict(id=value['id'],path=RESULT_PATH))
    # The source package carries the initial coil condition. An optimized
    # archive must instead select its accepted best condition on reopening.
    # Only the staging archive is changed; all run/source inputs stay frozen.
    source_record = read(run/'source_dc/output/rf_design.json', {})
    best_record = (validate_record(source_record) if source_record.get('design') == value['design'] else
                   make_record(value['design'], value.get('geometry', {})))
    if best_record['id'] != value['design_id']:
        raise ValueError('保存する最適化条件と受理済み場の条件IDが一致しません。')
    new.update(rf_design_id=best_record['id'], rf=dict(format=SECTION_FORMAT,
        design_id=best_record['id'],design_path='output/rf_design.json',
        status='conditions_only',new_FEM_solves=0))
    new['result_archive'].update(id=identifier,result_id=identifier,filename=filename,path=str(destination),
                                 rf_status='simulated_assumptions_unmeasured',rf_result_id=value['id'],
                                 rf_started_at=started,rf_finished_at=value['created_at'],
                                 rf_design_id=best_record['id'],
                                 rf_summary=dict(kind=kind,turns=coil['turns'],Qinternal=q,snr=snr,
                                    optimization_status=optimization.get('status') if optimization else None,
                                    optimization_validated_final=optimization.get('validated_final') if optimization else None))
    destination.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.rf-result-',dir=destination.parent) as temporary:
        stage=Path(temporary)
        for relative in base['files']:
            if relative == 'output/rf_design.json':
                continue
            target=stage/relative;target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(run/'source_dc'/relative,target)
        (stage/'output/rf_design.json').write_bytes(encoded(best_record)+b'\n')
        for relative in [RESULT_PATH,*value['files']]:
            target=stage/relative;target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(run/relative,target)
        publish(stage,new,destination)
    # Read the same portable validation path as a future import.
    if read_record(destination)['rf_simulation']['id']!=value['id']:
        raise ValueError('RF結果一式の保存検証に失敗しました。')
    restored=load(service.repository.bundles.mount(identifier))
    if restored['id']!=value['id']:
        raise ValueError('RF結果一式の再読込検証に失敗しました。')
    result=dict(id=identifier,filename=filename,download_url='/api/results/'+identifier+'/download',bytes=destination.stat().st_size)
    write(run/'rf_archive.json',result)
    return result
