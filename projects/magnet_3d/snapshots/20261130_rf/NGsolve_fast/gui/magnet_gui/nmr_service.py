"""Read-only field postprocessing and append-only portable NMR assessments."""
from __future__ import annotations

from collections import OrderedDict
import copy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading

import numpy as np

from .job_results import completed
from .result_archive import ResultArchive
from .result_bundle import EXTENSION, publish, publish_exclusive, read_json, read_record, sha_file

FORMAT = 'magnet-nmr-assessment/1.0'
MODEL_VERSION = 'nmr-model/1.0'
ASSESSMENT_ID = re.compile(r'nmr_[a-f0-9]{64}')


def encoded(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


class NmrService:
    def __init__(self, root, repository, reader_factory=None):
        self.root = Path(root).resolve()
        self.repository = repository
        self.directory = self.root/'gui/nmr_evaluations'
        self.reader_factory = reader_factory
        self._reader = None
        self._reader_key = None
        self._samples = OrderedDict()
        self._lock = threading.RLock()

    def _context(self, result_id):
        if not isinstance(result_id, str) or not result_id.startswith(('gui_', 'bundle_')):
            raise ValueError('この機能には、3D解を保存したGUI計算結果または結果一式が必要です。')
        run = self.repository._run(result_id)
        if not completed(run):
            raise ValueError('収束済みの計算結果だけをNMR評価できます。')
        project = self.repository.load_case(result_id)
        manifest = read_json(run/'output/field_manifest.json')
        if manifest.get('complete') is not True or manifest.get('verification', {}).get('status') != 'passed':
            raise ValueError('検証済みの3D場がありません。')
        native = run/'output/field_state'
        if not (native/'mesh.vol').is_file() or not (native/'potential.sol').is_file():
            raise ValueError('保存済みの3D解がありません。')
        source = dict(result_id=result_id, project_name=project['name'],
                      project_sha256=sha_file(run/'output/project.json'),
                      field_manifest_sha256=sha_file(run/'output/field_manifest.json'))
        source['field_signature'] = digest({key:source[key] for key in ('project_sha256', 'field_manifest_sha256')})
        return run, project, source

    def _path(self, field_signature, identifier):
        if not ASSESSMENT_ID.fullmatch(identifier):
            raise ValueError('NMR評価IDが不正です。')
        return self.directory/field_signature/(identifier+'.json')

    def _read_assessment(self, path, signature):
        if path.stat().st_size > 16*1024**2:
            raise ValueError('NMR評価ファイルが大きすぎます。')
        record = read_json(path)
        report = record.get('evaluation') if isinstance(record, dict) else None
        if (not isinstance(record, dict) or record.get('format') != FORMAT or
                not isinstance(report, dict) or not isinstance(report.get('source'), dict) or
                not isinstance(report.get('settings'), dict) or not isinstance(report.get('coil'), dict) or
                not ASSESSMENT_ID.fullmatch(str(record.get('id', ''))) or
                record['id'] != report.get('evaluation_id') or
                record.get('digest') != digest(report) or
                report['source'].get('field_signature') != signature):
            raise ValueError('NMR評価と保存場の整合性を確認できません。')
        return record

    def _payload(self, report, path=None, source=None):
        return dict(available=True, settings=report['settings'], coil=report['coil'], evaluation=report,
                    source=source or report['source'], saved_evaluation=dict(id=report['evaluation_id'],
                    path=str(path) if path else None))

    def _remember(self, source, identifier):
        """Track the last chosen assessment without rewriting numerical evidence."""
        directory = self.directory/source['field_signature']
        directory.mkdir(parents=True, exist_ok=True)
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=directory, suffix='.tmp', delete=False) as stream:
                temp = Path(stream.name)
                stream.write(encoded(dict(id=identifier, selected_at=datetime.now(timezone.utc).isoformat())))
                stream.flush(); os.fsync(stream.fileno())
            os.replace(temp, directory/'latest.json')
        finally:
            if temp:
                temp.unlink(missing_ok=True)

    def get(self, result_id):
        from .nmr_physics import normalize_settings, coil_geometry
        try:
            run, project, source = self._context(result_id)
            # An imported package opens its own assessment, independent of other
            # evaluations of the same static field on this workstation.
            bundled = run/'output/nmr_evaluation.json'
            if bundled.is_file():
                record = self._read_assessment(bundled, source['field_signature'])
                return self._payload(record['evaluation'], bundled, source)
            try:
                selection = read_json(self.directory/source['field_signature']/'latest.json')
                path = self._path(source['field_signature'], selection['id'])
                record = self._read_assessment(path, source['field_signature'])
                return self._payload(record['evaluation'], path, source)
            except (ValueError, OSError, KeyError, TypeError):
                pass
            candidates = sorted((self.directory/source['field_signature']).glob('nmr_*.json'),
                                key=lambda path:path.stat().st_mtime_ns, reverse=True)
            for path in candidates:
                try:
                    record = self._read_assessment(path, source['field_signature'])
                    return self._payload(record['evaluation'], path, source)
                except (ValueError, OSError, KeyError, TypeError):
                    continue
            settings = normalize_settings(project)
            return dict(available=True, settings=settings, coil=coil_geometry(project, settings),
                        evaluation=None, saved_evaluation=None, source=source)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            return dict(available=False, reason=str(exc), evaluation=None, saved_evaluation=None)

    def preview(self, result_id, settings):
        from .nmr_physics import normalize_settings, coil_geometry
        _, project, source = self._context(result_id)
        settings = normalize_settings(project, settings)
        return dict(settings=settings, coil=coil_geometry(project, settings), source=source)

    def _field_evaluator(self, run, source):
        # Include native file stamps: a changed file must be reverified before
        # using the cached reader or sample arrays.
        files = [run/'output/field_state'/name for name in ('mesh.vol', 'potential.sol', 'metadata.json')]
        key = (source['field_signature'], tuple((str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in files))
        if key != self._reader_key:
            from .native_field_reader import NativeFieldReader
            replacement = (self.reader_factory or NativeFieldReader)(run)
            if self._reader is not None and hasattr(self._reader, 'close'):
                self._reader.close()
            self._reader = replacement
            self._reader_key = key
            self._samples.clear()
        def evaluate(points):
            points = np.ascontiguousarray(points, dtype=np.float64)
            token = (points.shape, hashlib.sha256(points.tobytes()).digest())
            if token in self._samples:
                self._samples.move_to_end(token)
                return self._samples[token].copy()
            values = self._reader.evaluate_air(points)
            if points.size <= 3*2**20:
                self._samples[token] = values.copy()
                while len(self._samples) > 5:
                    self._samples.popitem(last=False)
            return values
        return evaluate

    def evaluate(self, result_id, settings):
        from .nmr_physics import normalize_settings, evaluate_nmr
        with self._lock:
            run, project, source = self._context(result_id)
            settings = normalize_settings(project, settings)
            implementation = {name:sha_file(Path(__file__).with_name(name))
                              for name in ('nmr_physics.py', 'native_field_reader.py')}
            identifier = 'nmr_'+digest(dict(field=source['field_signature'], settings=settings,
                                          model=MODEL_VERSION, implementation=implementation))
            path = self._path(source['field_signature'], identifier)
            if path.is_file():
                record = self._read_assessment(path, source['field_signature'])
                self._remember(source, identifier)
                return self._payload(record['evaluation'], path, source)
            report = evaluate_nmr(project, self._field_evaluator(run, source), settings)
            report.update(evaluation_id=identifier, source=source, model_version=MODEL_VERSION,
                          implementation_sha256=implementation,
                          evaluated_at=datetime.now(timezone.utc).isoformat(), new_FEM_solves=0)
            report['native_field_verification'] = copy.deepcopy(getattr(self._reader, 'provenance', {}))
            record = dict(format=FORMAT, id=identifier, evaluation=report, digest=digest(report))
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = None
            try:
                with tempfile.NamedTemporaryFile(dir=path.parent, suffix='.tmp', delete=False) as stream:
                    temp = Path(stream.name)
                    stream.write(encoded(record)+b'\n'); stream.flush(); os.fsync(stream.fileno())
                try:
                    publish_exclusive(temp, path)
                except FileExistsError:
                    record = self._read_assessment(path, source['field_signature'])
            finally:
                if temp:
                    temp.unlink(missing_ok=True)
            self._remember(source, identifier)
            return self._payload(record['evaluation'], path, source)

    def export(self, result_id, settings, evaluation_id):
        """Write a new result bundle with NMR settings/results; retain originals."""
        from .nmr_physics import normalize_settings
        with self._lock:
            run, project, source = self._context(result_id)
            settings = normalize_settings(project, settings)
            path = self._path(source['field_signature'], evaluation_id)
            if not path.is_file():
                path = run/'output/nmr_evaluation.json'
            if not path.is_file():
                raise ValueError('現在の保存場に対応するNMR評価がありません。先にNMR評価を計算してください。')
            record = self._read_assessment(path, source['field_signature'])
            if record['id'] != evaluation_id or record['evaluation']['settings'] != settings:
                raise ValueError('現在のコイル条件とNMR評価が一致しません。先にNMR評価を計算してください。')
            if result_id.startswith('gui_'):
                base = ResultArchive(self.root, self.repository.bundles.directory).ensure(run, force=True)
                if base is None:
                    raise ValueError('この計算結果は保存形式に対応していません。')
                base_id = base['id']
            else:
                base_id = result_id
            package = self.repository.bundles.find(base_id)
            base_record = read_record(package)
            mounted = self.repository.bundles.mount(base_id)
            identifier = 'bundle_'+digest(dict(field=source['field_signature'], nmr=record['id']))
            # Always derive the filename from the original magnetic result name,
            # so a second coil variant does not accumulate suffixes.
            base_filename = base_record.get('base_result_filename', package.name)
            if not isinstance(base_filename, str) or not re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]{0,235}\.magnetresult', base_filename):
                raise ValueError('NMR結果の元の保存名が不正です。')
            stem = base_filename.removesuffix(EXTENSION)
            filename = stem[:212]+'_NMR_'+evaluation_id[-8:]+EXTENSION
            directory = self.repository.bundles.directory
            destination = directory/filename
            if destination.resolve().parent != directory.resolve():
                raise ValueError('NMR結果の保存先がライブラリ外です。')
            if destination.is_file():
                if read_record(destination)['id'] != identifier:
                    raise ValueError('同名の保存結果が既にあります。')
                return dict(id=identifier, filename=filename, download_url='/api/results/'+identifier+'/download')
            new_record = copy.deepcopy(base_record)
            new_record.pop('files', None)
            new_record.update(id=identifier, saved_at=datetime.now(timezone.utc).isoformat(),
                              base_result_filename=stem+EXTENSION, nmr_evaluation_id=evaluation_id)
            new_record['result_archive'].update(id=identifier, result_id=identifier, filename=filename,
                                                path=str(destination), nmr_evaluation_id=evaluation_id)
            with tempfile.TemporaryDirectory(prefix='.nmr-export-', dir=directory) as temporary:
                stage = Path(temporary)
                for name in base_record['files']:
                    if name == 'output/nmr_evaluation.json':
                        continue
                    target = stage/name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(mounted/name, target)
                (stage/'output/nmr_evaluation.json').write_bytes(encoded(record)+b'\n')
                publish(stage, new_record, destination)
            return dict(id=identifier, filename=filename, download_url='/api/results/'+identifier+'/download')
