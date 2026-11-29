import {RecipeDraft, numericInputDisplay, numericInputValue} from './array_state.js';

const DIMENSIONS = {
  width_mm: '支持面に沿う幅 [mm]',
  height_mm: '支持面からの高さ [mm]',
  depth_mm: '1個の奥行 Y [mm]'
};
const YOKE_DIMENSIONS = {
  support_margin_mm: '支持面の余裕・片側 [mm]',
  depth_margin_mm: '奥行の余裕・片端 [mm]',
  extra_thickness_mm: '最低残厚への追加 [mm]'
};
const ANGLES = {initial_deg: '初期角度 [deg]', min_deg: '最適化の下限 [deg]', max_deg: '最適化の上限 [deg]'};
const yokeSettings = recipe => ({
  mode: 'fixed', profile: 'straight', thickness_mode: 'auto', support_margin_mm: 0, depth_margin_mm: 0, extra_thickness_mm: 0,
  ...recipe?.yoke
});
const esc = value => String(value ?? '').replace(/[&<>"']/g, character => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
}[character]));
const fmt = value => Number.isFinite(value)
  ? value.toLocaleString('ja-JP', {maximumFractionDigits: 6}) : '—';
const point = values => Array.isArray(values) && values.length === 3
  ? values.map(fmt).join(' / ') : '—';
const message = value => typeof value === 'string' ? value
  : value?.message || value?.detail || JSON.stringify(value);

/** Parse input without quantizing a stored number merely because it was displayed. */
export function parseOuterDimension(raw, original, badInput = false) {
  if (badInput || !String(raw).trim()) throw Error('0 より大きい有限の寸法を入力してください。');
  const value = numericInputValue(raw, original);
  if (!Number.isFinite(value) || value <= 0) throw Error('0 より大きい有限の寸法を入力してください。');
  return value;
}

export function parseYokeMargin(raw, original, badInput = false) {
  if (badInput || !String(raw).trim()) throw Error('0 以上の有限の余裕寸法を入力してください。');
  const value = numericInputValue(raw, original);
  if (!Number.isFinite(value) || value < 0) throw Error('0 以上の有限の余裕寸法を入力してください。');
  return value;
}

export function outerAngleInputDisplay(value) {
  const formatted = numericInputDisplay(value);
  // Keep valid values near either open bound visibly inside (-90, 90).
  return Number.isFinite(value) && Math.abs(value) < 90 && Math.abs(Number(formatted)) >= 90 ? String(value) : formatted;
}

export function parseOuterAngle(raw, original, badInput = false) {
  if (badInput || !String(raw).trim()) throw Error('角度は −90 より大きく 90 未満の有限な値を入力してください。');
  const value = Number.isFinite(original) && Number(raw) === Number(outerAngleInputDisplay(original)) ? original : Number(raw);
  if (!Number.isFinite(value) || value <= -90 || value >= 90) throw Error('角度は −90 より大きく 90 未満の有限な値を入力してください。');
  return value;
}

export function outerDimensionProblems(recipe) {
  if (recipe?.schema_version !== 'outer-size/1.0' || !Array.isArray(recipe.groups) || !recipe.groups.length) {
    return ['編集できる外側磁石の寸法グループがありません。'];
  }
  const ids = new Set(), problems = [];
  if (recipe.anchor_mode != null && !['inner_bottom_edge', 'bottom_center'].includes(recipe.anchor_mode)) problems.push('外側磁石の回転軸が不正です。');
  for (const group of recipe.groups) {
    if (!group?.id || ids.has(group.id)) problems.push('外側磁石のグループ ID が不正です。');
    ids.add(group?.id);
    for (const key of Object.keys(DIMENSIONS)) {
      if (typeof group?.[key] !== 'number' || !Number.isFinite(group[key]) || group[key] <= 0) {
        problems.push(`${group?.id || '外側磁石'}: ${DIMENSIONS[key]}は 0 より大きい有限の値が必要です。`);
      }
    }
    if (group.angle != null) {
      const angle = group.angle;
      if (!['fixed', 'optimize'].includes(angle.mode)) problems.push(`${group.id}: 角度の最適化設定が不正です。`);
      for (const [key, label] of Object.entries(ANGLES)) {
        if (typeof angle[key] !== 'number' || !Number.isFinite(angle[key]) || angle[key] <= -90 || angle[key] >= 90) {
          problems.push(`${group.id}: ${label}は −90 より大きく 90 未満で指定してください。`);
        }
      }
      if (angle.min_deg > angle.max_deg) problems.push(`${group.id}: 最適化の下限を上限以下にしてください。`);
      if (angle.mode === 'optimize' && !(angle.min_deg < angle.max_deg && angle.min_deg <= angle.initial_deg && angle.initial_deg <= angle.max_deg)) {
        problems.push(`${group.id}: 最適化する場合は下限 < 上限とし、初期角度をその範囲内に設定してください。`);
      }
      if (angle.mode === 'optimize' && recipe.yoke?.mode !== 'follow') problems.push(`${group.id}: 外側角度を最適化する場合はヨーク追従を有効にしてください。`);
    }
  }
  if (recipe.yoke != null) {
    if (!['fixed', 'follow'].includes(recipe.yoke.mode)) problems.push('ヨークの追従モードが不正です。');
    for (const key of Object.keys(YOKE_DIMENSIONS)) {
      const value = recipe.yoke[key];
      if (typeof value !== 'number' || !Number.isFinite(value) || value < 0) {
        problems.push(`${YOKE_DIMENSIONS[key]}は 0 以上の有限の値が必要です。`);
      }
    }
    if (recipe.yoke.profile != null && !['straight', 'circular'].includes(recipe.yoke.profile)) problems.push('ヨーク外周形状が不正です。');
    if (recipe.yoke.profile === 'circular' && recipe.yoke.support_margin_mm !== 0) problems.push('円弧外周では支持面の余裕を 0 mm にしてください。');
    const thicknessMode = recipe.yoke.thickness_mode;
    if (thicknessMode != null && !['auto', 'specified'].includes(thicknessMode)) problems.push('ヨーク厚みの指定方法が不正です。');
    const hasThickness = Object.hasOwn(recipe.yoke, 'thickness_mm');
    if (hasThickness && thicknessMode == null) problems.push('ヨーク厚みの指定方法を選んでください。');
    if (thicknessMode === 'specified' && recipe.yoke.mode !== 'follow') problems.push('厚みを直接指定する場合はヨーク追従が必要です。');
    if (thicknessMode === 'specified' || hasThickness) {
      const thickness = recipe.yoke.thickness_mm;
      if (typeof thickness !== 'number' || !Number.isFinite(thickness) || thickness <= 0) problems.push('ヨーク厚みは 0 より大きい有限の値を指定してください。');
    }
  }
  return problems;
}

