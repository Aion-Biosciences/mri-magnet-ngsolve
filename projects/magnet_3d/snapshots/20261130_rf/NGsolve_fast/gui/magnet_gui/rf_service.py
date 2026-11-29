"""RF chapter-one condition editing, provenance, and portable append-only storage."""
from __future__ import annotations

import copy
import hashlib
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import shutil
import tempfile
import threading
import zipfile

from .job_results import completed
from .jobs import write
from .result_bundle import EXTENSION, publish, publish_exclusive, read_json, read_record as bundle_record, sha_file
from .rf_results import (DESIGN_ID, SECTION_FORMAT, capabilities, digest, encoded, fingerprints,
                         make_record, read_record, source_matches, utc, validate_record)


class RfService:
    def __init__(self, root, repository):
        self.root = Path(root).resolve()
        self.repository = repository
        self.directory = self.root/'gui/rf_designs'
        self._lock = threading.RLock()
        self._verified = {}
        self._source_sizes = {}
        from .rf_jobs import RfJobManager
        self.jobs = RfJobManager(self.root, self)

    def validation_catalog(self):
        from .rf_validation import catalog
        return catalog(self.root, self.jobs)

    def solve(self, result_id, design):
        from .rf_device_service import start
        return start(self, result_id, design)

    def optimize(self, result_id, design):
        from .rf_optimization_service import start
        return start(self, result_id, design)

    def resume_optimization(self, job_id):
        from .rf_optimization_service import resume
        return resume(self, job_id)

    def optimization_report(self, identifier):
        from .rf_optimization_service import report
        return report(self, identifier)

    def device_results(self, result_id):
        from .rf_device_service import catalog
        return catalog(self, result_id)

    def device_report(self, identifier):
        from .rf_device_service import report
        return report(self, identifier)

    def export_device_result(self, identifier):
        from .rf_device_service import publish_result
        if identifier.startswith('bundle_'):
            record=bundle_record(self.repository.bundles.find(identifier))
            return dict(id=identifier,filename=record['result_archive']['filename'],
                        download_url='/api/results/'+identifier+'/download')
        run=self.jobs._run(identifier)
        if self.jobs.get(identifier)['status']!='completed':
            raise ValueError('完了したRF計算結果を選んでください。')
        with self._lock:
            result=publish_result(self,run)
            state=read_json(run/'rf_status.json')
            state.update(archive=result,archive_error=None,message='RF計算結果一式の保存・再読込検証が完了しました。')
            write(run/'rf_status.json',state)
            return result

    def device_field(self, identifier):
        report = self.device_report(identifier)
        run = (self.repository.bundles.mount(identifier) if identifier.startswith('bundle_')
               else self.jobs._run(identifier))
        relative = 'output/rf_device/field_preview.json'
        if relative not in report['files'] or report['files'][relative]['bytes'] > 16*1024**2:
            raise ValueError('RF場プレビューの保存データがありません。')
        return dict(read_json(run/relative), result_id=report['id'], source_dc=report['source_dc'])

    def material_scenario(self, result_id, design, scenario):
        from .rf_scenarios import apply_scenario
        return self.preview(result_id, apply_scenario(design, scenario))

    def validation_report(self, job_id):
        from .rf_validation import load_report
        run = self.jobs._run(job_id)
        report = load_report(run)
        if report is None:
            raise ValueError('RF基準検証のレポートはまだ保存されていません。')
        return report

    def _context(self, result_id):
        if not isinstance(result_id, str) or not result_id.startswith(('gui_', 'bundle_')):
            raise ValueError('RF設計には、検証済み3D場を持つ保存計算結果を選択してください。')
        run = self.repository._run(result_id)
        if not completed(run):
            raise ValueError('RF設計の参照には収束した完了場が必要です。')
        manifest_path = run/'output/field_manifest.json'
        manifest = read_json(manifest_path)
        if manifest.get('complete') is not True or manifest.get('verification', {}).get('status') != 'passed':
            raise ValueError('静磁場の保存検証が未完了です。')
        entries = manifest.get('files')
        if not isinstance(entries, list):
            raise ValueError('静磁場の検証目録がありません。')
        files, stamps = {}, []
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError('静磁場の検証目録が不正です。')
            relative, expected = entry.get('path'), entry.get('sha256')
            if not isinstance(relative, str) or not isinstance(expected, str):
                raise ValueError('静磁場の検証目録が不正です。')
            path = (run/relative).resolve()
            if (not path.is_relative_to(run.resolve()) or not path.is_file() or
                    (run/relative).is_symlink() or relative in files or
                    not re.fullmatch('[a-f0-9]{64}', expected)):
                raise ValueError('静磁場の参照ファイルが不正です。')
            files[relative] = (path, expected)
            stat = path.stat()
            stamps.append((relative, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, expected))
        required = {'output/field_state/mesh.vol', 'output/field_state/potential.sol',
                    'output/field_state/metadata.json', 'output/field_state/case3d.json',
                    'output/field_state/project.json'}
        if not required <= set(files):
            raise ValueError('RF参照に必要な保存済み3D場が不足しています。')
        signature = sha_file(manifest_path)
        key = (str(run), signature, tuple(stamps))
        if key not in self._verified:
            for path, expected in files.values():
                if sha_file(path) != expected:
                    raise ValueError('保存静磁場が検証時から変更されています: ' + path.name)
            self._verified[key] = True
            while len(self._verified) > 8:
                self._verified.pop(next(iter(self._verified)))
        raw_project = read_json(run/'output/project.json')
        native_project = read_json(run/'output/field_state/project.json')
        physics = lambda value:{key:item for key,item in value.items() if key not in ('name', 'source', 'metadata')}
        if physics(raw_project) != physics(native_project):
            raise ValueError('表示用の磁石条件が保存3D場の条件と一致しません。')
        project = self.repository.load_case(result_id)
        metadata = read_json(run/'output/field_state/metadata.json')
        case = read_json(run/'output/field_state/case3d.json')
        project_sha = sha_file(run/'output/project.json')
        source = dict(result_id=result_id, project_name=project['name'],
                      **fingerprints(raw_project, metadata, case, project_sha, signature),
                      dc_model_version=metadata.get('format', 'saved-native-field'))
        self._source_sizes[source['field_signature']] = self._source_capacity(run, source, files)
        return run, project, source

    def _source_capacity(self, run, source, files):
        """Measure retained data only. Never create an archive during preview."""
        paths = {path for path, _ in files.values()}
        paths.update((run/'output/project.json', run/'output/field_manifest.json'))
        known = sum(path.stat().st_size for path in paths)
        mounted = run/'bundle_record.json'
        candidates = [mounted] if mounted.is_file() else list(self.repository.bundles.directory.glob('*'+EXTENSION))
        for path in candidates:
            try:
                record = read_json(path) if path == mounted else bundle_record(path)
                entries = record['files']
                if (entries['output/project.json']['sha256'] != source['project_sha256'] or
                        entries['output/field_manifest.json']['sha256'] != source['field_manifest_sha256']):
                    continue
                total = sum(entry['bytes'] for name, entry in entries.items()
                            if name != 'output/rf_design.json' and not name.startswith('output/rf_device/'))
                return dict(source_dc_bytes=total, source_dc_known_bytes=total,
                            source_dc_basis='retained_uncompressed_entries')
            except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile):
                continue
        return dict(source_dc_bytes=None, source_dc_known_bytes=known,
                    source_dc_basis='verified_input_files_only')

    def _path(self, source, identifier):
        if not isinstance(identifier, str) or not DESIGN_ID.fullmatch(identifier):
            raise ValueError('RF条件IDが不正です。')
        return self.directory/source['field_signature']/(identifier+'.json')

    def _record(self, run, source, identifier):
        path = self._path(source, identifier)
        if path.is_file():
            return read_record(path, source)
        bundled = run/'output/rf_design.json'
        if bundled.is_file():
            record = read_record(bundled, source)
            if record['id'] == identifier:
                return record
        raise FileNotFoundError('保存したRF条件が見つかりません。')

    def _payload(self, project, source, design, record=None):
        from .rf_schema import normalize_design
        from .rf_evaluation import evaluate_rf_design
        from .rf_storage import estimate_storage
        from .rf_preflight import preflight_device
        if isinstance(design, dict) and design.get('source_dc') and not source_matches(design['source_dc'], source):
            raise ValueError('RF条件は別の静磁場結果に紐づいています。')
        design = normalize_design(design, source_dc=source)
        evaluation = evaluate_rf_design(project, design)
        geometry = evaluation['geometry']
        capacity = self._source_sizes.get(source['field_signature'], {})
        storage = estimate_storage(design, base_bundle_bytes=capacity.get('source_dc_bytes'))
        storage.update(source_dc_known_bytes=capacity.get('source_dc_known_bytes'),
                       source_dc_basis=capacity.get('source_dc_basis'))
        storage['notes'].append('元DC容量は保持する非圧縮ファイルの合計です。結果一式の外側のrecord.json等はその他RF容量に含めて見積もります。')
        if capacity.get('source_dc_bytes') is None:
            storage['notes'].append('元DC結果一式の容量は未確定です。source_dc_known_bytesは検証済み入力ファイル分だけの実容量で、完成保存量ではありません。')
        return dict(available=True, source_dc=source, project=project, design=design,
                    geometry=geometry, design_id=record['id'] if record else None,
                    id=record['id'] if record else None, record=record,
                    capabilities=capabilities(), cache_keys=evaluation['cache_keys'],
                    model_version=evaluation['model_version'], verification=evaluation['verification'],
                    storage_estimate=storage,execution_readiness=preflight_device(project,design))

    def _list(self, run, source):
        from .rf_schema import condition_name
        paths = list((self.directory/source['field_signature']).glob('rfdesign_*.json'))
        if (run/'output/rf_design.json').is_file():
            paths.append(run/'output/rf_design.json')
        records = {}
        for path in paths:
            try:
                item = read_record(path, source)
                records[item['id']] = dict(id=item['id'], created_at=item['created_at'],
                    name=condition_name(item['design']), coil_kind=item['design'].get('coil', {}).get('kind'),
                    geometry_summary=item.get('geometry_summary', {}))
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return sorted(records.values(), key=lambda x:x['created_at'], reverse=True)

    def context(self, result_id):
        from .rf_schema import default_design
        from .rf_materials import catalogs
        try:
            run, project, source = self._context(result_id)
            saved = self._list(run, source)
            chosen = None
            if (run/'output/rf_design.json').is_file():
                chosen = read_record(run/'output/rf_design.json', source)
            else:
                try:
                    selected = read_json(self.directory/source['field_signature']/'latest.json')
                    chosen = self._record(run, source, selected['id'])
                except (OSError, ValueError, KeyError, TypeError):
                    if saved:
                        chosen = self._record(run, source, saved[0]['id'])
            design = chosen['design'] if chosen else default_design(project, source)
            response = self._payload(project, source, design, chosen)
            response.update(saved_designs=saved, catalogs=catalogs(), jobs=self.jobs.list(result_id)['jobs'])
            return response
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return dict(available=False, reason=str(exc), capabilities=capabilities(), saved_designs=[], jobs=[])

    def preview(self, result_id, design):
        _, project, source = self._context(result_id)
        return self._payload(project, source, design)

    def list(self, result_id):
        run, _, source = self._context(result_id)
        return self._list(run, source)

    def save(self, result_id, design):
        with self._lock:
            run, project, source = self._context(result_id)
            payload = self._payload(project, source, design)
            record = make_record(payload['design'], payload['geometry'])
            path = self._path(source, record['id'])
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.is_file():
                record = read_record(path, source)
            else:
                with tempfile.NamedTemporaryFile(dir=path.parent, suffix='.tmp', delete=False) as stream:
                    temp = Path(stream.name)
                    stream.write(encoded(record)+b'\n')
                    stream.flush()
                    os.fsync(stream.fileno())
                try:
                    try:
                        publish_exclusive(temp, path)
                    except FileExistsError:
                        record = read_record(path, source)
                finally:
                    temp.unlink(missing_ok=True)
            write(path.parent/'latest.json', dict(id=record['id'], selected_at=utc()))
            payload.update(id=record['id'], design_id=record['id'], record=record,
                           saved_designs=self._list(run, source))
            return payload

    def load(self, result_id, design_id):
        run, project, source = self._context(result_id)
        record = self._record(run, source, design_id)
        return {**self._payload(project, source, record['design'], record),
                'saved_designs':self._list(run, source)}

    def import_design(self, result_id, record):
        _, _, source = self._context(result_id)
        if isinstance(record, dict) and record.get('format') == 'magnet-rf-design-export/1.0':
            if set(record) != {'format', 'design'}:
                raise ValueError('RF条件JSONの項目が不正です。')
            return self.save(result_id, record['design'])
        if isinstance(record, dict) and record.get('format') == 'magnet-rf-design/1.0':
            return self.save(result_id, record)
        record = validate_record(record, source)
        return self.save(result_id, record['design'])

    def export(self, result_id, design_id):
        """New portable DC+RF-conditions package; not a simulated RF result."""
        from .result_archive import ResultArchive
        with self._lock:
            run, _, source = self._context(result_id)
            record = self._record(run, source, design_id)
            if result_id.startswith('gui_'):
                base = ResultArchive(self.root, self.repository.bundles.directory).ensure(run, force=True)
                if base is None:
                    raise ValueError('この静磁場結果は内包保存に対応していません。')
                base_id = base['id']
            else:
                base_id = result_id
            package = self.repository.bundles.find(base_id)
            original = bundle_record(package)
            mounted = self.repository.bundles.mount(base_id)
            base_bundle_id = original.get('rf_base_bundle_id', original['id'])
            identifier = 'bundle_'+digest(dict(base=base_bundle_id, rf=record['id']))
            base_filename = original.get('base_result_filename', package.name)
            if not re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]{0,235}\.magnetresult', base_filename):
                raise ValueError('元の結果保存名が不正です。')
            stem = base_filename.removesuffix(EXTENSION)
            kind = record['design'].get('coil', {}).get('kind', 'coil')
            slug = 'PCB' if kind == 'pcb' else 'Litz' if kind == 'litz' else 'coil'
            coil = record['design'].get('coil', {})
            turns = int(coil.get('turns', 0))
            inner_mm = float(coil.get('inner_diameter_m', 0))*1000
            detail = ('L'+str(record['design'].get('pcb', {}).get('layers', 1)) if kind == 'pcb'
                      else 'N'+str(record['design'].get('litz', {}).get('strands', 0)))
            timestamp = datetime.fromisoformat(record['created_at']).astimezone(timezone(timedelta(hours=9)))
            suffix = f'_RF_{slug}_T{turns}_ID{inner_mm:.3g}mm_{detail}_{timestamp:%Y%m%d_%H%M%S}_JST_'+design_id[-8:]
            filename = stem[:max(10, 230-len(suffix)-len(EXTENSION))]+suffix+EXTENSION
            directory = self.repository.bundles.directory
            destination = directory/filename
            if destination.is_file():
                if bundle_record(destination)['id'] != identifier:
                    raise ValueError('同名のRF保存結果が既に存在します。')
                return dict(id=identifier, filename=filename, download_url='/api/results/'+identifier+'/download')
            new_record = copy.deepcopy(original)
            new_record.pop('files', None)
            new_record.pop('rf_simulation', None)
            for key in ('rf_result_id','rf_started_at','rf_finished_at','rf_summary'):
                new_record['result_archive'].pop(key, None)
            new_record.update(id=identifier, saved_at=utc(), base_result_filename=base_filename,
                              rf_base_bundle_id=base_bundle_id, rf_design_id=record['id'], rf=dict(format=SECTION_FORMAT,
                                  design_id=record['id'], design_path='output/rf_design.json',
                                  status='conditions_only', new_FEM_solves=0))
            new_record['result_archive'].update(id=identifier, result_id=identifier,
                filename=filename, path=str(destination), rf_design_id=record['id'], rf_status='conditions_only')
            directory.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='.rf-export-', dir=directory) as temporary:
                stage = Path(temporary)
                for name in original['files']:
                    if name == 'output/rf_design.json' or name.startswith('output/rf_device/'):
                        continue
                    target = stage/name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(mounted/name, target)
                (stage/'output/rf_design.json').write_bytes(encoded(record)+b'\n')
                publish(stage, new_record, destination)
            return dict(id=identifier, filename=filename, download_url='/api/results/'+identifier+'/download')
