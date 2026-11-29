"""Bounded RF SNR search. Every objective value comes from the full RF pipeline.

This module is data-only: no NGSolve import, geometry meshing or field shortcut.
The deterministic search can be tested with an injected evaluator. Checkpoints
are tied to the exact project, normalized design and implementation manifest.
"""
from __future__ import annotations

import copy
import math
import time

from .rf_geometry import build_geometry
from .rf_preflight import preflight_device
from .rf_results import digest, encoded
from .rf_schema import normalize_design

FORMAT = 'magnet-rf-optimization/1.0'
CHECKPOINT_FORMAT = 'magnet-rf-optimization-checkpoint/1.0'
METHOD = 'bounded_coordinate_pattern_search_v1'
COIL_PATHS = ('coil.center_xy_m.0', 'coil.center_xy_m.1', 'coil.inner_diameter_m',
              'coil.turns', 'coil.gap_m', 'coil.lift_m')
PCB_PATHS = ('pcb.trace_width_m', 'pcb.nominal_oz', 'pcb.layers', 'pcb.connection')
REFINE_FACTOR = .75
REFINE_TOLERANCE = .01
STEP_TOLERANCE = .001
MAX_CHECKPOINT_BYTES = 16*1024**2


class EvaluationBudgetExceeded(TimeoutError):
    """An interrupted attempt remains charged; this is not a wall-time limit."""


class CandidateEvaluationTimeout(TimeoutError):
    """One full candidate exceeded its cap; the total search budget may remain."""


def get_path(value, path):
    for part in path.split('.'):
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def set_path(value, path, item):
    parts = path.split('.')
    for part in parts[:-1]:
        value = value[int(part)] if isinstance(value, list) else value[part]
    value[int(parts[-1]) if isinstance(value, list) else parts[-1]] = item


def _geometry_check(project, design):
    readiness = preflight_device(project, design)
    if not readiness['ready']:
        raise ValueError('RF最適化の入力条件: '+' / '.join(x['message'] for x in readiness['issues']))
    geometry = build_geometry(project, design)
    if geometry['validation']['status'] != 'passed':
        raise ValueError('RF形状制約: '+' / '.join(geometry['validation'].get('issues', [])))
    return geometry