/** An uncommitted sizing recipe; the host owns the shared 3D view and toolbar. */
export class OuterEditor {
  constructor(container, hooks) {
    this.container = container;
    this.hooks = hooks;
    this.session = null;
    this.descriptors = [];
    this.summary = null;
    this.yokeSupport = null;
    this.draftResult = null;
    this.initialWarnings = [];
    this.invalidInputs = new Map();
    this.selectedGroup = null;
    this.error = '';
    this.loading = false;
    this.generation = 0;
    this.requestEpoch = 0;
    this.operationId = 0;
    container.addEventListener('input', event => this.onInput(event));
    container.addEventListener('change', event => this.onInput(event));
    container.addEventListener('click', event => {
      const button = event.target.closest?.('[data-outer-group]');
      if (button && container.contains(button)) this.selectGroup(button.dataset.outerGroup);
    });
  }

  get pending() { return Boolean(this.session?.pending || this.invalidInputs.size); }
  get canApply() {
    return Boolean(this.session?.canApply && !this.invalidInputs.size && !outerDimensionProblems(this.session.recipe).length);
  }
  get candidate() { return this.session?.preview?.result || null; }

  async load(project, {preserveSelection = false} = {}) {
    const preferred = preserveSelection ? this.selectedGroup : null;
    const generation = ++this.generation;
    this.requestEpoch++;
    this.operationId++;
    this.session = null;
    this.descriptors = [];
    this.summary = null;
    this.yokeSupport = null;
    this.draftResult = null;
    this.initialWarnings = [];
    this.invalidInputs.clear();
    this.selectedGroup = null;
    this.error = '';
    this.loading = true;
    this.render();
    this.updateStatus();
    try {
      const result = await this.hooks.api('/api/outer/initialize', {project});
      if (generation !== this.generation) return;
      if (result.status === 'unavailable') {
        this.error = result.reason || 'この形状では対称な寸法編集の対応を確認できません。';
        this.initialWarnings = result.warnings || [];
        return;
      }
      const problems = outerDimensionProblems(result.recipe);
      if (problems.length) throw Error(problems.join(' '));
      const descriptors = result.descriptors || [];
      if (result.recipe.groups.some(group => !descriptors.some(item => item.id === group.id))) {
        throw Error('外側磁石の寸法と対象部品の対応を読み込めません。');
      }
      this.session = new RecipeDraft(project, result.recipe);
      this.descriptors = descriptors;
      this.summary = result.summary || null;
      this.yokeSupport = result.yoke_support || null;
      this.initialWarnings = result.warnings || [];
      this.selectedGroup = descriptors.some(item => item.id === preferred) ? preferred : descriptors[0]?.id || null;
    } catch (error) {
      if (generation === this.generation) this.error = error.message;
    } finally {
      if (generation === this.generation) {
        this.loading = false;
        this.render();
        this.updateStatus();
      }
    }
  }

  updateStatus() {
    const dirty = Boolean(this.session?.dirty || this.invalidInputs.size);
    this.hooks.onStatus?.({
      pending: this.pending, dirty, canApply: this.canApply,
      available: Boolean(this.session), candidate: this.candidate,
      summary: this.candidate?.summary || this.summary,
      epoch: this.requestEpoch, recipe: this.session?.recipe,
      visualBlocked: Boolean(this.invalidInputs.size || (this.session && outerDimensionProblems(this.session.recipe).length)),
      counts: this.session ? {
        groups: this.descriptors.length,
        outer_magnets: new Set(this.descriptors.flatMap(item => item.body_ids || [])).size
      } : null,
      selectedGroup: this.selectedGroup,
      error: this.error, loading: this.loading
    });
  }

