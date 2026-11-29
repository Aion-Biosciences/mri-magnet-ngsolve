"""Read converged GUI calculations with their immutable physical snapshot."""
import copy
import csv
import hashlib
import json


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def completed(run):
    try:
        result = read(run/'output/gui_result.json')['result']
        return read(run/'worker_status.json').get('status') == 'completed' and result.get('complete') is True and 0 <= result['nonlinear_relative_residual'] < 1e-12
    except (OSError, ValueError, KeyError, TypeError):
        return False


def project(run, root):
    if not completed(run):
        raise ValueError('この計算には完了した収束場がありません。')
    path = run/'output/project.json'
    p = read(path)
    if (run/'bundle_record.json').is_file():
        record = read(run/'bundle_record.json')
        p = copy.deepcopy(record['project'])
    from .condition_identity import describe_condition
    identity = describe_condition(p)
    p.setdefault('metadata', {}).setdefault('original_label', p['name'])
    p['name'] = identity['title']
    p['metadata']['condition_identity'] = identity
    p.setdefault('metadata', {})['calculation_input_source'] = copy.deepcopy(p.get('source'))
    p['source'] = dict(run_id=run.name, case_path=path.relative_to(root).as_posix(), hash=hashlib.sha256(path.read_bytes()).hexdigest(), label='GUI計算: '+p['name'], computed=True)
    return p


def results(run, root):
    p = project(run, root)
    saved = read(run/'output/gui_result.json')
    result, mode = saved['result'], saved['mode']
    from .field_data import list_fields
    from .schema import project_digest
    with (run/'output/center_axis.csv').open(encoding='utf-8', newline='') as stream:
        reader = csv.DictReader(stream)
        columns = reader.fieldnames
        rows = [{k: float(v) for k, v in row.items()} for row in reader]
    opt = result.get('optimization', {})
    method = opt.get('gradient_method', 'finite_difference_gpu_forward')
    optimization_definition = ('収束場を共有した2右辺随伴法。GUIの形状・磁化の連動を微分し、未対応列の有限差分補完は記録します。'
                               if method in ('adjoint', 'two_rhs_adjoint') else
                               'GPU順解析の有限差分勾配。形状・配置・ヨークの変更を含めます。')
    extra = {}
    if (run/'output/derived_quantities.json').is_file():
        extra['derived_quantities'] = read(run/'output/derived_quantities.json')
    if (run/'bundle_record.json').is_file():
        extra['saved_result'] = read(run/'bundle_record.json')['result_archive']
    return dict(case_id=run.name, computed=True, input_hash=saved['input_hash'], project_hash=project_digest(read(run/'output/project.json')),
                input_revision=read(run/'project_input.json').get('revision'), metrics=result['metrics'], states=[],
                status=dict(fem='converged', constraints='passed' if result.get('mean_constraint_passed') else 'failed',
                            verification='not_run', optimization='not_run' if mode == 'single' else 'converged' if opt.get('success') else 'iteration_limit' if opt.get('stop_reason') == 'iteration_limit' else 'not_converged',
                            stop_reason=opt.get('stop_reason'), numerical_residual=result['nonlinear_relative_residual'], global_optimum_certified=False),
                roi=p['roi'], objective=p['objective'], source=p['source'], optimization=opt,
                definitions=dict(field='入力スナップショットの収束した3D非線形場', gradient='ROI fit 勾配とZ軸局所差分は異なる量です。',
                                 verification='独立p5等の精度検証は未実施です。Newton残差の合格とは区別します。', optimization=optimization_definition if mode != 'single' else '初期条件の単発解析です。'),
                axis=dict(x_key='z_mm', columns=columns, rows=rows, series={k:[row[k] for row in rows] for k in columns}, count=len(rows),
                          source=(run/'output/center_axis.csv').relative_to(root).as_posix(), line=dict(x_mm=0., y_mm=0.),
                          canonical_label=f"GUI計算 p{result['order']} / {saved['backend'].upper()}",
                          units=dict(z_mm='mm', Bx_T='T', By_T='T', Bz_T='T', magnitude_T='T', gradient_T_m='T/m')),
                maps=[], fields=list_fields(root, run, run.name), fields_error=None, saved_only=False,
                new_FEM_solves=saved.get('field_solves',saved['evaluations']), storage=saved['manifest'], **extra)
