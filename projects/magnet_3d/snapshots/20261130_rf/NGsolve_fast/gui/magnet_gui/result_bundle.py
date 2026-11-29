"""Portable, data-only result ZIPs. Imports never execute bundled code."""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import tempfile
import threading
import zipfile

from .schema import project_digest, validate_project

EXTENSION = '.magnetresult'
FORMAT = 'magnet-studio-result'
MAX_BYTES = 2 * 1024**3
MAX_FILES = 12000
ID_PATTERN = re.compile(r'bundle_[a-f0-9]{64}')
REQUIRED = ('project_input.json', 'job.json', 'worker_status.json',
            'output/project.json', 'output/gui_result.json', 'output/field_manifest.json',
            'output/full_field.npz', 'output/roi_sections.npz', 'output/center_axis.csv',
            'output/final_metrics.json', 'output/field_state/mesh.vol',
            'output/field_state/potential.sol', 'output/field_state/project.json',
            'output/field_state/case3d.json', 'output/field_state/result.json',
            'output/field_state/metadata.json')


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'),
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError('Nonfinite JSON: '+value)))


def sha_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _name(name):
    p = PurePosixPath(name)
    if (not name or '\\' in name or ':' in name or '\x00' in name or p.is_absolute()
            or any(part in ('..', '.') or part.endswith((' ', '.')) or
                   re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\..*)?', part)
                   for part in name.split('/')) or p.as_posix() != name):
        raise ValueError('結果ファイルの内部パスが不正です。')
    return name


def _members(archive):
    members = archive.infolist()
    if len(members) > MAX_FILES or sum(m.file_size for m in members) > MAX_BYTES:
        raise ValueError('結果ファイルの展開量が上限を超えています。')
    names = set()
    for item in members:
        name = _name(item.filename)
        if (name.casefold() in names or item.is_dir() or item.flag_bits & 1
                or stat.S_ISLNK(item.external_attr >> 16)
                or item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
            raise ValueError('結果ファイルに重複・リンク・未対応のエントリがあります。')
        names.add(name.casefold())
    return {m.filename: m for m in members}


def read_record(path):
    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise ValueError('結果ファイルは2 GiBまでです。')
    with zipfile.ZipFile(path) as archive:
        members = _members(archive)
        if 'record.json' not in members or members['record.json'].file_size > 16*1024**2:
            raise ValueError('結果ファイルの目録がありません。')
        record = json.loads(archive.read('record.json'),
                            parse_constant=lambda value: (_ for _ in ()).throw(ValueError('Nonfinite JSON: '+value)))
        if not isinstance(record, dict) or not isinstance(record.get('id'), str):
            raise ValueError('結果ファイルの目録が不正です。')
        if (record.get('format') != FORMAT or record.get('version') != 2
                or not ID_PATTERN.fullmatch(record.get('id', ''))):
            raise ValueError('未対応の結果ファイル形式です。')
        files = record.get('files', {})
        if not isinstance(files, dict) or set(files) != set(members)-{'record.json'} or not set(REQUIRED) <= set(files):
            raise ValueError('結果ファイルの目録と内容が一致しません。')
        for name, item in files.items():
            if (not isinstance(item, dict) or item.get('bytes') != members[name].file_size
                    or not re.fullmatch(r'[a-f0-9]{64}', str(item.get('sha256', '')))):
                raise ValueError('結果ファイルの整合性情報が不正です。')
        project = record.get('project', {})
        if not isinstance(project, dict) or not isinstance(record.get('result_archive'), dict):
            raise ValueError('結果ファイルの条件・保存情報が不正です。')
        if record.get('digest') != project_digest(project) or validate_project(project):
            raise ValueError('結果に内包された条件の整合性を確認できません。')
        if not {'output/derived_quantities.json', 'output/derived_fields.npz'} <= set(files):
            raise ValueError('付随評価量の保存データがありません。')
        filename = record.get('result_archive', {}).get('filename', '')
        if not isinstance(filename, str) or not re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]{0,235}\.magnetresult', filename):
            raise ValueError('結果ファイルの保存名が不正です。')
        if record['result_archive'].get('id') != record['id'] or record['result_archive'].get('result_id') != record['id']:
            raise ValueError('結果ファイルの参照IDが一致しません。')
        if record.get('rf') is not None or record.get('rf_design_id') or 'output/rf_design.json' in files:
            from .rf_results import validate_bundle_section
            validate_bundle_section(record, archive.read)
        from .rf_device_results import validate_bundle as validate_rf_simulation
        validate_rf_simulation(record, archive.read)
        return record