  invalidate() {
    const hadCandidate = Boolean(this.candidate);
    this.requestEpoch++;
    this.operationId++;
    this.draftResult = null;
    this.session.preview = null;
    if (hadCandidate) this.hooks.onCandidate?.(null);
    this.error = '';
  }

  /** Invalid input stays protected as a draft, but never enters an API payload. */
  setDimension(groupId, key, raw, {original, badInput = false} = {}) {
    const group = this.session?.recipe.groups.find(item => item.id === groupId);
    if (!group || !Object.hasOwn(DIMENSIONS, key)) return false;
    const inputKey = `${groupId}:${key}`;
    let value, error = '';
    try { value = parseOuterDimension(raw, original ?? group[key], badInput); }
    catch (failure) { error = failure.message; }
    const previous = this.invalidInputs.get(inputKey);
    if (error && previous?.raw === raw && previous.message === error) return false;
    if (!error && !previous && value === group[key]) return false;
    if (error) this.invalidInputs.set(inputKey, {raw, message: error});
    else this.invalidInputs.delete(inputKey);
    this.invalidate();
    this.session.change(() => { if (!error) group[key] = value; });
    this.renderYokeReadout();
    this.updateStatus();
    return true;
  }

  setYokeMode(mode) {
    if (!this.session || !['fixed', 'follow'].includes(mode)) return false;
    if (mode === 'follow' && this.yokeSupport?.available !== true) {
      throw Error(this.yokeSupport?.reason || 'このヨーク形状では追従編集を利用できません。');
    }
    if (mode === 'fixed' && this.session.recipe.groups.some(group => group.angle?.mode === 'optimize')) throw Error('外側角度を最適化する場合はヨーク追従が必要です。各角度を固定にすると追従をオフにできます。');
    if (mode === 'fixed' && yokeSettings(this.session.recipe).thickness_mode === 'specified') throw Error('厚みを直接指定する場合はヨーク追従が必要です。厚みを自動へ戻すと追従をオフにできます。');
    if (yokeSettings(this.session.recipe).mode === mode) return false;
    this.invalidate();
    this.session.change(recipe => { recipe.yoke = {...yokeSettings(recipe), mode}; });
    if (mode === 'fixed') {
      for (const key of Object.keys(YOKE_DIMENSIONS)) this.invalidInputs.delete(`yoke:${key}`);
    }
    this.render();
    this.updateStatus();
    return true;
  }

  setYokeProfile(profile) {
    if (!this.session || !['straight', 'circular'].includes(profile) || yokeSettings(this.session.recipe).mode !== 'follow') return false;
    const settings = yokeSettings(this.session.recipe);
    if (settings.profile === profile) return false;
    this.invalidate();
    this.session.change(recipe => {
      recipe.yoke = {...settings, profile};
      if (profile === 'circular') recipe.yoke.support_margin_mm = 0;
    });
    if (profile === 'circular') this.invalidInputs.delete('yoke:support_margin_mm');
    this.render();
    this.updateStatus();
    return true;
  }

  setThicknessMode(mode) {
    if (!this.session || !['auto', 'specified'].includes(mode)) return false;
    const settings = yokeSettings(this.session.recipe);
    if (settings.thickness_mode === mode) return false;
    if (mode === 'specified' && this.yokeSupport?.available !== true) throw Error(this.yokeSupport?.reason || 'このヨークは厚みの直接指定に対応していません。');
    const measured = this.candidate?.summary?.yoke || (this.draftResult?.token === this.session.token ? this.draftResult.result?.summary?.yoke : null);
    const thickness = settings.thickness_mm ?? measured?.thickness_mm ?? this.yokeSupport?.current_thickness_mm;
    this.invalidate();
    this.session.change(recipe => {
      recipe.yoke = {...settings, thickness_mode:mode};
      if (mode === 'specified') {
        recipe.yoke.mode = 'follow';
        if (Number.isFinite(thickness) && thickness > 0) recipe.yoke.thickness_mm = thickness;
      }
    });
    if (mode === 'specified' && !(Number.isFinite(thickness) && thickness > 0)) {
      this.invalidInputs.set('yoke:thickness_mm', {raw:'', message:'ヨーク厚みを入力してください。現在厚みの計測値はありません。'});
    } else this.invalidInputs.delete('yoke:thickness_mm');
    this.render();
    this.updateStatus();
    return true;
  }

  setThickness(raw, {original, badInput = false} = {}) {
    if (!this.session || yokeSettings(this.session.recipe).thickness_mode !== 'specified') return false;
    const settings = yokeSettings(this.session.recipe), inputKey = 'yoke:thickness_mm';
    let value, error = '';
    try { value = parseOuterDimension(raw, original ?? settings.thickness_mm, badInput); }
    catch { error = 'ヨーク厚みは 0 より大きい有限の値を入力してください。'; }
    const previous = this.invalidInputs.get(inputKey);
    if (error && previous?.raw === raw && previous.message === error) return false;
    if (!error && !previous && value === settings.thickness_mm) return false;
    if (error) this.invalidInputs.set(inputKey, {raw, message:error});
    else this.invalidInputs.delete(inputKey);
    this.invalidate();
    this.session.change(recipe => { if (!error) recipe.yoke = {...settings, thickness_mm:value}; });
    this.renderYokeReadout();
    this.updateStatus();
    return true;
  }