def validate_optimization(project, design):
    """Validate requested variables before creating a numerical job."""
    design = normalize_design(design)
    opt = design['optimization']
    if opt['objective'] != 'snr_terminal' or design['receiver']['observation'] != 'terminal_t0':
        raise ValueError('RF最適化は理想90度励起直後の源端SNR（snr_terminal / terminal_t0）のみ対応します。')
    if opt['max_evaluations'] < 4:
        raise ValueError('初期条件・候補1回・独立メッシュ再評価2回のため、評価上限は4以上が必要です。')
    variables = [copy.deepcopy(p) for p in opt['parameters'] if p['enabled']]
    if not variables:
        raise ValueError('最適化するコイルパラメータを1つ以上選択してください。')
    allowed = set(COIL_PATHS) | (set(PCB_PATHS) if design['coil']['kind'] == 'pcb' else set())
    for p in variables:
        path = p['path']
        if path not in allowed:
            raise ValueError(path+': 今回はコイル方式・磁石・材料/めっきシナリオ・リッツ製品仕様を固定します。未確認の束径は推定しません。')
        initial = get_path(design, path)
        if p['kind'] == 'catalog':
            if len(p['choices']) < 2 or initial not in p['choices']:
                raise ValueError(path+': 初期値を含む2個以上の候補が必要です。')
        elif not p['lower'] <= initial <= p['upper'] or p['lower'] == p['upper']:
            raise ValueError(path+': 初期値を含む幅のある上下限が必要です。')
    paths = {p['path'] for p in variables}
    if paths & {'pcb.layers', 'pcb.nominal_oz'} and design['pcb']['layer_copper_thickness_m'] is not None:
        raise ValueError('各層の完成銅厚が個別指定されている場合、層数・公称ozの自動変更はできません。')
    if 'pcb.nominal_oz' in paths and not math.isclose(design['pcb']['copper_thickness_m'],
            design['pcb']['nominal_oz']*35e-6, rel_tol=1e-12, abs_tol=1e-15):
        raise ValueError('公称ozの最適化には完成銅厚=35 µm×ozの明示モデルが必要です。実測完成厚は自動で置換しません。')
    geometry = _geometry_check(project, design)
    # Full candidate fields already live in separate files. Budget the JSON
    # metadata too, rather than accepting a search that cannot be resumed.
    sizing_values = {p['path']:p['upper'] for p in variables if p['kind'] != 'catalog'}
    sizing = candidate_design(design, sizing_values)
    geometries = [geometry, build_geometry(project, sizing)]
    if any(p['path'] == 'pcb.connection' for p in variables):
        for connection in ('series','parallel'):
            geometries.append(build_geometry(project, candidate_design(sizing, {'pcb.connection':connection})))
    geometry_bytes = max(len(encoded(g)) for g in geometries)
    design_bytes = max(len(encoded(design)),len(encoded(sizing)))
    # Five retained cache geometries + five summary references (selected_final
    # duplicates the selected record); two extra geometry equivalents allow
    # native source-bridge metadata and modest numeric-string variation.
    expected_bytes = 12*geometry_bytes+(design_bytes*2+4096)*(opt['max_evaluations']+5)+1024**2
    if expected_bytes > MAX_CHECKPOINT_BYTES:
        raise ValueError('指定範囲・評価回数では再開データが16 MiB上限を超える見込みです。評価回数または探索範囲を小さくしてください（予算は自動変更しません）。')
    return dict(format=FORMAT, method=METHOD, design=design, variables=variables,
                max_evaluations=opt['max_evaluations'], max_seconds=opt['max_seconds'],
                objective='snr_terminal', refinement=dict(factor=REFINE_FACTOR, reserved_evaluations=2,
                    relative_tolerance=REFINE_TOLERANCE), step_relative_tolerance=STEP_TOLERANCE,
                fixed=['source_DC', 'magnets', 'B0', 'ROI', 'receiver', 'materials', 'coatings', 'coil.kind', 'litz'],
                geometry_summary=geometry['summary'],
                checkpoint_size_estimate_bytes=expected_bytes,
                assumptions=['PCB oz search uses finished copper thickness = 35 micrometres per oz',
                    'PCB layer spacing, base substrate thickness, via diameter and return bridge are fixed; every candidate is revalidated',
                    'Litz product, strand count, bundle diameter, twist and termination are fixed input assumptions',
                    'A local bounded search does not establish a global optimum',
                    'Mesh refinement checks discretization only; material and product uncertainty remains'])


def candidate_design(base, values):
    result = copy.deepcopy(base)
    for path, value in values.items():
        set_path(result, path, value)
    if 'pcb.nominal_oz' in values:
        result['pcb']['copper_thickness_m'] = result['pcb']['nominal_oz']*35e-6
    return normalize_design(result)


def fingerprint(project, design, runtime_manifest):
    if not isinstance(runtime_manifest, dict) or not runtime_manifest:
        raise ValueError('再開にはRF実装目録が必要です。')
    return digest(dict(project=project, design=normalize_design(design), runtime_manifest=runtime_manifest,
                       method=METHOD, refinement_factor=REFINE_FACTOR, step_tolerance=STEP_TOLERANCE))