def copy_run_data(run, stage):
    """Copy immutable numerical evidence; omit executables and duplicate fields."""
    run, stage = Path(run).resolve(), Path(stage).resolve()
    optional = ('host_execution.json', 'worker_identity.json', 'project_source.json',
                'config/gui_solver.json', 'config/experiment.json', 'config/case3d.json',
                'validation/input_geometry.json', 'validation/solver_sources.json',
                'validation/gui_runtime_manifest.json', 'logs/numerical_progress.jsonl',
                'output/roi_samples.npz')
    paths = set(REQUIRED) | {p for p in optional if (run/p).is_file()}
    for directory in ('results', 'logs'):
        for path in (run/directory).rglob('*'):
            if path.is_file() and path.suffix in ('.json', '.jsonl', '.csv', '.txt'):
                paths.add(path.relative_to(run).as_posix())
    total = 0
    for relative in sorted(paths):
        source = run/relative
        if not source.resolve().is_relative_to(run) or source.is_symlink() or not source.is_file():
            raise ValueError('結果の必須ファイルが見つかりません: '+relative)
        total += source.stat().st_size
        if len(paths) >= MAX_FILES or total > MAX_BYTES:
            raise ValueError('元の結果が保存上限を超えています。')
        target = stage/relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    manifest = read_json(stage/'output/field_manifest.json')
    if manifest.get('complete') is not True or manifest.get('verification', {}).get('status') != 'passed':
        raise ValueError('保存された3D場の検証記録がありません。')
    for item in manifest.get('files', []):
        name = _name(item['path'])
        if name not in paths or sha_file(stage/name) != item['sha256']:
            raise ValueError('元の磁場保存データが検証時から変わっています: '+name)
    return paths


def publish_exclusive(temporary, destination):
    # Windows rename is atomic and fails if the target exists. POSIX rename
    # replaces existing files, so use an exclusive link there instead.
    if os.name == 'nt':
        os.rename(temporary, destination)
    else:
        os.link(temporary, destination)


def publish(stage, record, destination):
    stage, destination = Path(stage), Path(destination)
    files = {p.relative_to(stage).as_posix(): dict(bytes=p.stat().st_size, sha256=sha_file(p))
             for p in sorted(stage.rglob('*')) if p.is_file()}
    record = {**record, 'files': files}
    if sum(p['bytes'] for p in files.values()) > MAX_BYTES or len(files) >= MAX_FILES:
        raise ValueError('保存結果の容量またはファイル数が上限を超えています。')
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, suffix='.tmp', delete=False) as stream:
            temporary = Path(stream.name)
        with zipfile.ZipFile(temporary, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=4) as archive:
            archive.writestr('record.json', json.dumps(record, ensure_ascii=False, allow_nan=False))
            for name in files:
                archive.write(stage/name, name, compress_type=zipfile.ZIP_STORED if name.endswith('.npz') else zipfile.ZIP_DEFLATED)
        with temporary.open('r+b') as stream:
            os.fsync(stream.fileno())
        try:
            publish_exclusive(temporary, destination)
        except FileExistsError:
            existing = read_record(destination)
            if existing['id'] != record['id'] or existing['digest'] != record['digest'] or existing['files'] != files:
                raise ValueError('同名の結果ファイルの内容が異なります。既存ファイルを保持します。')
    finally:
        if temporary and temporary.exists():
            temporary.unlink()
    return record


