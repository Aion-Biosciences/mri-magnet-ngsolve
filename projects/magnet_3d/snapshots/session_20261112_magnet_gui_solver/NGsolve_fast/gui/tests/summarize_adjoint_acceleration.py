"""Summarize existing GUI adjoint evidence; never launch a solver.

Default invocation is read-only and prints Japanese text. Use --write with a new
--output-prefix directly in gui/validation to create an exclusive JSON/TXT pair.
Repeated --numerical, --benchmark and --diagnostic arguments accept file globs.
No application imports, NumPy, FEM, subprocesses or reference writes are used.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import glob
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_NUMERICAL = 'runs/gui_adjoint_check_*/validation/adjoint_numerics/report.json'
DEFAULT_BENCHMARK = 'gui/validation/adjoint_*optimization_*.json'
DEFAULT_DIAGNOSTIC = 'gui/validation/slsqp_stride_regression_*.json'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def rel(path):
    path = Path(path).resolve()
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def maximum(values):
    return max((v for v in values if number(v)), default=None)


def optional(path, default=None):
    return read(path) if Path(path).is_file() else default


def expand(patterns):
    paths = set()
    for pattern in patterns:
        absolute = str(ROOT / pattern) if not Path(pattern).is_absolute() else pattern
        matches = glob.glob(absolute)
        if not matches:
            raise ValueError(f'No evidence matched: {pattern}')
        paths.update(Path(p).resolve() for p in matches if Path(p).is_file())
    return sorted(paths)


def project_summary(project, active_variables=None):
    if not project:
        return None
    return dict(display_name=project.get('name'),
                magnets=sum(b.get('role') == 'magnet' for b in project.get('bodies', [])),
                active_variables=active_variables,
                note='実際の部品数・有効変数数を使用。プロジェクト表示名に残る個数とは区別する。')


def checks_summary(rows):
    """Keep all measured quantities and steps, including failed comparisons."""
    out = []
    for row in rows:
        keep = {key: row[key] for key in ('column', 'step_rad', 'relative_error', 'passed',
                                          'same_FE_topology', 'nonlinear_backend', 'geometry_path') if key in row}
        if 'comparisons' in row:
            keep['comparisons'] = row['comparisons']
        out.append(keep)
    return out


def numerical_summary(path, data):
    run = path.parents[2]
    scope = optional(run / 'validation/check_scope.json', {})
    base = data.get('base_forward', {})
    adjoint = data.get('adjoint', {})
    gui_manifest = optional(run / 'validation/gui_runtime_manifest.json', {})
    relevant_gui = {k: v for k, v in gui_manifest.items()
                    if k.replace('\\', '/').rsplit('/', 1)[-1] in
                    ('solver_adapter.py', 'solver_adjoint.py', 'solver_motion.py', 'geometry.py',
                     'outer_magnets.py', 'outer_yoke.py', 'yoke_fit.py', 'array_recipe.py')}
    mesh_path = path.parent / 'base/mesh.vol'
    result = dict(evidence=rel(path), sha256=sha(path), run=rel(run), status=data.get('status', 'unknown'),
                  verification_finished=data.get('complete') is True, error=data.get('error'),
                  project_hash=data.get('project_hash'),
                  project=project_summary(optional(run / 'project_input.json'), scope.get('active_variables')),
                  source=scope.get('source', scope.get('synthetic_fixture')),
                  threads=data.get('threads'), BLAS_threads=data.get('BLAS_threads'),
                  selected_columns=data.get('selected_columns'), full_gradient=data.get('full_gradient'),
                  field_solves=data.get('field_solves'), acceptance_limits=data.get('acceptance_limits'),
                  field=dict(DOF=base.get('DOF'), Newton_updates=base.get('Newton_updates'),
                             CG_iterations=base.get('CG_iterations'),
                             nonlinear_relative_residual=base.get('nonlinear_relative_residual'),
                             metrics=base.get('metrics'),
                             saved_field_comparison=data.get('saved_field_comparison')),
                  adjoint=dict(complete=adjoint.get('complete'), method=adjoint.get('method'),
                               linear_solves=adjoint.get('linear_solves'),
                               requested_columns=adjoint.get('requested_columns'),
                               fallback_columns=adjoint.get('fallback_columns'),
                               linear=adjoint.get('linear'), shared_context=adjoint.get('shared_context'),
                               gradients_per_variable=adjoint.get('gradients_per_variable')),
                  checks={name: checks_summary(data.get(name, [])) for name in
                          ('residual_ALE_checks', 'deformed_field_checks', 'remesh_FD_checks')},
                  timing=dict(host=optional(run / 'validation/host_clock.json'),
                              internal_driver_s=data.get('driver_elapsed_s'),
                              internal_forward_call_s=base.get('driver_solve_call_s'),
                              internal_adjoint_s=adjoint.get('wall_s'),
                              internal_adjoint_parts_s=adjoint.get('timing_s'),
                              internal_shape_columns_s=adjoint.get('shape_column_wall_s')),
                  identity=dict(base_mesh_sha256=sha(mesh_path) if mesh_path.is_file() else None,
                                gui_numerical_code=relevant_gui,
                                solver_code=optional(run / 'validation/solver_sources.json', {})))
    return result


def compact_job(record):
    job, opt = record.get('job', {}), record.get('optimization') or {}
    return dict(id=job.get('id'), method=job.get('gradient_method'), status=job.get('status'),
                error=job.get('error'), host_wall_s=record.get('host_wall_s'),
                all_saved_fields_converged=record.get('all_saved_fields_converged'),
                saved_field_count=len(record.get('fields', [])),
                maximum_nonlinear_relative_residual=maximum(
                    f.get('nonlinear_relative_residual') for f in record.get('fields', [])),
                maximum_linear_relative_residual=maximum(
                    f.get('max_linear_relative_residual') for f in record.get('fields', [])),
                optimization=opt, selected_metrics=record.get('selected_metrics'),
                field_solves=record.get('field_solves'), evaluations=record.get('evaluations'),
                gradient_records=len(record.get('gradients', [])),
                adjoint_records=len(record.get('adjoints', [])),
                selected_nonlinear_relative_residual=record.get('selected_nonlinear_relative_residual'),
                execution_settings=record.get('execution_settings'))


def benchmark_summary(path, data):
    comparison = dict(data.get('comparison') or {})
    records = data.get('jobs', [])
    # Even a manually edited or partial report cannot turn a cancelled job into
    # an accepted speed comparison by retaining an old ratio field.
    accepted = (data.get('complete') is True and len(records) == 2
                and comparison.get('comparable_completed_pair') is True
                and all(comparison.get(k) is True for k in ('exact_input_identical',
                        'numerical_and_stopping_settings_identical', 'runtime_code_identical'))
                and {r.get('job', {}).get('gradient_method') for r in records} == {'finite_difference', 'adjoint'}
                and all(r.get('job', {}).get('status') == 'completed'
                        and r.get('all_saved_fields_converged') is True for r in records)
                and data.get('reference_unchanged') is True)
    comparison['host_wall_time_ratio_FD_over_adjoint'] = (
        comparison.get('host_wall_time_ratio_FD_over_adjoint') if accepted else None)
    first_run = ROOT / records[0]['run'] if records and records[0].get('run') else None
    project = optional(first_run / 'project_input.json') if first_run else None
    return dict(evidence=rel(path), sha256=sha(path), included_in_speed_comparisons=accepted,
                complete=data.get('complete') is True, error=data.get('error'),
                source=data.get('project_source'),
                project=project_summary(project, len(data.get('initial_rad', []))),
                exact_input_digest=data.get('exact_input_digest'), threads=data.get('threads'),
                BLAS_threads=data.get('BLAS_threads'), max_iterations=data.get('max_iterations'),
                numerics=data.get('numerics'), clock=data.get('clock'), jobs=[compact_job(r) for r in records],
                comparison=comparison, reference_unchanged=data.get('reference_unchanged'),
                excluded_reason=None if accepted else
                '未完了・キャンセル・失敗、または同一条件/収束/参照不変の検証不足。高速化率には使用しない。')


def thread_comparisons(numerical):
    """Compare internal phases only when the mesh and numerical code agree.

    Host timing remains visible, but contains a different mix of FD/ALE checks in
    these validation runs. Consequently it is never used as thread speedup.
    """
    pairs = []
    for row in numerical:
        if row['status'] != 'passed' or row.get('threads') not in (2, 4):
            continue
        candidates = [b for b in numerical if b['status'] == 'passed' and b.get('threads') == 1
                      and b.get('project_hash') == row.get('project_hash')
                      and b['adjoint'].get('requested_columns') == row['adjoint'].get('requested_columns')]
        if not candidates:
            continue
        # Prefer a verified identical numerical path; otherwise retain the most
        # recent available record as an explicitly uncontrolled observation.
        def matched(b):
            return bool(b['identity']['base_mesh_sha256'] and b['identity'] == row['identity'])
        baseline = max(candidates, key=lambda b: (matched(b), b['evidence']))
        controlled = matched(baseline)
        phases = {}
        for key in ('internal_forward_call_s', 'internal_adjoint_s'):
            a, b = baseline['timing'].get(key), row['timing'].get(key)
            phases[key] = dict(threads1_s=a, threadsN_s=b,
                               ratio_1_over_N=a / b if controlled and number(a) and number(b) and b > 0 else None)
        pairs.append(dict(baseline=baseline['evidence'], comparison=row['evidence'], threads=row['threads'],
                          project_hash=row['project_hash'], mesh_and_numerical_code_identical=controlled,
                          phases=phases, host_speedup=None,
                          note='内部の単一工程の実測。ホスト総時間は検証項目数や起動待ちを含むため倍率を算出しない。'
                               '最適化全体の高速化率ではない。'))
    return pairs


def build_report(numerical_paths, benchmark_paths, diagnostic_paths):
    numerical, benchmarks, diagnostics, unreadable = [], [], [], []
    for category, paths in (('numerical', numerical_paths), ('benchmark', benchmark_paths), ('diagnostic', diagnostic_paths)):
        for path in paths:
            try:
                data = read(path)
                if category == 'numerical':
                    numerical.append(numerical_summary(path, data))
                elif category == 'benchmark':
                    benchmarks.append(benchmark_summary(path, data))
                else:
                    diagnostics.append(dict(evidence=rel(path), sha256=sha(path),
                                            excluded_from_speed_comparisons=True, details=data))
            except (OSError, ValueError, KeyError, TypeError) as exc:
                unreadable.append(dict(evidence=rel(path), category=category, error=str(exc)))
    return dict(schema_version=1, generated_at_UTC=datetime.now(timezone.utc).isoformat(),
                scope='既存のGUI随伴法検証・少数ケース全最適化計測の集約。新しい解析は実行していない。',
                new_FEM_solves=0, numerical_checks=numerical,
                completed_optimization_comparisons=[b for b in benchmarks if b['included_in_speed_comparisons']],
                excluded_optimization_runs=[b for b in benchmarks if not b['included_in_speed_comparisons']],
                thread_phase_comparisons=thread_comparisons(numerical), diagnostics=diagnostics,
                unreadable_evidence=unreadable,
                interpretation=[
                    '磁場一致は同じ形状・メッシュ・材料・ROI・収束精度で比較した値を評価する。'
                    '最適化の終点が異なるときの磁場差をGPU計算誤差とは呼ばない。',
                    '同一メッシュ接続の変形差分/Taylor検証は離散モデルの随伴微分を検証する。'
                    '再メッシュ差分はメッシュ生成のばらつきを含む。両者を区別し、不一致を隠さない。',
                    '残差ALE検証は離散残差の形状微分の検査であり、全変数の独立FEM有限差分一致を意味しない。',
                    '2右辺の随伴解から目的関数と平均磁場制約の勾配を得る。形状生成の差分を用いる半解析的な部分は残る。'
                    'これは全パラメータについてFEMを差分再計算する方式とは計算回数が異なる。',
                    'ホスト総時間にはGUI実行準備・解法・勾配・出力・終了処理を含む。'
                    'WSL内部工程タイマーとは時計と対象範囲が異なるため混ぜない。',
                    '全最適化の倍率は、同じ入力・停止条件の少数テストケースにおける実測。'
                    '停止理由と終点品質を併記し、本番54磁石15変数への倍率を外挿しない。',
                    '取消したSLSQP配列配置不具合の試行は診断資料。修正は有限差分と随伴法の両方に共通適用し、'
                    '不具合修正前の時間を高速化の分母に使わない。'])


def fmt(value, digits=6):
    return f'{value:.{digits}g}' if number(value) else '未記録'


def check_text(rows):
    if not rows:
        return '未実施'
    values = [comp for r in rows for comp in r.get('comparisons', {}).values()] or rows
    failures = sum(v.get('passed') is False for v in values)
    unknown = sum(v.get('passed') is None for v in values)
    maximum_error = maximum(v.get('relative_error') for v in values)
    return f'{len(rows)}組、失敗{failures}・判定なし{unknown}、最大相対差 {fmt(maximum_error)}'


def render_text(report):
    lines = ['GUI最適化高速化の検証記録', f"作成日時（UTC）: {report['generated_at_UTC']}",
             report['scope'], '', '確認した数値精度']
    for row in report['numerical_checks']:
        p, f, a = row.get('project') or {}, row['field'], row['adjoint']
        lines.extend([f"- {row['run']}: {row['status']}（検査終了={row['verification_finished']}）",
                      f"  実数: 磁石{p.get('magnets', '不明')} / 有効変数{p.get('active_variables', '不明')}、"
                      f"CPU {row.get('threads')}スレッド、DOF {f.get('DOF')}、非線形残差 {fmt(f.get('nonlinear_relative_residual'))}"])
        if p.get('display_name'):
            lines.append(f"  保存された表示名: {p['display_name']}")
        if f.get('saved_field_comparison'):
            c = f['saved_field_comparison']
            lines.append(f"  保存磁場との一致: 判定={c.get('passed')}、ポテンシャル相対L2 {fmt(c.get('phi_relative_l2'))}、"
                         f"ROI磁場最大差 {fmt(c.get('ROI_vector_max_T'))} T")
        if a.get('complete'):
            lines.append(f"  随伴解 {a.get('linear_solves')}右辺、感度{len(a.get('requested_columns') or [])}列、"
                         f"FD代替{len(a.get('fallback_columns') or [])}列")
        for name, label in (('residual_ALE_checks', '残差ALE'), ('deformed_field_checks', '同一接続メッシュの場/Taylor'),
                            ('remesh_FD_checks', '再メッシュFD')):
            lines.append(f"  {label}: {check_text(row['checks'][name])}")
        timing, host = row['timing'], row['timing'].get('host') or {}
        lines.append(f"  内部工程: 順解析 {fmt(timing.get('internal_forward_call_s'))} s、随伴・感度 {fmt(timing.get('internal_adjoint_s'))} s。"
                     f"ホスト検証全体 {fmt(host.get('host_wall_s'))} s（速度比較には使用しない）")
        if row.get('error'):
            lines.append(f"  エラー: {row['error']}")
        lines.append(f"  根拠: {row['evidence']}")
    lines.extend(['', '最適化全体の実測（完了・同条件確認済み）'])
    if not report['completed_optimization_comparisons']:
        lines.append('比較可能な完了ペアは、この集約時点ではありません。高速化率は未確定です。')
    for row in report['completed_optimization_comparisons']:
        c, p = row['comparison'], row.get('project') or {}
        lines.extend([f"- {row['evidence']}",
                      f"  対象: {row.get('source')} / 実数 {p.get('magnets')}磁石・{p.get('active_variables')}変数。"
                      f"同一入力={c.get('exact_input_identical')}、同一精度・停止条件={c.get('numerical_and_stopping_settings_identical')}。",
                      f"  ホスト実測 FD/随伴 = {fmt(c.get('host_wall_time_ratio_FD_over_adjoint'))} 倍。"
                      f"両方式の最適化収束フラグ={c.get('both_optimizer_successful')}。"])
        for job in row['jobs']:
            opt = job['optimization']
            lines.append(f"  {job['method']}: {fmt(job['host_wall_s'])} s、停止={opt.get('stop_reason')}、"
                         f"FEM求解{job.get('field_solves')}、評価{job.get('evaluations')}、"
                         f"保存場の最大非線形残差 {fmt(job.get('maximum_nonlinear_relative_residual'))}")
        for key, quality in c.get('final_quality', {}).items():
            lines.append(f"  終点 {key}: FD={fmt(quality.get('finite_difference'))}、随伴={fmt(quality.get('adjoint'))}、"
                         f"相対差={fmt(quality.get('relative_difference'))}")
        lines.append(f"  終点角度の最大差 {fmt(c.get('max_selected_angle_difference_rad'))} rad。"
                     '異なる終点の比較であり、磁場計算の数値一致検証とは別です。')
    lines.extend(['', '速度比較から除外した試行'])
    if not report['excluded_optimization_runs']:
        lines.append('該当なし。')
    for row in report['excluded_optimization_runs']:
        statuses = ', '.join(f"{j['method']}={j['status']}" for j in row['jobs']) or '結果なし'
        lines.append(f"- {row['evidence']}: {statuses}。{row['excluded_reason']}")
    lines.extend(['', 'CPUスレッド数と内部工程時間'])
    if not report['thread_phase_comparisons']:
        lines.append('比較可能な記録なし。')
    for pair in report['thread_phase_comparisons']:
        lines.append(f"- 1 → {pair['threads']}スレッド。メッシュ・数値処理コード一致={pair['mesh_and_numerical_code_identical']}")
        for key, label in (('internal_forward_call_s', '順解析'), ('internal_adjoint_s', '随伴・感度')):
            values = pair['phases'][key]
            lines.append(f"  {label}: {fmt(values['threads1_s'])} → {fmt(values['threadsN_s'])} s、"
                         f"内部工程倍率 {fmt(values['ratio_1_over_N'])}")
        lines.extend([f"  {pair['note']}", f"  根拠: {pair['baseline']} / {pair['comparison']}"])
    lines.extend(['', '診断と解釈の範囲'])
    for diag in report['diagnostics']:
        lines.append(f"- {diag['evidence']}: 診断資料。全最適化の速度比較から除外。")
    lines.extend(f'- {note}' for note in report['interpretation'])
    for missing in report['unreadable_evidence']:
        lines.append(f"- 読込未完了/失敗: {missing['evidence']}: {missing['error']}")
    return '\n'.join(lines) + '\n'


def write_new_report(report, prefix):
    prefix = Path(prefix).resolve()
    if prefix.parent != (ROOT / 'gui/validation').resolve() or prefix.suffix:
        raise ValueError('Choose a new extensionless output prefix directly in gui/validation.')
    paths = [prefix.with_suffix('.json'), prefix.with_suffix('.txt')]
    if any(p.exists() for p in paths):
        raise FileExistsError('Refusing to overwrite an existing report pair.')
    # Exclusive creation remains necessary even after the friendly pre-check.
    json_file = paths[0].open('x', encoding='utf-8')
    try:
        text_file = paths[1].open('x', encoding='utf-8')
    except BaseException:
        json_file.close()
        paths[0].unlink()  # Only the empty file just exclusively created here.
        raise
    with json_file, text_file:
        json.dump(report, json_file, indent=2, ensure_ascii=False, allow_nan=False)
        json_file.write('\n')
        text_file.write(render_text(report))
    return paths


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--numerical', action='append', help='Numerical report path/glob (repeatable).')
    parser.add_argument('--benchmark', action='append', help='Whole optimization report path/glob (repeatable).')
    parser.add_argument('--diagnostic', action='append', help='Excluded diagnostic JSON path/glob (repeatable).')
    parser.add_argument('--write', action='store_true', help='Explicitly create a new JSON/TXT pair.')
    parser.add_argument('--output-prefix', type=Path, help='New extensionless path directly in gui/validation.')
    args = parser.parse_args(argv)
    if args.write != (args.output_prefix is not None):
        parser.error('--write and --output-prefix must be provided together')
    def resolve(values, default):
        # An absent default glob is normal before the first measurement; an
        # explicitly requested nonexistent path is a useful actionable error.
        return expand(values) if values else sorted((ROOT).glob(default))
    try:
        report = build_report(resolve(args.numerical, DEFAULT_NUMERICAL),
                              resolve(args.benchmark, DEFAULT_BENCHMARK),
                              resolve(args.diagnostic, DEFAULT_DIAGNOSTIC))
        if args.write:
            for path in write_new_report(report, args.output_prefix):
                print(rel(path))
        else:
            print(render_text(report))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