  setAngleMode(groupId, mode) {
    const group = this.session?.recipe.groups.find(item => item.id === groupId);
    if (!group?.angle || !['fixed', 'optimize'].includes(mode) || group.angle.mode === mode) return false;
    if (mode === 'fixed' && group.angle.min_deg > group.angle.max_deg) throw Error('探索範囲の下限を上限以下に修正してから固定へ切り替えてください。');
    if (mode === 'optimize' && yokeSettings(this.session.recipe).mode !== 'follow' && this.yokeSupport?.available !== true) throw Error(this.yokeSupport?.reason || '外側角度の最適化には、追従に対応したヨークが必要です。');
    this.invalidate();
    this.session.change(recipe => {
      group.angle.mode = mode;
      if (mode === 'optimize') recipe.yoke = {...yokeSettings(recipe), mode: 'follow'};
    });
    if (mode === 'fixed') {
      this.invalidInputs.delete(`${groupId}:angle:min_deg`);
      this.invalidInputs.delete(`${groupId}:angle:max_deg`);
    }
    this.render();
    this.updateStatus();
    return true;
  }

  setAngle(groupId, key, raw, {original, badInput = false} = {}) {
    const group = this.session?.recipe.groups.find(item => item.id === groupId);
    if (!group?.angle || !Object.hasOwn(ANGLES, key) || (key !== 'initial_deg' && group.angle.mode !== 'optimize')) return false;
    const inputKey = `${groupId}:angle:${key}`;
    let value, error = '';
    try { value = parseOuterAngle(raw, original ?? group.angle[key], badInput); }
    catch (failure) { error = failure.message; }
    const previous = this.invalidInputs.get(inputKey);
    if (error && previous?.raw === raw && previous.message === error) return false;
    if (!error && !previous && value === group.angle[key]) return false;
    if (error) this.invalidInputs.set(inputKey, {raw, message: error});
    else this.invalidInputs.delete(inputKey);
    this.invalidate();
    this.session.change(() => { if (!error) group.angle[key] = value; });
    this.renderYokeReadout();
    this.updateStatus();
    return true;
  }

  setYokeMargin(key, raw, {original, badInput = false} = {}) {
    if (!this.session || !Object.hasOwn(YOKE_DIMENSIONS, key) || yokeSettings(this.session.recipe).mode !== 'follow') return false;
    const settings = yokeSettings(this.session.recipe), inputKey = `yoke:${key}`;
    if (settings.profile === 'circular' && key === 'support_margin_mm') return false;
    let value, error = '';
    try { value = parseYokeMargin(raw, original ?? settings[key], badInput); }
    catch (failure) { error = failure.message; }
    const previous = this.invalidInputs.get(inputKey);
    if (error && previous?.raw === raw && previous.message === error) return false;
    if (!error && !previous && value === settings[key]) return false;
    if (error) this.invalidInputs.set(inputKey, {raw, message: error});
    else this.invalidInputs.delete(inputKey);
    this.invalidate();
    this.session.change(recipe => { if (!error) recipe.yoke = {...settings, [key]: value}; });
    this.renderYokeReadout();
    this.updateStatus();
    return true;
  }

  setDraftResult(result, epoch = this.requestEpoch) {
    if (!this.session || epoch !== this.requestEpoch || this.invalidInputs.size || outerDimensionProblems(this.session.recipe).length || result?.recipe?.schema_version !== 'outer-size/1.0') return false;
    this.draftResult = {token: this.session.token, result};
    this.renderYokeReadout();
    return true;
  }

  onInput(event) {
    const input = event.target;
    if (input.matches?.('select[data-yoke-thickness-mode]')) {
      try { this.setThicknessMode(input.value); }
      catch (error) { this.hooks.error?.(error.message); this.render(); }
      return;
    }
    if (input.matches?.('input[data-yoke-thickness]')) {
      this.setThickness(input.value, {original:Number(input.dataset.sourceNumber), badInput:Boolean(input.validity?.badInput)});
      if (this.invalidInputs.has('yoke:thickness_mm')) input.setAttribute('aria-invalid', 'true');
      else input.removeAttribute('aria-invalid');
      this.renderInputFeedback();
      return;
    }
    if (input.matches?.('select[data-yoke-profile]')) { this.setYokeProfile(input.value); return; }
    if (input.matches?.('select[data-angle-mode]')) {
      try { this.setAngleMode(input.dataset.groupId, input.value); }
      catch (error) { this.hooks.error?.(error.message); this.render(); }
      return;
    }
    if (input.matches?.('input[data-outer-angle]')) {
      this.setAngle(input.dataset.groupId, input.dataset.outerAngle, input.value, {
        original: Number(input.dataset.sourceNumber), badInput: Boolean(input.validity?.badInput)
      });
      if (this.invalidInputs.has(`${input.dataset.groupId}:angle:${input.dataset.outerAngle}`)) input.setAttribute('aria-invalid', 'true');
      else input.removeAttribute('aria-invalid');
      this.renderInputFeedback();
      return;
    }
    if (input.matches?.('input[data-yoke-follow]')) {
      try { this.setYokeMode(input.checked ? 'follow' : 'fixed'); }
      catch (error) { this.hooks.error?.(error.message); this.render(); }
      return;
    }
    if (input.matches?.('input[data-yoke-margin]')) {
      this.setYokeMargin(input.dataset.yokeMargin, input.value, {
        original: Number(input.dataset.sourceNumber), badInput: Boolean(input.validity?.badInput)
      });
      if (this.invalidInputs.has(`yoke:${input.dataset.yokeMargin}`)) input.setAttribute('aria-invalid', 'true');
      else input.removeAttribute('aria-invalid');
      this.renderInputFeedback();
      return;
    }
    if (!input.matches?.('input[data-outer-dimension]')) return;
    const original = Number(input.dataset.sourceNumber);
    this.setDimension(input.dataset.groupId, input.dataset.outerDimension, input.value, {
      original, badInput: Boolean(input.validity?.badInput)
    });
    const invalid = this.invalidInputs.has(`${input.dataset.groupId}:${input.dataset.outerDimension}`);
    if (invalid) input.setAttribute('aria-invalid', 'true');
    else input.removeAttribute('aria-invalid');
    this.renderInputFeedback();
  }

