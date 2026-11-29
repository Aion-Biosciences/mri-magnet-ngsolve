"""Append-only, self-contained optimization result publication; no FEM solve."""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
import hashlib
import math
from pathlib import Path
import re
import tempfile
import threading
import zipfile

from .schema import project_digest, validate_project
from .condition_identity import describe_condition
from .result_bundle import FORMAT, EXTENSION, read_json, read_record, copy_run_data, publish

JST = timezone(timedelta(hours=9), 'JST')
JOB_ID = re.compile(r'gui_[0-9]{8}_[0-9]{6}_[a-f0-9]{8}')


def _finite(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError(f'{name} は0以上の有限の数値が必要です。')
    return float(value)


def optimization_status(result):
    opt = result.get('optimization', {})
    return 'converged' if opt.get('success') else 'iteration_limit' if opt.get('stop_reason') == 'iteration_limit' else 'not_converged'


def archive_filename(job, metrics, project=None):
    if not JOB_ID.fullmatch(job.get('id', '')):
        raise ValueError('結果保存の計算IDが不正です。')
    started = datetime.fromisoformat(job['created_at'].replace('Z', '+00:00'))
    if started.tzinfo is None or started.utcoffset() is None:
        raise ValueError('計算開始日時にタイムゾーンがありません。')
    started = started.astimezone(JST)
    rms = _finite(metrics.get('total_RMS_ppm'), '傾斜込みRMS [ppm]')
    mean = _finite(metrics.get('mean_mT'), '平均 |B| [mT]')
    slug = describe_condition(project)['filename_slug'] if project else 'conditions'
    return (f"result_{started:%Y%m%d_%H%M%S}_JST_{slug}_RMS{rms:.3f}ppm_"
            f"Bmean{mean:.6f}mT_{job['id'][-8:]}{EXTENSION}", started.isoformat())


class ResultArchive:
    def __init__(self, root, directory=None):
        self.root = Path(root).resolve()
        self.directory = Path(directory or self.root/'gui/projects').resolve()
        self._known = {}
        self._lock = threading.RLock()

    def ensure(self, run, force=False):
        """Publish once. Historical runs require explicit export (force=True)."""
        from .job_results import completed, project
        from .derived_quantities import write_derived_quantities
        run = Path(run).resolve()
        if run.parent != (self.root/'runs').resolve() or not JOB_ID.fullmatch(run.name):
            raise ValueError('自動保存の参照先は管理されたGUI計算に限定されます。')
        with self._lock:
            cached = self._known.get(run.name)
            if cached and (self.directory/cached['filename']).is_file():
                return copy.deepcopy(cached)
            for path in self.directory.glob('*'+EXTENSION):
                try:
                    record = read_record(path)
                    if (record['result_archive']['job_id'] == run.name and not record.get('nmr_evaluation_id')
                            and not record.get('rf_design_id')):
                        meta = {**record['result_archive'], 'path':str(path), 'bytes':path.stat().st_size}
                        self._known[run.name] = meta
                        return copy.deepcopy(meta)
                except (ValueError, OSError, KeyError, zipfile.BadZipFile):
                    continue
            if not completed(run):
                return None
            job = read_json(run/'job.json')
            if not force and job.get('result_storage') != 'bundle/2':
                return None
            saved = read_json(run/'output/gui_result.json')
            mode = saved.get('mode')
            if mode != 'optimize' and not (force and mode == 'single'):
                return None
            if job.get('id') != run.name or job.get('mode') != mode:
                raise ValueError('計算ID・解析方式の保存記録が一致しません。')
            result = saved['result']
            if 'saved_state_nonlinear_relative_residual' in result:
                if _finite(result['saved_state_nonlinear_relative_residual'], '再読込後の残差') >= 1e-12:
                    raise ValueError('再読込後の場が収束していません。')
            final_project = project(run, self.root)
            if final_project.get('metadata', {}).get('synthetic_validation') and not force:
                return None
            errors = validate_project(final_project)
            if errors:
                raise ValueError('\n'.join(errors[:10]))
            identity = describe_condition(final_project)
            final_project.setdefault('metadata', {}).setdefault('original_label', final_project['name'])
            final_project['name'] = identity['title']
            final_project['metadata']['condition_identity'] = identity
            metrics = copy.deepcopy(result['metrics'])
            filename, started_jst = archive_filename(job, metrics, final_project)
            destination = self.directory/filename
            numerical_digest = project_digest(read_json(run/'output/project.json'))
            identifier = 'bundle_'+hashlib.sha256((run.name+numerical_digest).encode()).hexdigest()
            archive = dict(id=identifier, job_id=run.name, result_id=identifier, filename=filename,
                path=str(destination), started_at=job['created_at'], started_at_jst=started_jst,
                finished_at=read_json(run/'worker_status.json').get('finished_at'), metrics=metrics,
                mode=mode, optimization_status=optimization_status(result) if mode == 'optimize' else 'not_run',
                stop_reason=result.get('optimization', {}).get('stop_reason'),
                mean_constraint_passed=result.get('mean_constraint_passed'), self_contained=True,
                rms_definition='ROI内の |B| の平均からの偏差のRMS / 平均 |B| × 10^6（傾斜込み、ppm）',
                mean_definition='ROI重み付き平均 |B|（mT）',
                timestamp_definition='計算開始日時をJST（UTC+09:00）で表示',
                storage_note='条件・3D解・断面磁場・Z軸・評価量・最適化履歴を内包。元の計算フォルダなしで再表示できます。')
            record = dict(format=FORMAT, version=2, id=identifier,
                saved_at=datetime.now(timezone.utc).isoformat(), digest=project_digest(final_project),
                numerical_project_digest=numerical_digest, project=final_project,
                condition_identity=identity, result_archive=archive)
            self.directory.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='.result-', dir=self.directory) as temporary:
                stage = Path(temporary)
                copy_run_data(run, stage)
                write_derived_quantities(stage/'output')
                publish(stage, record, destination)
            archive['bytes'] = destination.stat().st_size
            self._known[run.name] = archive
            return copy.deepcopy(archive)

    def status(self, run):
        try:
            archive = self.ensure(run)
            return {'saved_result':archive} if archive else {}
        except (OSError, ValueError, TypeError, KeyError, zipfile.BadZipFile) as exc:
            return {'saved_result_error':'結果を自動保存できませんでした: '+str(exc)}

    def backfill(self):
        # Historical data are exported on demand, never batch-converted by polling.
        return []