class BundleStore:
    def __init__(self, root, directory=None):
        self.root = Path(root).resolve()
        self.directory = Path(directory or self.root/'gui/projects').resolve()
        self.cache = self.root/'gui/result_cache'
        self._mounted = {}
        self._lock = threading.RLock()

    def find(self, identifier):
        if not ID_PATTERN.fullmatch(identifier):
            raise ValueError('結果IDが不正です。')
        for path in self.directory.glob('*'+EXTENSION):
            try:
                if read_record(path)['id'] == identifier:
                    return path
            except (ValueError, OSError, KeyError, zipfile.BadZipFile):
                continue
        raise FileNotFoundError('保存結果が見つかりません: '+identifier)

    def mount(self, identifier):
        with self._lock:
            path = self.find(identifier)
            stamp = (str(path), path.stat().st_size, path.stat().st_mtime_ns)
            if self._mounted.get(identifier) == stamp:
                return self.cache/identifier
            record = read_record(path)
            destination = self.cache/identifier
            self.cache.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='.import-', dir=self.cache) as temporary:
                stage = Path(temporary)
                with zipfile.ZipFile(path) as archive:
                    for name, entry in record['files'].items():
                        target = stage/name
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with archive.open(name) as source, target.open('wb') as output:
                            shutil.copyfileobj(source, output, 1024*1024)
                        if sha_file(target) != entry['sha256']:
                            raise ValueError('保存結果のハッシュが一致しません: '+name)
                # A package must carry an actually converged, verified final field.
                from .job_results import completed
                if not completed(stage):
                    raise ValueError('収束した完了場ではありません。')
                manifest = read_json(stage/'output/field_manifest.json')
                if manifest.get('verification', {}).get('status') != 'passed' or manifest.get('complete') is not True:
                    raise ValueError('3D場の保存検証が未完了です。')
                raw_project = read_json(stage/'output/project.json')
                if project_digest(raw_project) != record['numerical_project_digest']:
                    raise ValueError('計算結果と内包条件が一致しません。')
                def physics(value):
                    return {k:v for k,v in value.items() if k not in ('name', 'metadata', 'source')}
                if physics(raw_project) != physics(record['project']):
                    raise ValueError('保存条件が計算時の物理条件と一致しません。')
                for item in manifest.get('files', []):
                    name = _name(item['path'])
                    if name not in record['files'] or record['files'][name]['sha256'] != item['sha256']:
                        raise ValueError('3D場の検証目録と保存内容が一致しません。')
                if record.get('rf') is not None:
                    from .rf_results import validate_bundle_section
                    validate_bundle_section(record, lambda name:(stage/name).read_bytes(),
                        project=raw_project, metadata=read_json(stage/'output/field_state/metadata.json'),
                        case=read_json(stage/'output/field_state/case3d.json'))
                (stage/'bundle_record.json').write_text(json.dumps(record, ensure_ascii=False, allow_nan=False), encoding='utf-8')
                if destination.exists():
                    for name, entry in record['files'].items():
                        if (not (destination/name).resolve().is_relative_to(destination.resolve()) or
                                not (destination/name).is_file() or sha_file(destination/name) != entry['sha256']):
                            raise ValueError('展開済み結果が変更されています。キャッシュを確認してください。')
                    if read_json(destination/'bundle_record.json') != record:
                        raise ValueError('展開済み結果の目録が変更されています。')
                else:
                    # Rename a fully validated directory; no partially mounted result.
                    stage.rename(destination)
            self._mounted[identifier] = stamp
            return destination

    def import_file(self, source):
        record = read_record(source)
        self.directory.mkdir(parents=True, exist_ok=True)
        (self.root/'gui').mkdir(parents=True, exist_ok=True)
        # Validate every entry before publishing imported data into the library.
        with tempfile.TemporaryDirectory(prefix='.bundle-check-', dir=self.root/'gui') as temporary:
            isolated = Path(temporary)
            filename = record['result_archive']['filename']
            if Path(filename).name != filename or not filename.endswith(EXTENSION) or '/' in filename or '\\' in filename:
                raise ValueError('保存名が不正です。')
            shutil.copy2(source, isolated/filename)
            verifier = BundleStore(self.root, isolated)
            verifier.mount(record['id'])
        destination = self.directory/filename
        if destination.exists():
            if sha_file(destination) != sha_file(source):
                raise ValueError('同名の結果ファイルが既に存在します。')
        else:
            with tempfile.NamedTemporaryFile(dir=self.directory, suffix='.tmp', delete=False) as stream:
                temp = Path(stream.name)
            try:
                shutil.copy2(source, temp)
                publish_exclusive(temp, destination)
            finally:
                temp.unlink(missing_ok=True)
        return record

    def project(self, identifier):
        from .job_results import project
        return project(self.mount(identifier), self.root)

    def derived(self, identifier):
        """Read a checked small summary without extracting the native field payload."""
        path = self.find(identifier)
        record = read_record(path)
        name = 'output/derived_quantities.json'
        entry = record['files'].get(name)
        if entry is None:
            return None
        limit = 16*1024**2
        if not 0 < entry['bytes'] <= limit:
            raise ValueError('派生量の保存データが容量上限を超えています。')
        with zipfile.ZipFile(path) as archive, archive.open(name) as stream:
            data = stream.read(limit+1)
        if len(data) != entry['bytes'] or hashlib.sha256(data).hexdigest() != entry['sha256']:
            raise ValueError('派生量の保存データのハッシュが一致しません。')
        result = json.loads(data, parse_constant=lambda value: (_ for _ in ()).throw(ValueError('Nonfinite JSON: '+value)))
        if not isinstance(result, dict):
            raise ValueError('派生量の保存形式が不正です。')
        return result