  selectGroup(id) {
    if (!this.descriptors.some(item => item.id === id)) return false;
    this.selectedGroup = id;
    this.render();
    this.container.scrollTop = 0;
    this.hooks.onSelection?.(id);
    return true;
  }

  focusBody(id) {
    const descriptor = this.descriptors.find(item => item.body_ids?.includes(id));
    return descriptor ? this.selectGroup(descriptor.id) : false;
  }

  async preview() {
    if (!this.session) return;
    if (this.invalidInputs.size) throw Error('入力途中または無効な値があります。磁石寸法・角度・ヨーク余裕の入力を確認してください。');
    const problems = outerDimensionProblems(this.session.recipe);
    if (problems.length) throw Error(problems.join(' '));
    const session = this.session, token = session.token, epoch = this.requestEpoch;
    const operation = ++this.operationId;
    const result = await this.hooks.api('/api/outer/preview', session.payload());
    if (this.session !== session || epoch !== this.requestEpoch || operation !== this.operationId || !session.acceptPreview(token, result)) {
      this.hooks.log?.('入力が更新されたため、古い外側磁石候補の応答を破棄しました。');
      return;
    }
    this.hooks.onCandidate?.(result);
    this.render();
    this.updateStatus();
    this.hooks.log?.(result.applicable
      ? '外側磁石の寸法候補が幾何検査に合格しました。3Dを確認して適用できます。'
      : '外側磁石の寸法候補に未適合または未確定の項目があります。診断を確認してください。');
    return result;
  }

  async apply() {
    if (!this.canApply) throw Error('最新の寸法候補を確認し、幾何検査に合格してから適用してください。');
    const session = this.session, token = session.token, epoch = this.requestEpoch;
    const operation = ++this.operationId;
    const result = await this.hooks.api('/api/outer/apply', session.payload());
    if (session !== this.session || epoch !== this.requestEpoch || operation !== this.operationId || token !== session.token || !this.canApply) {
      throw Error('入力が変更されたため適用しませんでした。外側寸法を再度確認してください。');
    }
    await this.hooks.onApply(result);
    return result;
  }

  discard() {
    this.requestEpoch++;
    this.operationId++;
    this.session?.discard();
    this.draftResult = null;
    this.invalidInputs.clear();
    this.error = '';
    this.hooks.onCandidate?.(null);
    this.render();
    this.updateStatus();
  }

  renderInputFeedback() {
    const output = this.container.querySelector?.('[data-outer-input-error]');
    if (!output) return;
    const errors = [...this.invalidInputs.values()];
    const problems = this.session ? outerDimensionProblems(this.session.recipe) : [];
    output.textContent = errors.length ? `未確定の入力 ${errors.length} 項目。${errors[0].message}` : problems.join(' ');
    output.hidden = !errors.length && !problems.length;
  }

