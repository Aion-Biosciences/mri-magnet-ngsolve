"""Read-only validation reports; never import bundled code or run a solver."""
from pathlib import Path

from .jobs import read
from .result_bundle import sha_file

FORMAT = 'magnet-rf-validation/1.0'
SUITES = ('smoke', 'reference')


def load_report(run):
    run = Path(run).resolve()
    state = read(run/'rf_status.json', {})
    path = run/'output/rf_validation.json'
    if not state.get('report_available') or not path.is_file():
        return None
    if path.is_symlink() or path.stat().st_size > 16*1024**2:
        raise ValueError('RF検証レポートの保存形式が不正です。')
    if sha_file(path) != state.get('report_sha256'):
        raise ValueError('RF検証レポートの保存ハッシュが一致しません。')
    report = read(path)
    if (not isinstance(report, dict) or report.get('format') != FORMAT or
            report.get('status') not in ('passed', 'failed', 'incomplete') or
            not isinstance(report.get('cases'), list)):
        raise ValueError('RF検証レポートのデータ契約が不正です。')
    return report


def catalog(root, jobs):
    rows = [row for row in jobs.list()['jobs'] if row.get('action') == 'validate_reference']
    reports = []
    for job in rows:
        try:
            report = load_report(Path(root)/'runs'/job['id'])
            if report is not None:
                reports.append(dict(job_id=job['id'], created_at=job['created_at'], report=report))
        except (OSError, ValueError) as exc:
            reports.append(dict(job_id=job['id'], error=str(exc)))
    return dict(format='magnet-rf-validation-catalog/1.0', stage=2,
                scope='reference_models_only', suites=list(SUITES), jobs=rows,
                reports=reports, user_coil_solver_available=False,
                message='CPU複素RFの小規模基準モデルを検証します。編集中のコイル・磁石のQを計算する機能ではありません。')
