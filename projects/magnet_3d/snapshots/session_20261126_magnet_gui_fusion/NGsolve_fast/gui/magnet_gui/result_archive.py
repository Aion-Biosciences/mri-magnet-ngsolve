"""Named, append-only optimization snapshots referencing the retained 3D run.

No solve, copying of large fields, or modification of a run is performed here.
Publication is atomic and exclusive, including across independent GUI servers.
"""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile

from .schema import project_digest, validate_project

JST = timezone(timedelta(hours=9), 'JST')
JOB_ID = re.compile(r'gui_[0-9]{8}_[0-9]{6}_[a-f0-9]{8}')


def _read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def _finite(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError(f'{name} は0以上の有限の数値が必要です。')
    return float(value)


def optimization_status(result):
    opt = result.get('optimization', {})
    return 'converged' if opt.get('success') else 'iteration_limit' if opt.get('stop_reason') == 'iteration_limit' else 'not_converged'


def archive_filename(job, metrics):
    if not JOB_ID.fullmatch(job.get('id', '')):
        raise ValueError('結果保存の計算IDが不正です。')
    started = datetime.fromisoformat(job['created_at'].replace('Z', '+00:00'))
    if started.tzinfo is None or started.utcoffset() is None:
        raise ValueError('計算開始日時にタイムゾーンがありません。')
    started = started.astimezone(JST)
    rms = _finite(metrics.get('total_RMS_ppm'), '傾斜込みRMS [ppm]')
    mean = _finite(metrics.get('mean_mT'), '平均 |B| [mT]')
    return (f"result_{started:%Y%m%d_%H%M%S}_JST_RMS_total_{rms:.3f}ppm_"
            f"Bmean_{mean:.6f}mT__{job['id']}.json", started.isoformat())


class ResultArchive:
    def __init__(self, root, directory=None):
        self.root = Path(root).resolve()
        self.directory = Path(directory or self.root/'gui/projects').resolve()

    def ensure(self, run):
        """Publish once for a completed optimization; other states return None."""
        from .job_results import completed, project
        run = Path(run).resolve()
        if run.parent != (self.root/'runs').resolve() or not JOB_ID.fullmatch(run.name):
            raise ValueError('自動保存の参照先は管理されたGUI計算に限定されます。')
        if not completed(run):
            return None
        saved = _read(run/'output/gui_result.json')
        if saved.get('mode') != 'optimize':
            return None
        job = _read(run/'job.json')
        if job.get('id') != run.name or job.get('mode') != 'optimize':
            raise ValueError('計算ID・解析方式の保存記録が一致しません。')
        result = saved['result']
        if 'saved_state_nonlinear_relative_residual' in result:
            if _finite(result['saved_state_nonlinear_relative_residual'], '再読込後の残差') >= 1e-12:
                raise ValueError('再読込後の場が収束していません。')
        final_project = project(run, self.root)
        if final_project.get('metadata', {}).get('synthetic_validation'):
            return None  # Same visibility policy as the ordinary case catalogue.
        errors = validate_project(final_project)
        if errors:
            raise ValueError('\n'.join(errors[:10]))
        metrics = copy.deepcopy(result['metrics'])
        filename, started_jst = archive_filename(job, metrics)
        destination = self.directory/filename
        if not destination.resolve().is_relative_to(self.directory):
            raise ValueError('自動保存先が保存フォルダの外です。')
        # The run remains the owner of the large fields. Check all required
        # exports exist; no repeated full-field hashing/copying on each poll.
        required = ('output/project.json', 'output/gui_result.json', 'output/field_manifest.json',
                    'output/center_axis.csv', 'output/full_field.npz', 'output/roi_sections.npz',
                    'output/field_state/mesh.vol', 'output/field_state/potential.sol')
        for relative in required:
            path = (run/relative).resolve()
            if not path.is_relative_to(run) or not path.is_file():
                raise ValueError('結果の参照ファイルが見つかりません: '+relative)
        manifest = _read(run/'output/field_manifest.json')
        if manifest.get('complete') is not True or manifest.get('verification', {}).get('status') != 'passed':
            raise ValueError('保存した3D場の検証記録がありません。')
        status = _read(run/'worker_status.json')
        try:
            relative_path = destination.relative_to(self.root).as_posix()
        except ValueError:
            relative_path = str(destination)
        archive = dict(job_id=run.name, result_id=run.name, filename=filename, path=relative_path,
                       started_at=job['created_at'], started_at_jst=started_jst,
                       finished_at=status.get('finished_at'), metrics=metrics,
                       optimization_status=optimization_status(result),
                       stop_reason=result.get('optimization', {}).get('stop_reason'),
                       mean_constraint_passed=result.get('mean_constraint_passed'),
                       field_directory=(run/'output').relative_to(self.root).as_posix(),
                       field_manifest=(run/'output/field_manifest.json').relative_to(self.root).as_posix(),
                       rms_definition='ROI内の |B| の平均からの偏差のRMS / 平均 |B| × 10^6（傾斜込み、ppm）',
                       mean_definition='ROI重み付き平均 |B|（mT）',
                       timestamp_definition='計算開始日時をJST（UTC+09:00）で表示',
                       storage_note='条件・指標と元runの参照を保存。3D場・断面・Z軸データの参照には元の計算フォルダが必要です。',
                       source_sha256={relative:hashlib.sha256((run/relative).read_bytes()).hexdigest()
                                      for relative in ('job.json', 'output/project.json', 'output/gui_result.json', 'output/field_manifest.json')})
        record = dict(format='magnet-studio-project', version=1, id=destination.stem,
                      saved_at=datetime.now(timezone.utc).isoformat(), digest=project_digest(final_project),
                      project=final_project, result_archive=archive)

        def existing():
            stored = _read(destination)
            if (stored.get('format') != record['format'] or stored.get('version') != 1 or
                stored.get('id') != record['id'] or stored.get('digest') != record['digest'] or
                project_digest(stored.get('project', {})) != record['digest'] or
                stored.get('result_archive') != archive):
                raise ValueError('同名の自動保存ファイルの内容が一致しません。元ファイルを保持します: '+filename)
            return copy.deepcopy(stored['result_archive'])

        if destination.exists():
            return existing()
        self.directory.mkdir(parents=True, exist_ok=True)
        temp = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.directory, suffix='.tmp', delete=False) as stream:
                temp = Path(stream.name)
                json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
                stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
            try:
                # link() creates the name only if absent; readers never see a
                # partially written JSON and existing archives are not replaced.
                os.link(temp, destination)
            except FileExistsError:
                return existing()
        finally:
            if temp is not None and temp.exists():
                temp.unlink()
        return archive

    def status(self, run):
        try:
            archive = self.ensure(run)
            return {'saved_result':archive} if archive else {}
        except (OSError, ValueError, TypeError, KeyError) as exc:
            # Numerical completion is independent of an extra snapshot's IO.
            return {'saved_result_error':'結果の設定ファイルを自動保存できませんでした: '+str(exc)}

    def backfill(self):
        errors = []
        for path in sorted((self.root/'runs').glob('gui_*/job.json')):
            if not JOB_ID.fullmatch(path.parent.name):
                continue
            info = self.status(path.parent)
            if info.get('saved_result_error'):
                errors.append(dict(job_id=path.parent.name, error=info['saved_result_error']))
        return errors