  yokeReadout() {
    const draft = this.draftResult?.token === this.session?.token ? this.draftResult.result : null;
    const result = this.candidate || draft;
    const summary = result?.summary || (!this.session?.dirty && !this.invalidInputs.size ? this.summary : null);
    const measured = summary?.yoke;
    if (!measured) return '<p class="tiny muted">ヨークの実寸・残厚は、最新の候補を生成すると表示します。</p>';
    const origin = this.candidate
      ? this.candidate.applicable ? '確認済み候補・未適用' : '検査候補・未適合または未確定'
      : draft ? '入力案・未検査' : '読み込んだ形状';
    const endpointResidual = (measured.method || measured.remaining_method) === 'support_endpoint_to_base_plane';
    const circular = endpointResidual || ['circular', 'circular_supports_radius_equals_magnet_width'].includes(measured.profile);
    const fields = [
      ['width_mm', 'ヨーク全幅 X'], ['depth_mm', 'ヨーク全奥行 Y'],
      ['thickness_mm', '中央上面から基板下面までの厚み'],
      ['height_mm', 'ヨーク全高さ Z'], ['remaining_yoke_mm', endpointResidual ? '支持面の低い端から基板下面まで' : 'Z 方向の最小残厚'],
      ['required_remaining_mm', '要求する残厚'], ['range_remaining_yoke_mm', '角度範囲内の残厚下限']
    ].filter(([key]) => Number.isFinite(measured[key]) &&
      (key !== 'range_remaining_yoke_mm' || measured.angle_range_status === 'residual_only'));
    return `<div class="card-heading"><h3>ヨークの生成寸法</h3><span class="tag">${origin}</span></div>
      ${fields.length ? `<dl class="inspector-values">${fields.map(([key, label]) => `<div><dt>${label}</dt><dd>${fmt(measured[key])} mm</dd></div>`).join('')}</dl>` : '<p class="tiny muted">寸法の計測値がありません。</p>'}
      ${measured.profile ? `<p class="tiny muted">支持形状: ${circular ? '円弧外周の支持部・基板' : '直線側面の支持部・基板'}</p>` : ''}
      ${typeof measured.changed === 'boolean' ? `<p class="tiny muted">${measured.changed ? 'この候補でヨーク形状を変更します。' : 'ヨーク形状は読み込んだ条件と同じです。'}</p>` : ''}
      ${measured.warnings?.length ? `<details><summary>生成方法と残厚の扱い</summary>${[...new Set(measured.warnings.map(message))].map(text => `<p class="tiny warn-text">${esc(text)}</p>`).join('')}</details>` : ''}
      <p class="tiny muted">${endpointResidual ? '円弧の残厚は支持面の内側端と外側端の低い方から、基板下面までの Z 差です。円弧縁の局所的な最小厚みを表す値ではありません。' : '残厚は幾何の値です。'}接触・隙間・干渉は候補検査で確認します。</p>
      ${measured.angle_range_status === 'residual_only' ? '<p class="tiny warn-text">角度範囲で確認したのは残厚だけです。接触・干渉の全範囲での適合は未検証です。</p>' : ''}`;
  }

  renderYokeReadout() {
    const output = this.container.querySelector?.('[data-yoke-readout]');
    if (output) output.innerHTML = this.yokeReadout();
    const warnings = this.container.querySelector?.('[data-outer-warnings]');
    if (warnings) warnings.innerHTML = this.warningsMarkup();
  }

  warningsMarkup() {
    const follow = yokeSettings(this.session?.recipe).mode === 'follow';
    const circular = yokeSettings(this.session?.recipe).profile === 'circular';
    const yokeWarnings = new Set((this.candidate?.summary?.yoke?.warnings || []).map(message));
    const warnings = [...new Map([...this.initialWarnings, ...(this.candidate?.summary?.warnings || [])]
      .filter(item => !follow || !message(item).includes('ヨークは自動変更しません'))
      .filter(item => !circular || !/円弧外周.*直線側面/.test(message(item)))
      .filter(item => !yokeWarnings.has(message(item)))
      .map(item => [message(item), item])).values()];
    return warnings.map(item => `<p class="tiny warn-text">${esc(message(item))}</p>`).join('');
  }

  yokePanel() {
    const settings = yokeSettings(this.session.recipe);
    const follow = settings.mode === 'follow', available = this.yokeSupport?.available === true;
    const circular = settings.profile === 'circular';
    const innerAnchor = this.session.recipe.anchor_mode === 'inner_bottom_edge';
    const minimum = this.session.base.constraints?.minimum_yoke_mm;
    const specified = settings.thickness_mode === 'specified';
    const thickness = settings.thickness_mm ?? this.yokeSupport?.current_thickness_mm;
    return `<div class="array-card outer-yoke-card">
      <div class="card-heading"><h2>ヨークの支持形状</h2><span>全ての外側群に共通</span></div>
      <label class="check-row"><input type="checkbox" data-yoke-follow ${follow ? 'checked' : ''} ${!available && !follow ? 'disabled' : ''}>ヨークを外側磁石に追従</label>
      ${!available ? `<p class="tiny warn-text">${esc(this.yokeSupport?.reason || 'このヨーク形状では追従編集を利用できません。')}</p>` : ''}
      <div class="form-grid two"><label>ヨーク厚みの決め方<select data-yoke-thickness-mode aria-label="ヨーク厚みの決め方" ${!available && !specified ? 'disabled' : ''}><option value="auto" ${!specified ? 'selected' : ''}>自動：必要な残厚を確保</option><option value="specified" ${specified ? 'selected' : ''}>厚みを直接指定</option></select></label>
        <label>ヨーク厚み [mm]<input type="number" step="any" min="0" data-yoke-thickness data-source-number="${esc(thickness)}" value="${numericInputDisplay(thickness)}" aria-label="ヨーク厚み [mm]" ${!specified ? 'disabled' : ''}></label></div>
      <p class="tiny muted">厚みは中央上面から共通基板下面までの Z 方向距離です。${specified ? '指定値をそのまま使い、現在角度や探索範囲の残厚条件に不足する場合は候補を拒否します。厚みを自動で増やすことはありません。' : '追従を有効にすると、残厚条件を満たす厚みを自動で生成します。直接指定を選ぶと追従も有効になります。'}</p>
      ${follow ? `<div class="form-grid two"><label>ヨーク外周の形状<select data-yoke-profile aria-label="ヨーク外周の形状"><option value="straight" ${!circular ? 'selected' : ''}>直線側面</option><option value="circular" ${circular ? 'selected' : ''}>円弧外周（半径 = 磁石幅）</option></select></label>
        ${Object.entries(YOKE_DIMENSIONS).map(([key, originalLabel]) => {
          const label = key === 'support_margin_mm' && innerAnchor ? '支持外端の余裕 [mm]' : originalLabel;
          return `<label>${label}<input type="number" step="any" min="0" data-yoke-margin="${key}" data-source-number="${esc(settings[key])}" value="${numericInputDisplay(settings[key])}" aria-label="${label}" ${circular && key === 'support_margin_mm' ? 'disabled' : ''}></label>`;
        }).join('')}</div>
        <p class="tiny muted">${circular ? '円弧の半径は各磁石の幅と同じです。円弧を選ぶと支持面の余裕を 0 mm にし、その欄を固定します。' : innerAnchor ? '支持外端の余裕は外側へだけ追加します。内側稜線の回転軸位置は固定します。' : '支持面の余裕は各磁石の支持幅の両側へ追加します。'}奥行の余裕は各磁石の Y 方向の両端へ追加します。分割磁石の間のスリットを閉じる寸法は適用できません。</p>
        <p class="tiny muted">${Number.isFinite(minimum) ? `制約の最低残厚 ${fmt(minimum)} mm と追加厚の合計を残厚の要求値にします。` : '制約の最低残厚と追加厚の合計を残厚の要求値にします。'}既存の最低残厚制約は保持します。</p>
        <p class="tiny warn-text">${circular ? '内側底辺の稜線を中心にした円弧外周として支持部を生成します。' : '元の円弧外周は直線側面に変わります。'}支持部と基板を再構成するため、3D で形状を確認してください。</p>`
      : '<p class="tiny muted">追従オフ: 読み込んだヨーク形状を保持し、外側磁石の寸法・初期角度を変更します。</p>'}
      <div data-yoke-readout>${this.yokeReadout()}</div>
      <p class="tiny muted">変更するのは形状です。保存された磁場分布は再計算しません。</p>
    </div>`;
  }