def validate_resume(project, design, checkpoint, runtime_manifest):
    if not isinstance(checkpoint, dict) or checkpoint.get('format') != CHECKPOINT_FORMAT:
        raise ValueError('RF最適化の再開チェックポイント形式が不正です。')
    if checkpoint.get('digest') != digest({k:v for k,v in checkpoint.items() if k != 'digest'}):
        raise ValueError('RF最適化チェックポイントのハッシュが一致しません。')
    if checkpoint.get('fingerprint') != fingerprint(project, design, runtime_manifest):
        raise ValueError('入力・固定B0/ROI・受信条件・RF実装が再開時と一致しません。予算変更も認められません。')
    state = copy.deepcopy(checkpoint)
    budget = state.get('budget', {})
    spec = validate_optimization(project, design)
    if (budget.get('max_seconds') != spec['max_seconds'] or budget.get('max_evaluations') != spec['max_evaluations']
            or not isinstance(budget.get('evaluations'), int) or isinstance(budget.get('evaluations'), bool)
            or not 0 <= budget['evaluations'] <= spec['max_evaluations']
            or not isinstance(budget.get('elapsed_s'), (int, float)) or not math.isfinite(budget['elapsed_s'])
            or not 0 <= budget['elapsed_s']):
        raise ValueError('RF最適化の消費済み予算が不正です。')
    if state.get('summary', {}).get('status') == 'completed':
        raise ValueError('完了済みの探索を再開できません。')
    if not isinstance(state.get('cache'), dict) or not isinstance(state.get('history'), list):
        raise ValueError('RF最適化の候補履歴が不正です。')
    for key, item in state['cache'].items():
        expected = digest(dict(fingerprint=state['fingerprint'], design=item['design'],
                               refinement=item['phase'] if item['phase'].startswith('refine_') else None))
        if item.get('key') != key or key != expected:
            raise ValueError('RF最適化の候補キーが入力条件と一致しません。')
    return state


def accepted_metrics(report, design):
    """Acceptance cannot be replaced by a cached score or an accepted flag."""
    from .rf_device_results import validate
    validate({k:v for k,v in report.items() if not k.startswith('_')})
    if report['design'] != design:
        raise ValueError('候補条件とRF解析結果が一致しません。')
    nmr, circuit = report['nmr'], report['circuit']
    if (nmr.get('status') != 'estimated' or
            nmr.get('excitation', {}).get('quadrature_convergence', {}).get('converged') is not True):
        raise ValueError('NMRのROI積分が未収束なので候補を受理できません。')
    if circuit.get('interpolation', {}).get('verified') is not True:
        raise ValueError('回路の独立周波数補間検証が未収束なので候補を受理できません。')
    values = dict(snr_terminal=nmr.get('snr_terminal_ideal_t0'), q_internal=circuit.get('Qinternal'),
                  resistance_ohm=circuit.get('target', {}).get('internal_resistance_ohm'),
                  inductance_H=circuit.get('target', {}).get('inductance_H'),
                  terminal_signal_rms_V=nmr.get('signal', {}).get('terminal_rms_V'))
    if any(isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v) or v <= 0 for v in values.values()):
        raise ValueError('SNR・内部Q・RF抵抗は受理済みの正の有限値が必要です。')
    constraint = design['optimization']['constraints']['band_response_drop_db']
    if constraint is not None:
        response = circuit.get('response', {})
        frequencies = response.get('frequencies_hz', [])
        currents = response.get('internal_current_per_volt_A_V', [])
        f0 = circuit['target_frequency_hz']; half = design['receiver']['half_bandwidth_hz']
        # The pipeline's dense, verified in-range interpolant supplies a fixed
        # response constraint. Never extrapolate beyond solved samples.
        if len(frequencies) != len(currents) or len(frequencies) < 2 or not frequencies[0] <= f0-half < f0+half <= frequencies[-1]:
            raise ValueError('指定励起帯域の回路応答が掃引範囲外です。')
        import bisect
        def value_at(f):
            i = max(1, min(len(frequencies)-1, bisect.bisect_left(frequencies, f)))
            t = (f-frequencies[i-1])/(frequencies[i]-frequencies[i-1])
            return currents[i-1]*(1-t)+currents[i]*t
        center = value_at(f0)
        band = [value_at(f0-half), value_at(f0+half)] + [v for f, v in zip(frequencies, currents) if f0-half <= f <= f0+half]
        if min(band) <= 0 or 20*math.log10(center/min(band)) > constraint+1e-12:
            raise ValueError('指定した帯域内応答低下制約を満たしません。')
    return values


def refined_design(design, report):
    result = copy.deepcopy(design)
    controls = report['em'].get('mesh_controls', {})
    for key in ('maxh_m', 'conductor_maxh_m', 'body_maxh_m', 'observation_maxh_m'):
        value = controls.get(key)
        if not isinstance(value, (float, int)) or not math.isfinite(value) or value <= 0:
            raise ValueError('独立メッシュ再評価に必要な実際のメッシュ寸法がありません: '+key)
        result['numerics'][key] = value*REFINE_FACTOR
    result['numerics']['domain_padding_m'] = controls['domain_padding_m']
    return normalize_design(result)