  anglePanel(group) {
    if (!group.angle) return '<p class="tiny muted">この入力レシピには角度設定がありません。読み込んだ本体姿勢と磁化方向を保持します。</p>';
    const angle = group.angle, optimize = angle.mode === 'optimize';
    const inner = this.session.recipe.anchor_mode === 'inner_bottom_edge';
    return `<div class="array-card outer-angle-card">
      <div class="card-heading"><h2>初期角度と最適化</h2><span>左右は鏡映・前後は共有</span></div>
      <div class="form-grid two">
        <label>${ANGLES.initial_deg}<input type="number" step="any" min="-90" max="90" data-group-id="${esc(group.id)}" data-outer-angle="initial_deg" data-source-number="${esc(angle.initial_deg)}" value="${outerAngleInputDisplay(angle.initial_deg)}" aria-label="${ANGLES.initial_deg}"></label>
        <label>角度の扱い<select data-angle-mode data-group-id="${esc(group.id)}" aria-label="角度の扱い"><option value="fixed" ${!optimize ? 'selected' : ''}>初期角度で固定</option><option value="optimize" ${optimize ? 'selected' : ''}>指定範囲で最適化</option></select></label>
        ${['min_deg', 'max_deg'].map(key => `<label>${ANGLES[key]}<input type="number" step="any" min="-90" max="90" data-group-id="${esc(group.id)}" data-outer-angle="${key}" data-source-number="${esc(angle[key])}" value="${outerAngleInputDisplay(angle[key])}" aria-label="${ANGLES[key]}" ${!optimize ? 'disabled' : ''}></label>`).join('')}
      </div>
      <p class="formula-note">${inner ? '内側底辺の稜線' : '支持面の中心を通る軸'}を Y 方向の回転軸にします。負の角度で内側へ、正の角度で外側へ傾斜し、0°で直立します。XZ 断面では正の角度で底面の外側が下がり、左右は鏡映します。本体の回転に磁化 Br も追従します。</p>
      <p class="tiny muted">角度を変える場合はヨーク追従を有効にしてください。最適化を選ぶとヨーク追従も有効になります。</p>
      <p class="tiny muted">角度は −90° より大きく 90° 未満（両端を除く）。${optimize ? '初期角度を下限から上限の間に設定してください。負の角度だけの範囲や、0°をまたぐ範囲も指定できます。最適化の変数と範囲を条件へ保存します。' : '固定時の初期角度は探索範囲に拘束されません。保存された探索範囲は最適化へ切り替えたときに使います。'}ここでは最適化計算を開始しません。</p>
      ${optimize ? '<p class="tiny warn-text">接触・干渉の候補検査は初期角度の配置だけを対象とします。探索範囲全体での適合は未検証です。</p>' : ''}
    </div>`;
  }

  render() {
    if (!this.session) {
      this.container.innerHTML = `<div class="array-unavailable outer-unavailable">
        <span class="eyebrow">OUTER MAGNET DIMENSIONS</span>
        <h2>${this.loading ? '外側磁石の寸法を準備中' : '外側寸法の編集対象外'}</h2>
        <p>${this.loading ? '支持面と左右・前後の対応を確認しています。' : esc(this.error)}</p>
        ${this.initialWarnings.map(item => `<p class="tiny muted">${esc(message(item))}</p>`).join('')}
      </div>`;
      return;
    }
    const descriptor = this.descriptors.find(item => item.id === this.selectedGroup) || this.descriptors[0];
    const group = this.session.recipe.groups.find(item => item.id === descriptor.id);
    const bodies = new Map((this.session.base.bodies || []).map(body => [body.id, body]));
    const anchors = descriptor.anchors_mm || [];
    const innerAnchor = this.session.recipe.anchor_mode === 'inner_bottom_edge';
    const pivot = descriptor.pivot_mm || (!innerAnchor ? descriptor.anchor_mm : null);
    this.container.innerHTML = `<div class="array-intro outer-intro">
      <div><span class="eyebrow">OUTER MAGNET DIMENSIONS</span><h1>外側磁石の寸法・角度</h1>
      <p>3Dの外側磁石を選び、対称な部品をまとめて調整します。</p></div><span class="tag">mm</span>
      </div>
      <nav class="array-tabs outer-groups" aria-label="外側磁石の寸法グループ">
        ${this.descriptors.map(item => `<button type="button" data-outer-group="${esc(item.id)}" class="${item.id === descriptor.id ? 'active' : ''}" aria-pressed="${item.id === descriptor.id}">${esc(item.name || item.id)} <span>${item.body_ids?.length || 0} 個</span></button>`).join('')}
      </nav>
      <div class="array-content">
        <div class="array-card outer-dimensions-card">
          <div class="card-heading"><h2>${esc(descriptor.name || descriptor.id)}</h2><span>左右・前後を連動</span></div>
          <div class="form-grid two">
            ${Object.entries(DIMENSIONS).map(([key, label]) => `<label>${label}<input type="number" step="any" min="0" data-group-id="${esc(group.id)}" data-outer-dimension="${key}" data-source-number="${esc(group[key])}" value="${numericInputDisplay(group[key])}" aria-label="${esc(descriptor.name || descriptor.id)} ${label}"></label>`).join('')}
          </div>
          <p class="warn-text tiny" data-outer-input-error role="status" hidden></p>
          <p class="formula-note">${innerAnchor ? '内側底辺の稜線を基準に、幅は外側へ' : '支持面の中心を基準に、幅は左右へ'}、高さは支持面から外向きへ変更します。奥行は各部品の Y 中心から両側へ変更します。</p>
          <p class="tiny muted">奥行は磁石 1 個の長さです。前後に分かれた群では、各部品の Y 中心位置を保ちます。磁化の強度と材料は保持します。</p>
        </div>
        ${this.anglePanel(group)}
        ${this.yokePanel()}
        <div class="array-card outer-anchor-card">
          <div class="card-heading"><h2>回転軸の基準</h2><span>読み込み時の値</span></div>
          <dl class="inspector-grid"><dt>代表の回転軸点 X / Y / Z</dt><dd>${point(pivot)} mm</dd>
            <dt>読み込み時の傾き</dt><dd>${fmt(descriptor.tilt_deg)} deg</dd>
            <dt>寸法を共有する部品</dt><dd>${descriptor.body_ids?.length || 0} 個</dd></dl>
          <details><summary>対象部品と支持面中心を確認</summary>
            <ul class="outer-member-list">${(descriptor.body_ids || []).map(id => {
              const anchor = anchors.find(item => item.body_id === id);
              return `<li><strong>${esc(bodies.get(id)?.name || id)}</strong><span class="tiny muted">${esc(id)}${anchor ? ` · ${point(anchor.point_mm)} mm` : ''}</span></li>`;
            }).join('')}</ul>
          </details>
        </div>
        <p class="tiny muted">入力案は 3D で確認できます。隙間・支持面との接触を「候補を生成・確認」で検査し、合格した最新候補を適用します。</p>
        <div data-outer-warnings>${this.warningsMarkup()}</div>
      </div>`;
    this.container.querySelectorAll('input[data-outer-dimension]').forEach(input => {
      const invalid = this.invalidInputs.get(`${input.dataset.groupId}:${input.dataset.outerDimension}`);
      if (invalid) {
        input.value = invalid.raw;
        input.setAttribute('aria-invalid', 'true');
      }
    });
    this.container.querySelectorAll('input[data-yoke-margin]').forEach(input => {
      const invalid = this.invalidInputs.get(`yoke:${input.dataset.yokeMargin}`);
      if (invalid) {
        input.value = invalid.raw;
        input.setAttribute('aria-invalid', 'true');
      }
    });
    this.container.querySelectorAll('input[data-outer-angle]').forEach(input => {
      const invalid = this.invalidInputs.get(`${input.dataset.groupId}:angle:${input.dataset.outerAngle}`);
      if (invalid) {
        input.value = invalid.raw;
        input.setAttribute('aria-invalid', 'true');
      }
    });
    const thicknessInput = this.container.querySelector('input[data-yoke-thickness]');
    const invalidThickness = this.invalidInputs.get('yoke:thickness_mm');
    if (thicknessInput && invalidThickness) {
      thicknessInput.value = invalidThickness.raw;
      thicknessInput.setAttribute('aria-invalid', 'true');
    }
    this.renderInputFeedback();
  }
}