def refinement_validation(baseline, best, baseline_fine, best_fine):
    result = dict(status='not_completed', refinement_factor=REFINE_FACTOR, relative_tolerance=REFINE_TOLERANCE,
                  rank_reversed=None, improvement_exceeds_discretization_uncertainty=False)
    if not all(x is not None and x.get('status') == 'accepted' for x in (baseline, best, baseline_fine, best_fine)):
        return result
    def changes(coarse, fine):
        return {k:abs(fine['metrics'][k]-v)/abs(v) for k,v in coarse['metrics'].items()}
    result['baseline_changes'] = changes(baseline, baseline_fine)
    result['best_changes'] = changes(best, best_fine)
    initial, chosen = baseline['snr'], best['snr']
    refined_initial, refined_best = baseline_fine['snr'], best_fine['snr']
    reversed_rank = refined_best < refined_initial*(1-1e-12)
    uncertainty = abs(refined_initial-initial)+abs(refined_best-chosen)
    improved = refined_best-refined_initial > uncertainty
    unchanged = baseline['design'] == best['design']
    converged = max([*result['baseline_changes'].values(), *result['best_changes'].values()]) <= REFINE_TOLERANCE
    result.update(rank_reversed=reversed_rank, improvement_exceeds_discretization_uncertainty=improved,
                  coarse_snr_improvement=chosen/initial-1, refined_snr_improvement=refined_best/refined_initial-1,
                  snr_discretization_uncertainty_absolute=uncertainty,
                  status='verified' if converged and not reversed_rank and (improved or unchanged) else 'numerical_accuracy_unverified',
                  note='独立した0.75倍メッシュで初期と最良を比較。領域寸法・材料精度・モデル誤差の保証ではありません。')
    return result


class OptimizationSession:
    """Deterministic, resumable search with a two-evaluation refinement reserve.

    ``evaluate(design, phase, index)`` returns an accepted sealed full report and
    may attach ``_candidate_directory`` for storage. ``persist(state,summary)``
    is called before/after every expensive evaluation. A crashed attempt stays
    charged against the budget; only a complete accepted result is cached.
    """
    def __init__(self, project, design, runtime_manifest, evaluate, *, checkpoint=None,
                 persist=None, cancel=None, clock=time.monotonic):
        self.project = copy.deepcopy(project)
        self.spec = validate_optimization(project, design)
        self.base = self.spec['design']
        self.evaluate = evaluate
        self.persist = persist or (lambda state, summary: None)
        self.cancel = cancel or (lambda: None)
        self.clock = clock; self.started = clock()
        if checkpoint is not None:
            self.state = validate_resume(project, design, checkpoint, runtime_manifest)
            for item in self.state['history']:
                if item['status'] == 'running':
                    item.update(status='interrupted', error='前回の未完了評価。予算を消費済みとして保持。')
        else:
            self.state = dict(format=CHECKPOINT_FORMAT, fingerprint=fingerprint(project, design, runtime_manifest),
                budget=dict(max_evaluations=self.spec['max_evaluations'], max_seconds=self.spec['max_seconds'],
                            evaluations=0, elapsed_s=0.), cache={}, history=[], baseline_key=None, best_key=None,
                refinement={}, search=dict(queue=[], steps={}, cycle_best=None, cycles=0, initialized=False),
                phase='search', termination_reason=None)
        self.consumed_seconds = self.state['budget']['elapsed_s']
        self.reports = {}

    def _time(self):
        return self.consumed_seconds+self.clock()-self.started

    def _check(self):
        self.cancel()
        if self._time() >= self.spec['max_seconds']:
            raise TimeoutError('RF最適化の時間予算に達しました。未完了の再評価は精度認定しません。')

    def _item(self, key):
        return self.state['cache'].get(key) if key else None

    def summary(self, status='running', error=None):
        baseline, best = (self._item(self.state[k]) for k in ('baseline_key', 'best_key'))
        fine = self.state['refinement']
        baseline_fine, best_fine = self._item(fine.get('baseline_key')), self._item(fine.get('best_key'))
        validation = refinement_validation(baseline, best, baseline_fine, best_fine)
        selected = best_fine if best_fine and best_fine.get('status') == 'accepted' else best
        value = dict(format=FORMAT, method=METHOD, objective='snr_terminal', status=status,
            termination_reason=self.state['termination_reason'], baseline=copy.deepcopy(baseline), best=copy.deepcopy(best),
            baseline_refined=copy.deepcopy(baseline_fine), best_refined=copy.deepcopy(best_fine), selected_final=copy.deepcopy(selected),
            history=copy.deepcopy(self.state['history']), validation=validation,
            validated_final=status == 'completed' and validation['status'] == 'verified',
            evaluations=self.state['budget']['evaluations'], max_evaluations=self.spec['max_evaluations'],
            elapsed_s=self._time(), max_seconds=self.spec['max_seconds'],
            search_evaluation_reserve=2, refinement=copy.deepcopy(fine),
            resume_available=status != 'completed' and self.state['budget']['evaluations'] < self.spec['max_evaluations'] and self._time() < self.spec['max_seconds'],
            assumptions=self.spec['assumptions'], error=error)
        value['digest'] = digest(value)
        return value

    def _save(self, status='running', error=None):
        self.state['budget']['elapsed_s'] = self._time()
        retained = {self.state.get('baseline_key'), self.state.get('best_key'),
                    *self.state.get('refinement', {}).values()}
        if self.state['history']:
            retained.add(self.state['history'][-1]['key'])
        for key, item in self.state['cache'].items():
            if key not in retained:
                item.pop('geometry', None)
        summary = self.summary(status, error)
        self.state['summary'] = summary
        self.state['initial_design'] = self.base
        self.state['digest'] = digest({k:v for k,v in self.state.items() if k != 'digest'})
        self.persist(copy.deepcopy(self.state), summary)
        return summary

    def _evaluate(self, design, phase):
        self._check()
        key = digest(dict(fingerprint=self.state['fingerprint'], design=design, refinement=phase if phase.startswith('refine_') else None))
        if key in self.state['cache']:
            return self.state['cache'][key]
        values = {p['path']:get_path(design, p['path']) for p in self.spec['variables']}
        row = dict(key=key, phase=phase, evaluation_index=None, status='running', parameters=values,
                   snr=None, Qinternal=None, R_ohm=None, elapsed_s=0.)
        self.state['history'].append(row)
        started = self.clock()
        try:
            geometry = _geometry_check(self.project, design)
            if self.state['budget']['evaluations'] >= self.spec['max_evaluations']:
                raise EvaluationBudgetExceeded('RF最適化の評価回数予算に達しました。')
            self.state['budget']['evaluations'] += 1
            row['evaluation_index'] = self.state['budget']['evaluations']
            self._save()
            report = self.evaluate(copy.deepcopy(design), phase, row['evaluation_index'])
            row['new_FEM_solves'] = report.get('new_FEM_solves', 0)
            metrics = accepted_metrics(report, design)
            row.update(status='accepted', snr=metrics['snr_terminal'], Qinternal=metrics['q_internal'], R_ohm=metrics['resistance_ohm'])
            item = dict(**row, metrics=metrics, design=copy.deepcopy(design), geometry=copy.deepcopy(report.get('geometry', geometry)),
                        report_id=report['id'], directory=report.get('_candidate_directory'),
                        mesh_controls=copy.deepcopy(report['em'].get('mesh_controls', {})))
            surface_steps = [b['surface_maxh_m'] for b in report['em'].get('body_models', []) if b.get('surface_maxh_m')]
            if surface_steps:
                # Automatic per-body caps can be smaller than the global
                # requested body h. Refinement must never coarsen these caps.
                item['mesh_controls']['body_maxh_m'] = min([item['mesh_controls']['body_maxh_m'], *surface_steps])
            self.reports[key] = report
        except (ValueError, CandidateEvaluationTimeout) as exc:
            row.update(status='rejected', error=str(exc),
                       rejection_reason='candidate_timeout' if isinstance(exc, CandidateEvaluationTimeout) else 'candidate_not_accepted')
            item = dict(**row, design=copy.deepcopy(design))
        finally:
            row['elapsed_s'] = self.clock()-started
        item['elapsed_s'] = row['elapsed_s']
        # Elapsed time is not a physical rejection. In particular, a resumed
        # baseline must be allowed to retry a timed-out native evaluation.
        if item.get('rejection_reason') != 'candidate_timeout':
            self.state['cache'][key] = item
        self._save()
        return item

    def _values(self, design):
        return {p['path']:get_path(design, p['path']) for p in self.spec['variables']}

    def _queue(self):
        best = self._item(self.state['best_key'])
        search = self.state['search']
        if not search['steps']:
            search['steps'] = {p['path']:(max(1, math.ceil((p['upper']-p['lower'])/4)) if p['kind']=='integer'
                                          else (p['upper']-p['lower'])/4)
                               for p in self.spec['variables'] if p['kind'] != 'catalog'}
        search['cycle_best'] = best['snr']
        search['cycles'] += 1
        values = self._values(best['design'])
        queue = []
        for p in self.spec['variables']:
            name = p['path']; current = values[name]
            trials = p['choices'] if p['kind']=='catalog' else [min(p['upper'],current+search['steps'][name]), max(p['lower'],current-search['steps'][name])]
            for trial in trials:
                if trial != current:
                    candidate = dict(values); candidate[name] = trial
                    if candidate not in queue:
                        queue.append(candidate)
        search['queue'] = queue

    def run(self):
        try:
            if self.state['baseline_key'] is None:
                initial = self._evaluate(self.base, 'baseline')
                if initial['status'] != 'accepted':
                    raise ValueError('初期設計を受理できません: '+initial.get('error', ''))
                self.state['baseline_key'] = self.state['best_key'] = initial['key']
                self._save()
            search = self.state['search']
            if self.state['phase'] == 'search':
                if not search['initialized']:
                    self._queue(); search['initialized'] = True
                while self.state['budget']['evaluations'] < self.spec['max_evaluations']-2:
                    self._check()
                    if not search['queue']:
                        best = self._item(self.state['best_key'])
                        if best['snr'] <= search['cycle_best']*(1+1e-12):
                            reduced = False
                            for p in self.spec['variables']:
                                if p['kind'] == 'catalog':
                                    continue
                                name=p['path']; step=search['steps'][name]
                                minimum=1 if p['kind']=='integer' else (p['upper']-p['lower'])*STEP_TOLERANCE
                                if step > minimum*(1+1e-12):
                                    search['steps'][name]=max(minimum, math.floor(step/2) if p['kind']=='integer' else step/2)
                                    reduced=True
                            if not reduced:
                                self.state['termination_reason']='local_pattern_complete'; break
                        self._queue()
                    values=search['queue'][0]
                    candidate=self._evaluate(candidate_design(self.base, values), 'search')
                    if candidate['status']=='accepted' and candidate['snr']>self._item(self.state['best_key'])['snr']*(1+1e-12):
                        self.state['best_key']=candidate['key']
                    search['queue'].pop(0)
                    self._save()
                self.state['termination_reason']=self.state['termination_reason'] or 'budget_exhausted'
                self.state['phase']='refinement'
                self._save()
            for which in ('baseline', 'best'):
                self._check()
                if self.state['refinement'].get(which+'_key'):
                    continue
                original=self._item(self.state[which+'_key'])
                design=refined_design(original['design'],dict(em=dict(mesh_controls=original['mesh_controls'])))
                fine=self._evaluate(design, 'refine_'+which)
                self.state['refinement'][which+'_key']=fine['key']
                self._save()
            self.state['phase']='finished'
            return self._save('completed')
        except (InterruptedError, TimeoutError) as exc:
            for row in self.state['history']:
                if row['status'] == 'running':
                    row.update(status='interrupted', error=str(exc))
            self.state['termination_reason']=('cancelled' if isinstance(exc, InterruptedError) else
                                               'budget_exhausted' if isinstance(exc, EvaluationBudgetExceeded) else 'time_budget')
            status = 'cancelled' if isinstance(exc, InterruptedError) else 'completed' if self.state['best_key'] else 'failed'
            return self._save(status, str(exc))
        except Exception as exc:
            self.state['termination_reason']='failed'
            self._save('failed', str(exc))
            raise
