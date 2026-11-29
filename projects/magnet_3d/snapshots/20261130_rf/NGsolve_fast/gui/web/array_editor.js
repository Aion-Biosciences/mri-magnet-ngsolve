import { RecipeDraft, copy, depthDimensions, unsegmentedDepth, recipeCounts, assignmentProblems, nextId, newAngle, changeAngleMode, removeSite, numericInputDisplay, numericInputValue } from './array_state.js';

const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = value => Number.isFinite(value) ? value.toLocaleString('ja-JP', { maximumFractionDigits: 5 }) : '—';
const option = (value, label, current) => `<option value="${esc(value)}" ${value === current ? 'selected' : ''}>${esc(label)}</option>`;
const num = (key, value, label, disabled = false) => `<label>${label}<input type="number" step="any" data-key="${key}" data-source-number="${esc(value)}" value="${numericInputDisplay(value)}" ${disabled ? 'disabled' : ''}></label>`;
const select = (key, value, options, label) => `<label>${label}<select data-key="${key}">${options.map(([v, l]) => option(v, l, value)).join('')}</select></label>`;
const check = (key, value, label) => `<label class="check-row"><input type="checkbox" data-key="${key}" ${value ? 'checked' : ''}>${label}</label>`;
const text = (key, value, label) => `<label>${label}<input data-key="${key}" value="${esc(value)}"></label>`;
const message = item => typeof item === 'string' ? item : item.message || item.detail || JSON.stringify(item);

export class ArrayEditor {
  constructor(container, hooks) {
    this.container = container;
    this.hooks = hooks;
    this.session = null;
    this.magnetPresets = [];
    this.summary = null;
    this.error = '';
    this.loading = false;
    this.generation = 0;
    this.requestEpoch = 0;
    this.mappingReview = new Map();
    this.mappingDraft = new Map();
    this.invalidInputs = new Map();
    this.selectedSite = null;
    this.selectedCell = null;
    this.section = 'grid';
    this.container.addEventListener('change', event => this.onChange(event));
    this.container.addEventListener('input', event => {
      if (event.target.matches('input[data-key]:not([type=checkbox])')) this.onChange(event, false);
    });
    this.container.addEventListener('click', event => this.onClick(event));
  }

  get pending() { return Boolean(this.session?.pending || this.mappingReview.size || this.mappingDraft.size || this.invalidInputs.size); }
  get canApply() { return Boolean(this.session?.canApply && !this.mappingReview.size && !this.mappingDraft.size && !this.invalidInputs.size); }
  get candidate() { return this.session?.preview?.result || null; }

  async load(project, {preserveSelection = false} = {}) {
    const preferredSite = preserveSelection ? this.selectedSite : null;
    this.requestEpoch++;
    const generation = ++this.generation;
    this.loading = true;
    this.error = '';
    this.session = null;
    this.summary = null;
    this.mappingReview.clear();
    this.mappingDraft.clear();
    this.invalidInputs.clear();
    this.render();
    this.updateStatus();
    try {
      const result = await this.hooks.api('/api/array/initialize', { project });
      if (generation !== this.generation) return;
      this.session = new RecipeDraft(project, result.recipe);
      this.magnetPresets = result.magnet_presets || [];
      this.summary = result.summary;
      this.initialWarnings = result.warnings || [];
      this.selectedSite = result.recipe.sites.some(s => s.id === preferredSite) ? preferredSite : result.recipe.sites.find(s => s.enabled)?.id || null;
      this.selectedCell = null;
    } catch (error) {
      if (generation !== this.generation) return;
      this.error = error.message;
    } finally {
      if (generation === this.generation) {
        this.loading = false;
        this.render();
        this.updateStatus();
      }
    }
  }

  change(update, render = true) {
    this.requestEpoch++;
    const hadCandidate = Boolean(this.candidate);
    this.session.change(update);
    if (hadCandidate) this.hooks.onCandidate(null);
    if (render) this.render();
    this.updateStatus();
  }

  updateStatus() {
    this.hooks.onStatus({
      pending: this.pending, dirty: Boolean(this.session?.dirty || this.mappingDraft.size || this.mappingReview.size || this.invalidInputs.size),
      canApply: this.canApply, available: Boolean(this.session),
      candidate: this.candidate, summary: this.summary,
      epoch: this.requestEpoch, recipe: this.session?.recipe,
      visualBlocked: Boolean(this.invalidInputs.size || this.mappingReview.size || this.mappingDraft.size),
      counts: this.session ? recipeCounts(this.session.recipe) : null,
      error: this.error, loading: this.loading
    });
  }

  async preview() {
    if (!this.session) return;
    if (this.invalidInputs.size) throw Error('入力途中または無効な数値があります。有限の数値を入力してください。');
    const problems = assignmentProblems(this.session.recipe);
    if (this.mappingReview.size || this.mappingDraft.size || problems.length) {
      this.section = 'sites';
      this.selectedSite = [...this.mappingReview.keys()][0] || [...this.mappingDraft.keys()][0] || problems[0]?.site;
      this.render();
      throw Error('奥行変更後の共有角を確認し、サイトの「割当を確定」を押してください。');
    }
    const session = this.session, token = session.token, epoch = this.requestEpoch;
    const result = await this.hooks.api('/api/array/preview', session.payload());
    if (this.session !== session || epoch !== this.requestEpoch || !session.acceptPreview(token, result)) {
      this.hooks.log('入力が更新されたため、古い候補の応答を破棄しました。');
      return;
    }
    this.hooks.onCandidate(result);
    this.render();
    this.updateStatus();
    this.hooks.log(result.applicable ? '候補の幾何検査が完了しました。3Dを確認して適用できます。' : '未適合または未確定の候補です。診断を確認して入力を見直してください。');
  }

  async apply() {
    if (!this.canApply) throw Error('最新の入力をプレビューし、必要な幾何検査に合格してから適用してください。');
    const session = this.session, token = session.token, epoch = this.requestEpoch;
    const result = await this.hooks.api('/api/array/apply', session.payload());
    if (session !== this.session || epoch !== this.requestEpoch || token !== session.token || !this.canApply) throw Error('入力が変更されたため適用しませんでした。再度プレビューしてください。');
    await this.hooks.onApply(result);
    return result;
  }

  discard() {
    this.requestEpoch++;
    this.session?.discard();
    this.mappingReview.clear();
    this.mappingDraft.clear();
    this.invalidInputs.clear();
    this.hooks.onCandidate(null);
    this.render();
    this.updateStatus();
  }

  focusSite(id) {
    if (!this.session?.recipe.sites.some(site => site.id === id)) return false;
    this.selectedSite = id;
    this.selectedCell = null;
    this.section = 'sites';
    this.render();
    this.container.scrollTop = 0;
    this.hooks.onSelection?.(id);
    return true;
  }

  focusCell(i, j) {
    const site = this.session?.recipe.sites.find(s => s.position_mode === 'grid' && s.i === i && s.j === j);
    if (site) return this.focusSite(site.id);
    this.selectedSite = null;
    this.selectedCell = {i, j};
    this.section = 'sites';
    this.render();
    this.container.scrollTop = 0;
    this.hooks.onSelection?.(null);
  }

  render() {
    const detailKey = element => `${element.closest('[data-scope]')?.dataset.scope || ''}:${element.closest('[data-scope]')?.dataset.id || ''}:${element.querySelector('summary')?.textContent}`;
    const detailStates = new Map([...this.container.querySelectorAll?.('details') || []].map(el => [detailKey(el),el.open]));
    if (!this.session) {
      this.container.innerHTML = `<div class="array-unavailable"><span class="eyebrow">INNER MAGNET ARRAY</span><h2>${this.loading ? '保存形状から入力レシピを準備中' : '配列レシピを準備できません'}</h2><p>${this.loading ? '形状・磁化・共有角を保持して読み込みます。' : esc(this.error)}</p><p class="muted">元の形状と保存結果は表示できます。既存部品は変更していません。</p></div>`;
      return;
    }
    const r = this.session.recipe;
    const tabs = [['grid', '01 基本格子・隙間'], ['types', '02 磁石型・奥行'], ['sites', '03 セル・角度割当'], ['angles', '04 共有角・磁化']];
    this.container.innerHTML = `<div class="array-intro"><div><span class="eyebrow">SYMMETRIC INNER ARRAY</span><h1>図を選んで、条件を調整</h1><p>3Dの磁石をクリックすると、対称な磁石をまとめて選択します。</p></div><span class="tag">mm / deg / T</span></div>
      <nav class="array-tabs" aria-label="配列編集の項目">${tabs.map(([id, label]) => `<button data-section="${id}" class="${this.section === id ? 'active' : ''}">${label}</button>`).join('')}</nav>
      <div class="array-content">${this.section === 'grid' ? this.gridPanel(r) : this.section === 'types' ? this.typesPanel(r) : this.section === 'sites' ? this.sitesPanel(r) : this.anglesPanel(r)}</div>`;
    this.container.querySelectorAll('input[data-key]').forEach(input => {
      const parent = input.closest('[data-scope]');
      const key = [parent?.dataset.scope, parent?.dataset.id, input.dataset.key].join(':');
      if (this.invalidInputs.has(key)) {
        input.value = this.invalidInputs.get(key);
        input.setAttribute('aria-invalid', 'true');
      }
    });
    this.container.querySelectorAll('details').forEach(el => {
      const key = detailKey(el);
      if (detailStates.has(key) && !(el.classList.contains('mapping-box') && (this.mappingReview.size || this.mappingDraft.size))) el.open = detailStates.get(key);
    });
  }

  gridPanel(r) {
    const g = r.grid, c = r.clearance;
    const candidate = this.candidate?.summary;
    const resolved = candidate || (!this.session.dirty ? this.summary : null);
    const worldCount = r.sites.filter(s => s.enabled && s.position_mode === 'world').length;
    return `<div class="array-card" data-scope="grid"><div class="card-heading"><h2>基本格子</h2><span>格子角度は中心配置だけに作用</span></div>
      <div class="form-grid four">${num('columns', g.columns, '右側の列数')}${num('rows', g.rows, '上下の段数')}${num('rotation_deg', g.rotation_deg, '格子回転 φ [deg]')}${num('shear_deg', g.shear_deg, 'せん断 γ [deg]')}</div>
      <div class="formula-note">c(i,j) = c₀ + R(φ) · [ i·pₓ + j·p𝓏·tan γ, j·p𝓏 ]　／　左側は x=0 で鏡映</div>
      <p class="tiny muted">列・段の変更では既存サイトを削除しません。新しいセルは空欄です。範囲外に残ったサイトは「セル・角度割当」で明示的に整理できます。</p></div>
      <div class="array-card" data-scope="grid"><div class="card-heading"><h2>ピッチと基準位置</h2><span>自動・手動を明示して保存</span></div>
      <div class="form-grid three">${select('pitch_mode', g.pitch_mode, [['manual', '手動：実ピッチを指定'], ['auto', '自動：必要隙間を満たす']], 'ピッチの決め方')}${num('pitch_x_mm', g.pitch_x_mm, '列ピッチ pₓ [mm]', g.pitch_mode === 'auto')}${num('pitch_z_mm', g.pitch_z_mm, '段高さ p𝓏 [mm]', g.pitch_mode === 'auto')}${num('pitch_ratio', g.pitch_ratio, '自動ピッチ比 pₓ / p𝓏', g.pitch_mode !== 'auto')}${select('anchor_mode', g.anchor_mode, [['manual', '手動：基準座標を固定'], ['auto', '自動：中央隙間と下端']], '基準位置の決め方')}${num('lower_z_mm', g.lower_z_mm, '自動配置の下端 Z [mm]', g.anchor_mode !== 'auto')}${num('origin_x_mm', g.origin_x_mm, '右側基準 X₀ [mm]', g.anchor_mode === 'auto')}${num('origin_z_mm', g.origin_z_mm, '右側基準 Z₀ [mm]', g.anchor_mode === 'auto')}</div>
      <div class="derived-strip"><span>1段のずれ <b>${fmt((resolved?.pitch_z_mm ?? (g.pitch_mode === 'manual' ? g.pitch_z_mm : NaN)) * Math.tan(g.shear_deg * Math.PI / 180))} mm</b></span><span>確認済み候補の実ピッチ <b>${resolved ? fmt(resolved.pitch_x_mm) + ' / ' + fmt(resolved.pitch_z_mm) + ' mm' : 'プレビューで決定'}</b></span></div>
      ${worldCount ? `<p class="${g.pitch_mode === 'auto' ? 'warn-text' : 'muted'} tiny">実座標の追加サイトが ${worldCount} 個あります。格子の変換には追従しません。自動ピッチを使う場合は手動へ戻すか、追加サイトを明示的に局所座標へ変更してください。</p>` : ''}
      <p class="tiny muted">自動ピッチは指定した比率で必要隙間を満たす候補を求めます。最小面積の保証ではありません。</p></div>
      <div class="array-card" data-scope="clearance"><div class="card-heading"><h2>隙間と確認範囲</h2><span>追加隙間は生成後も設計制約として保持</span></div><div class="form-grid three">${num('minimum_mm', c.minimum_mm, '最低非接触隙間 gₘᵢₙ [mm]')}${num('extra_xz_mm', c.extra_xz_mm, 'XZ配置の追加隙間 ΔXZ [mm]')}${num('extra_center_mm', c.extra_center_mm, '左右中央の追加余裕 ΔC [mm]')}</div>
      <div class="form-grid">${select('check_mode', c.check_mode, [['current', '現在角度：実形状CADで確認'], ['full_rotation', '全回転包絡：独立360°を確認']], '適用に必要な確認範囲')}</div>
      <p class="tiny muted">別サイト間 ${fmt(c.minimum_mm + c.extra_xz_mm)} mm ／ 左右間 ${fmt(c.minimum_mm + c.extra_xz_mm + c.extra_center_mm)} mm。奥行分割の追加隙間はプロファイルで指定します。</p>
      <p class="tiny ${c.minimum_mm === 0 ? 'warn-text' : 'muted'}">${c.minimum_mm === 0 ? '0 mm は接触を許します。非接触保証とは扱いません。' : '全回転包絡が重なる場合は「保証できない」であり、現在の実形状が干渉しているという意味ではありません。'} 外側磁石・ヨーク・ROIも検査対象です。</p></div>
      ${(this.initialWarnings || []).length ? `<details class="array-card"><summary>移行時の情報</summary>${this.initialWarnings.map(w => `<p class="tiny muted">${esc(message(w))}</p>`).join('')}</details>` : ''}`;
  }

  typesPanel(r) {
    const materials = this.session.base.materials || [];
    const available = (Array.isArray(materials) ? materials : Object.entries(materials).map(([id, value]) => ({ id, ...value }))).filter(m => m.kind === 'magnet');
    for (const preset of this.magnetPresets) {
      if (!available.some(m => m.id === preset.material.id)) available.push(preset.material);
    }
    return `<div class="card-heading outside"><h2>磁石の断面型</h2><button data-action="add-type">＋ 磁石型</button></div>
      ${this.magnetPresets.length ? `<div class="array-card"><h3>細い磁石のラインナップ</h3>${this.magnetPresets.map(preset => `<button data-action="add-preset-type" data-id="${esc(preset.id)}">＋ ${esc(preset.name)}</button><p class="tiny muted">${esc(preset.note)}</p>`).join('')}<p class="tiny muted">追加後、「セル・角度割当」の磁石型で選択してください。</p></div>` : ''}
      ${r.types.map(t => `<div class="array-card" data-scope="types" data-id="${esc(t.id)}"><div class="card-heading"><span class="tag">${esc(t.id)}</span><button data-action="remove-type" data-id="${esc(t.id)}" class="text-button danger-text">型を削除</button></div><div class="form-grid three">${text('name', t.name, '表示名')}${select('kind', t.kind, [['rectangle', '角柱（矩形断面）'], ['circle', '円柱（円断面）']], '断面')}${select('material_id', t.material_id, [...new Set([t.material_id, ...available.map(m => m.id)])].map(id => [id, available.find(m => m.id === id)?.name || id]), '磁石材料')}${t.kind === 'rectangle' ? num('width_mm', t.width_mm, '断面幅 [mm]') + num('height_mm', t.height_mm, '断面高さ [mm]') : num('radius_mm', t.radius_mm, '半径 [mm]')}${num('Br_T', t.Br_T, '残留磁束密度 |Br| [T]')}${num('mu_r', t.mu_r, '比透磁率 μr')}</div><p class="tiny muted">${t.Br_T === 0 ? '磁化なし。強度を変更する場合は共有角・磁化方向を確認してください。 ' : ''}材料名の選択だけで Br・μr は変更しません。形状姿勢と磁化方向は共有角で設定します。</p></div>`).join('')}
      <div class="card-heading outside"><h2>奥行分割プロファイル</h2><div class="button-row"><button data-action="add-single-depth">＋ 1本（分割なし）</button><button data-action="add-depth">＋ プロファイル</button></div></div>
      ${r.depth_profiles.map(p => this.depthCard(p, r.clearance.minimum_mm)).join('')}`;
  }

  depthCard(p, minimum) {
    const d = depthDimensions(p, minimum);
    const scale = d.valid ? 610 / d.span : 1;
    return `<div class="array-card" data-scope="depth_profiles" data-id="${esc(p.id)}"><div class="card-heading"><span class="tag">${esc(p.id)}${p.count === 1 ? ' · 1本（分割なし）' : ''}</span><button data-action="remove-depth" data-id="${esc(p.id)}" class="text-button danger-text">プロファイルを削除</button></div><div class="form-grid three">${text('name', p.name, '表示名')}${select('mode', p.mode, [['span', '全奥行を固定'], ['length', '1片長さを固定']], '長さの指定方法')}<label>前後を合わせた総分割数 n（1＝分割なし）<input type="number" min="1" max="200" step="1" data-key="count" data-source-number="${esc(p.count)}" value="${numericInputDisplay(p.count)}"></label>${num('span_mm', p.mode === 'span' ? p.span_mm : d.valid ? d.span : p.span_mm, '隙間を含む全奥行 D [mm]', p.mode !== 'span')}${num('segment_length_mm', p.mode === 'length' ? p.segment_length_mm : d.valid ? d.length : p.segment_length_mm, '1片の長さ ℓ [mm]', p.mode !== 'length')}${num('extra_gap_mm', p.extra_gap_mm, '奥行の追加隙間 ΔY [mm]', p.count === 1)}</div>
      <p class="${d.valid ? 'muted' : 'warn-text'} tiny">${d.valid ? p.count === 1 ? `分割なし · 長さ ${fmt(d.length)} mmの一本をY＝0中心に配置します。中央に切れ目・隙間は入りません。左右に各1本、角度の割当は1個です。` : `実隙間 ${fmt(d.gap)} mm · ${p.mode === 'span' ? '隙間を増やすと各片が短くなります。' : '隙間を増やすと全奥行が伸びます。'} 前後の対応片は同じ角度を共有します。` : '分割数は1〜200の整数、各片の長さは正数が必要です。'}</p>
      ${d.valid ? `<svg class="depth-diagram" viewBox="0 0 650 82" role="img" aria-label="${esc(p.name)}の奥行分割図"><line x1="325" x2="325" y1="8" y2="66" stroke="#f49a39" stroke-dasharray="3 3"/>${d.centers.map((y, k) => `<rect x="${20 + (y - d.length / 2 + d.span / 2) * scale}" y="24" width="${d.length * scale}" height="24" rx="2" fill="#5fc8c044" stroke="#5fc8c0"/><text x="${20 + (y + d.span / 2) * scale}" y="40" text-anchor="middle" fill="#cce9e7" font-size="10">${Math.floor(Math.abs(k - (d.count - 1) / 2)) + 1}</text>`).join('')}<text x="20" y="74" fill="#9baabc" font-size="11">−${fmt(d.span / 2)} mm</text><text x="325" y="74" text-anchor="middle" fill="#e9b273" font-size="11">Y = 0</text><text x="630" y="74" text-anchor="end" fill="#9baabc" font-size="11">+${fmt(d.span / 2)} mm</text></svg>` : ''}
      <p class="tiny muted">片内の数字は中心から外側への共有角スロットです。分割数変更後は、各サイトで角度の割当を確認してください。</p></div>`;
  }

  siteSelect(site, key, items) {
    return `<select data-key="${key}" aria-label="${esc(site.name)} ${key}">${items.map(item => option(item.id, (item.name || item.id) + (key === 'depth_id' ? ` / ${item.count === 1 ? '1本（分割なし）' : item.count + '分割'}` : ''), site[key])).join('')}</select>`;
  }

  sitesPanel(r) {
    const columns = Number.isInteger(r.grid.columns) ? Math.max(0, Math.min(100, r.grid.columns)) : 0;
    const rows = Number.isInteger(r.grid.rows) ? Math.max(0, Math.min(100, r.grid.rows)) : 0;
    const cells = [];
    for (let j = rows - 1; j >= 0; j--) {
      for (let i = 0; i < columns; i++) {
        const site = r.sites.find(s => s.position_mode === 'grid' && s.i === i && s.j === j);
        cells.push(site ? `<button data-select-site="${esc(site.id)}" class="cell ${site.enabled ? 'enabled' : ''} ${site.id === this.selectedSite ? 'selected' : ''}"><small>${i + 1}列 / ${j + 1}段</small><b>${esc(site.name)}</b><span>${site.enabled ? esc(r.types.find(t => t.id === site.type_id)?.name || site.type_id) : '無効'}</span></button>` : `<button class="cell vacant" data-action="add-cell" data-i="${i}" data-j="${j}"><small>${i + 1}列 / ${j + 1}段</small><b>＋ 配置する</b><span>空セル</span></button>`);
      }
    }
    const extras = r.sites.filter(s => s.position_mode !== 'grid');
    const outside = r.sites.filter(s => s.position_mode === 'grid' && (s.i < 0 || s.j < 0 || s.i >= columns || s.j >= rows));
    const selected = r.sites.find(s => s.id === this.selectedSite);
    return `${selected ? this.siteCard(selected, r) + this.selectedParameters(selected, r) : this.selectedCell ? `<div class="array-card selected-site-card"><h2>空セル · ${this.selectedCell.i + 1}列 / ${this.selectedCell.j + 1}段</h2><p>このセルに磁石を配置すると左右・前後の対応片も生成します。</p><button data-action="add-cell" data-i="${this.selectedCell.i}" data-j="${this.selectedCell.j}" class="primary">このセルに配置</button></div>` : '<div class="array-card muted">3Dの磁石または格子を選択してください。</div>'}<details class="array-card" open><summary>右側の断面セル · 上が +Z</summary><p class="tiny muted">セル対応表です。回転・せん断後の位置は左の3Dで確認します。</p><div class="cell-grid" style="grid-template-columns:repeat(${Math.max(1, columns)},minmax(90px,1fr))">${cells.join('')}</div>${outside.length ? `<p class="warn-text tiny">格子範囲外にも既存サイトがあります。有効な範囲外サイトは検査エラーになります。無効化・削除または格子範囲の修正が必要です。</p>${outside.map(s => `<button data-select-site="${esc(s.id)}">${esc(s.name)} [${s.i}, ${s.j}]</button>`).join(' ')}` : ''}</details>
      <div class="array-card"><div class="card-heading"><h2>追加サイト / 位置の例外</h2><button data-action="add-site">＋ 追加サイト</button></div><div class="extra-sites">${extras.length ? extras.map(s => `<button data-select-site="${esc(s.id)}" class="site-chip ${s.id === this.selectedSite ? 'selected' : ''}"><b>${esc(s.name)}</b><span>${s.enabled ? '有効' : '無効'} · ${s.position_mode === 'world' ? '実座標 / 格子に追従しない' : '局所座標 / 格子に追従'}</span></button>`).join('') : '<p class="muted tiny">追加サイトはありません。</p>'}</div></div>
      `;
  }

  selectedParameters(site, r) {
    const ids = new Set([site.type_id, ...(site.type_id_by_depth_group || [])]);
    const typeCards = r.types.filter(t => ids.has(t.id)).map(t => {
      const refs = r.sites.filter(s => s.enabled && (s.type_id === t.id || s.type_id_by_depth_group?.includes(t.id)));
      return `<details open class="array-card quick-parameter" data-scope="types" data-id="${esc(t.id)}"><summary>断面・磁石強度 · ${esc(t.name)}</summary><p class="tiny warn-text">共有設定：${refs.length}サイトに反映（${refs.map(s => esc(s.name)).join('、')}）</p><div class="form-grid two">${t.kind === 'rectangle' ? num('width_mm', t.width_mm, '断面幅 [mm]') + num('height_mm', t.height_mm, '断面高さ [mm]') : num('radius_mm', t.radius_mm, '半径 [mm]')}${num('Br_T', t.Br_T, '|Br| [T]')}${num('mu_r', t.mu_r, '比透磁率 μr')}</div></details>`;
    }).join('');
    const p = r.depth_profiles.find(p => p.id === site.depth_id);
    const depthRefs = r.sites.filter(s => s.enabled && s.depth_id === site.depth_id);
    const groups = r.angle_groups.filter(g => site.angle_group_ids?.includes(g.id));
    const singleAction = p && p.count !== 1 ? `<div class="array-card"><button class="wide secondary" data-action="single-site-depth" data-id="${esc(site.id)}">全奥行を保って1本化</button><p class="tiny muted">このサイト専用の分割なしプロファイルを作成します。左右に各1本を配置し、他サイトの分割数は保持します。続けて一本全体に使う角度・磁石型を確認してください。</p></div>` : '';
    return `<div class="site-quick-controls">${singleAction}<div class="button-row"><button data-action="local-type" data-id="${esc(site.id)}">型をこのサイト専用に複製</button><button data-action="local-depth" data-id="${esc(site.id)}">奥行をこのサイト専用に複製</button></div>${typeCards}${p ? `<details class="array-card quick-depth"><summary>奥行分割 · ${esc(p.name)}</summary><p class="tiny warn-text">共有設定：${depthRefs.length}サイトに反映（${depthRefs.map(s => esc(s.name)).join('、')}）</p>${this.depthCard(p, r.clearance.minimum_mm)}</details>` : ''}<div class="quick-angles"><h2>選択サイトの共有角・磁化</h2>${groups.map(g => `<details open class="array-card" data-scope="angle_groups" data-id="${esc(g.id)}"><summary>${esc(g.name)}</summary><p class="tiny warn-text">${r.sites.filter(s => s.enabled && s.angle_group_ids?.includes(g.id)).length}サイトで共有 · 前後の対応片と左右に反映</p><div class="form-grid two">${num('value_deg', g.value_deg, '共有角 [deg]')}${select('mode', g.mode, [['coupled','本体と磁化'],['magnetization','磁化のみ'],['fixed','固定']], '回転対象')}</div></details>`).join('')}</div></div>`;
  }

  siteCard(site, r) {
    const profile = r.depth_profiles.find(p => p.id === site.depth_id);
    const d = profile ? depthDimensions(profile, r.clearance.minimum_mm) : null;
    const previous = this.mappingReview.get(site.id);
    const mismatch = !d || (site.angle_group_ids || []).length !== d.slots;
    const assigned = this.mappingDraft.get(site.id) || site.angle_group_ids || [];
    const variants = site.type_id_by_depth_group;
    const variantPanel = variants ? `<div class="mapping-box"><div class="card-heading"><h3>奥行群ごとの磁石型</h3><button data-action="unify-site-types" data-id="${esc(site.id)}">共通型へ統一</button></div><p class="tiny warn-text">共通型を変更しても、下の奥行別の型を保持します。統一操作はすべての奥行群を現在の共通型へ変更します。</p><div class="mapping-grid">${d?.valid ? d.groupDistances.map((distance, index) => `<label>|Y| ${fmt(distance)} mm<select data-type-mapping="${index}"><option value="">磁石型を選択</option>${r.types.map(type => option(type.id, type.name, variants[index])).join('')}</select></label>`).join('') : ''}</div></div>` : `<button class="wide secondary" data-action="separate-site-types" data-id="${esc(site.id)}">詳細：奥行群ごとに磁石型を指定</button>`;
    return `<div class="array-card selected-site-card" data-scope="sites" data-id="${esc(site.id)}"><div class="card-heading"><h2>${esc(site.name)} の条件</h2><button data-action="remove-site" data-id="${esc(site.id)}" class="text-button danger-text">サイトを削除</button></div><span class="tiny muted">${site.position_mode === 'grid' ? `${site.i + 1}列 / ${site.j + 1}段` : '追加サイト'} · 左右 × ${profile?.count || '—'}奥行片</span>${check('enabled', site.enabled, 'このサイトを配置する')}<div class="form-grid two"><label>磁石型${this.siteSelect(site, 'type_id', r.types)}</label><label>奥行プロファイル${this.siteSelect(site, 'depth_id', r.depth_profiles)}</label></div>
      <details class="site-position"><summary>位置・座標・表示名</summary><div class="form-grid two">${text('name', site.name, '表示名')}${select('position_mode', site.position_mode, [['grid', '基本格子 (i, j)'], ['world', '実座標 XZ：格子に追従しない'], ['local', '局所 XZ：変換前 / 格子に追従']], '座標の基準')}${site.position_mode === 'grid' ? num('i', site.i, '列インデックス i（0始まり）') + num('j', site.j, '段インデックス j（0始まり）') : num('x_mm', site.x_mm, site.position_mode === 'world' ? '右側実座標 X [mm]' : '変換前の局所 X [mm]') + num('z_mm', site.z_mm, site.position_mode === 'world' ? '実座標 Z [mm]' : '変換前の局所 Z [mm]')}</div><p class="tiny muted">座標基準の変更は数値をそのまま新しい基準で解釈します。自動座標変換や格子への吸着は行いません。</p></details>
      <details class="mapping-box" ${previous || mismatch || this.mappingDraft.has(site.id) ? 'open' : ''}><summary>前後で共有する角度の割当 · 中心から外側</summary>${variantPanel}
      ${previous ? `<p class="warn-text tiny">分割条件が変わりました。旧 |Y| = ${previous.map(fmt).join(', ')} mm。下の新しい位置と角度を確認して割当を確定してください。</p>` : ''}
      ${profile?.count === 1 ? '<p class="tiny muted">1本全体で使う共有角を1個選びます。奥行別の磁石型がある場合は、一本に使う型も選択してください。複数の角度や磁化強度の平均は取りません。</p>' : ''}
      ${mismatch ? '<p class="warn-text tiny">必要な共有角の個数と現在の割当が一致しません。各スロットを選択してください。</p>' : ''}
      <div class="mapping-grid">${d?.valid ? d.groupDistances.map((distance, index) => `<label>スロット ${index + 1} · |Y| ${fmt(distance)} mm<select data-mapping="${index}"><option value="">共有角を選択</option>${r.angle_groups.map(group => option(group.id, `${group.name} (${fmt(group.value_deg)}°)`, assigned[index])).join('')}</select></label>`).join('') : '<p class="warn-text">奥行プロファイルを修正してください。</p>'}</div>
      <div class="button-row"><button data-action="new-site-angle" data-id="${esc(site.id)}">＋ このサイト用の共有角</button><button data-action="confirm-mapping" data-id="${esc(site.id)}" class="${previous || mismatch ? 'primary' : ''}">割当を確定</button></div><p class="tiny muted">同じ共有角を複数のスロット・サイトへ割り当てると追加共有になります。使われない共有角は磁石を生成しません。</p></details></div>`;
  }

  anglesPanel(r) {
    return `<div class="card-heading outside"><h2>共有角と磁化の変換</h2><button data-action="add-angle">＋ 共有角</button></div><p class="tiny muted">格子の回転・せん断とは独立です。左右は形状を鏡映し、Br は (Brₓ, 0, −Br𝓏) へ変換します。前後ペアは同じ Br です。</p>
      ${r.angle_groups.map(group => {
        const refs = r.sites.filter(site => site.angle_group_ids?.includes(group.id));
        return `<details class="array-card angle-card" data-scope="angle_groups" data-id="${esc(group.id)}"><summary><b>${esc(group.name)}</b><span>${fmt(group.value_deg)}° · ${group.fixed || group.mode === 'fixed' ? '固定' : '可変'} · ${refs.length}サイト</span></summary><div class="form-grid three">${text('name', group.name, '表示名')}${num('value_deg', group.value_deg, '共有変数の角度 [deg]')}${select('mode', group.mode, [['coupled', '本体と磁化を一体回転'], ['magnetization', '磁化方向のみ回転'], ['fixed', '回転を固定']], '回転対象')}${num('min_deg', group.min_deg, '角度下限 [deg]')}${num('max_deg', group.max_deg, '角度上限 [deg]')}${check('fixed', group.fixed, '最適化変数として固定')}</div><details class="angle-transform"><summary>右側の角度変換（符号・基準角）</summary><p class="tiny muted">実角 = 符号 × 共有変数 + 基準角。既存ケースの変換を保持します。磁化のみモードでは本体姿勢が角度変数に追従しない設定を使います。</p><div class="form-grid two">${select('right_shape_sign', group.right_shape_sign, [[-1, '−1'], [0, '0'], [1, '+1']], '本体姿勢の符号')}${num('right_shape_offset_deg', group.right_shape_offset_deg, '本体の基準角 [deg]')}${select('right_magnetization_sign', group.right_magnetization_sign, [[-1, '−1'], [0, '0'], [1, '+1']], '磁化方向の符号')}${num('right_magnetization_offset_deg', group.right_magnetization_offset_deg, '磁化の基準角 [deg]')}</div></details><p class="tiny muted">参照サイト: ${refs.map(s => esc(s.name)).join('、') || '未使用'}</p><button class="text-button danger-text" data-action="remove-angle" data-id="${esc(group.id)}">共有角を削除</button></details>`;
      }).join('')}`;
  }

  onChange(event, render = true) {
    const input = event.target;
    if (input.dataset.typeMapping !== undefined) {
      const parent = input.closest('[data-scope]');
      const values = [...parent.querySelectorAll('[data-type-mapping]')].map(element => element.value);
      this.change(recipe => { recipe.sites.find(site => site.id === parent.dataset.id).type_id_by_depth_group = values; });
      return;
    }
    if (input.dataset.mapping !== undefined) {
      this.requestEpoch++;
      const parent = input.closest('[data-scope]');
      this.mappingDraft.set(parent.dataset.id, [...parent.querySelectorAll('[data-mapping]')].map(element => element.value));
      if (this.candidate) { this.session.preview = null; this.hooks.onCandidate(null); }
      this.updateStatus();
      return;
    }
    if (!input.dataset.key || !this.session) return;
    const parent = input.closest('[data-scope]');
    if (!parent) return;
    const { scope, id } = parent.dataset, key = input.dataset.key;
    const inputId = [scope, id, key].join(':');
    const numeric = input.type === 'number' || key.endsWith('_sign');
    const sourceNumber = Number(input.dataset.sourceNumber);
    const value = input.type === 'checkbox' ? input.checked
      : numeric && Number.isFinite(sourceNumber) ? numericInputValue(input.value, sourceNumber)
      : numeric ? Number(input.value) : input.value;
    if (numeric && (input.value.trim() === '' || !Number.isFinite(value))) {
      this.requestEpoch++;
      this.invalidInputs.set(inputId, input.value);
      input.setAttribute('aria-invalid', 'true');
      if (this.candidate) { this.session.preview = null; this.hooks.onCandidate(null); }
      if (render) this.hooks.error('有限の数値を入力してください。');
      this.updateStatus();
      return;
    }
    this.invalidInputs.delete(inputId);
    input.removeAttribute('aria-invalid');
    const r = this.session.recipe;
    const existing = id ? r[scope].find(item => item.id === id) : r[scope];
    const opened = [...this.container.querySelectorAll('details[open]')].map(el => el.dataset.id).filter(Boolean);
    if (existing[key] === value) {
      if (render) {
        this.render();
        this.container.querySelectorAll('details[data-id]').forEach(el => { if (opened.includes(el.dataset.id)) el.open = true; });
      }
      this.updateStatus();
      return;
    }
    if (scope === 'depth_profiles' && key === 'count') {
      const profile = r.depth_profiles.find(p => p.id === id);
      if (profile.count !== value) {
        const old = depthDimensions(profile, r.clearance.minimum_mm).groupDistances;
        r.sites.filter(s => s.depth_id === id).forEach(s => {
          if (!this.mappingReview.has(s.id)) this.mappingReview.set(s.id, old);
        });
      }
    }
    if (scope === 'sites' && key === 'depth_id') {
      const site = r.sites.find(s => s.id === id), old = r.depth_profiles.find(p => p.id === site.depth_id);
      if (old && value !== site.depth_id) this.mappingReview.set(id, depthDimensions(old, r.clearance.minimum_mm).groupDistances);
    }
    this.change(recipe => {
      const target = id ? recipe[scope].find(item => item.id === id) : recipe[scope];
      if (scope === 'depth_profiles' && key === 'mode') {
        const d = depthDimensions(target, recipe.clearance.minimum_mm);
        if (d.valid) { target.span_mm = d.span; target.segment_length_mm = d.length; }
      }
      if (scope === 'angle_groups' && key === 'mode') changeAngleMode(target, value);
      target[key] = value;
    }, render);
    this.container.querySelectorAll('details[data-id]').forEach(el => { if (opened.includes(el.dataset.id)) el.open = true; });
  }

  onClick(event) {
    const button = event.target.closest('button');
    if (!button || !this.session) return;
    if (button.dataset.section) {
      this.section = button.dataset.section;
      this.render();
      return;
    }
    if (button.dataset.selectSite) { this.focusSite(button.dataset.selectSite); return; }
    if (this.invalidInputs.size) { this.hooks.error('入力途中の数値を修正するか、上部の「入力を戻す」を押してください。'); return; }
    const { action, id } = button.dataset;
    if (!action) return;
    try { this.action(action, id, button); }
    catch (error) { this.hooks.error(error.message); }
  }

  action(action, id, button) {
    const r = this.session.recipe;
    if (action.startsWith('remove-')) {
      const kind = action.slice(7), collection = { type: 'types', depth: 'depth_profiles', site: 'sites', angle: 'angle_groups' }[kind];
      const used = kind === 'type' ? r.sites.some(s => s.type_id === id || s.type_id_by_depth_group?.includes(id)) : kind === 'depth' ? r.sites.some(s => s.depth_id === id) : kind === 'angle' ? r.sites.some(s => s.angle_group_ids.includes(id)) : false;
      if (used) throw Error('この項目はサイトから参照されています。先にサイトの割当を変更してください。');
      this.mappingReview.delete(id);
      this.mappingDraft.delete(id);
      this.change(recipe => {
        if (kind === 'site') removeSite(recipe, id);
        else recipe[collection] = recipe[collection].filter(item => item.id !== id);
      });
      return;
    }
    if (action === 'add-type') {
      this.change(recipe => {
        const source = recipe.types[0] || { material_id: '', mu_r: 1.05, Br_T: 1.21 };
        recipe.types.push({ ...copy(source), id: nextId('type', recipe.types), name: '新しい磁石型', kind: 'rectangle', width_mm: 5, height_mm: 5, radius_mm: 2.5 });
      });
    } else if (action === 'add-preset-type') {
      const preset = this.magnetPresets.find(item => item.id === id);
      if (!preset) throw Error('磁石のプリセットが見つかりません。配列条件を開き直してください。');
      this.change(recipe => {
        recipe.types.push({ ...copy(preset.type), id: nextId(preset.id, recipe.types), name: preset.name });
      });
    } else if (action === 'add-depth') {
      this.change(recipe => recipe.depth_profiles.push({ id: nextId('depth', recipe.depth_profiles), name: '新しい奥行', mode: 'span', count: 5, span_mm: 70, segment_length_mm: 12, extra_gap_mm: 2 }));
    } else if (action === 'add-single-depth' || action === 'single-site-depth') {
      const site = r.sites.find(s => s.id === (action === 'single-site-depth' ? id : this.selectedSite));
      const source = r.depth_profiles.find(p => p.id === site?.depth_id) || r.depth_profiles[0]
        || {mode:'span', count:1, span_mm:70, extra_gap_mm:0};
      if (action === 'single-site-depth' && !site) throw Error('1本化するサイトを選択してください。');
      const item = {...unsegmentedDepth(source, r.clearance.minimum_mm), id:nextId('depth', r.depth_profiles),
        name:action === 'single-site-depth' ? `${site.name} / 1本` : '1本・分割なし'};
      if (action === 'single-site-depth') {
        this.mappingReview.set(site.id, depthDimensions(source, r.clearance.minimum_mm).groupDistances);
        this.mappingDraft.delete(site.id);
        this.selectedSite = site.id;
        this.section = 'sites';
      }
      this.change(recipe => {
        recipe.depth_profiles.push(item);
        if (action === 'single-site-depth') recipe.sites.find(s => s.id === site.id).depth_id = item.id;
      });
      if (action === 'single-site-depth') {
        this.container.querySelector('.mapping-box')?.setAttribute('open', '');
        this.container.scrollTop = 0;
        this.hooks.log?.('全奥行を保った1本の入力案です。一本に使う角度・磁石型の割当を確定してください。');
      } else {
        this.container.querySelector(`[data-scope="depth_profiles"][data-id="${item.id}"]`)?.scrollIntoView({block:'nearest'});
        this.hooks.log?.('分割なしの奥行プロファイルを追加しました。サイトの奥行プロファイルで選択できます。');
      }
    } else if (action === 'add-angle' || action === 'new-site-angle') {
      this.change(recipe => {
        const groupId = nextId('angle', recipe.angle_groups);
        recipe.angle_groups.push(newAngle(groupId, action === 'new-site-angle' ? `${recipe.sites.find(s => s.id === id).name} 新しい角度` : '新しい共有角'));
      });
    } else if (action === 'add-site' || action === 'add-cell') {
      if (!r.types.length || !r.depth_profiles.length) throw Error('先に磁石型と奥行プロファイルを作成してください。');
      const siteId = nextId('site', r.sites);
      this.selectedSite = siteId;
      this.selectedCell = null;
      this.change(recipe => {
        const profile = recipe.depth_profiles[0], ids = [];
        for (let index = 0; index < Math.ceil(profile.count / 2); index++) {
          const groupId = nextId('angle', recipe.angle_groups);
          recipe.angle_groups.push(newAngle(groupId, `${siteId} 角度${index + 1}`));
          ids.push(groupId);
        }
        recipe.sites.push({ id: siteId, name: `サイト ${siteId.split('_').pop()}`, enabled: true,
          position_mode: action === 'add-cell' ? 'grid' : 'local', i: Number(button.dataset.i || 0), j: Number(button.dataset.j || 0),
          x_mm: 0, z_mm: 0, type_id: recipe.types[0].id, depth_id: profile.id, angle_group_ids: ids });
      });
      this.hooks.onSelection?.(siteId);
    } else if (action === 'local-type' || action === 'local-depth') {
      this.change(recipe => {
        const site = recipe.sites.find(s => s.id === id);
        if (action === 'local-depth') {
          const source = recipe.depth_profiles.find(p => p.id === site.depth_id);
          const item = {...copy(source), id:nextId('depth', recipe.depth_profiles), name:`${site.name} 専用奥行`};
          recipe.depth_profiles.push(item); site.depth_id = item.id;
        } else {
          const mapping = new Map();
          for (const sourceId of new Set([site.type_id, ...(site.type_id_by_depth_group || [])])) {
            const source = recipe.types.find(t => t.id === sourceId);
            const item = {...copy(source), id:nextId('type', recipe.types), name:`${site.name} / ${source.name}`};
            recipe.types.push(item); mapping.set(sourceId,item.id);
          }
          site.type_id = mapping.get(site.type_id);
          if (site.type_id_by_depth_group) site.type_id_by_depth_group = site.type_id_by_depth_group.map(t => mapping.get(t));
        }
      });
    } else if (action === 'confirm-mapping') {
      const values = [...this.container.querySelectorAll('[data-mapping]')].map(input => input.value);
      if (!values.length || values.some(value => !value)) throw Error('すべてのスロットに共有角を割り当ててください。');
      const variants = [...this.container.querySelectorAll('[data-type-mapping]')].map(input => input.value);
      if (variants.some(value => !value)) throw Error('すべての奥行群の磁石型を選択してください。');
      this.mappingReview.delete(id);
      this.mappingDraft.delete(id);
      this.change(recipe => {
        const site = recipe.sites.find(site => site.id === id);
        site.angle_group_ids = values;
        if (site.type_id_by_depth_group) site.type_id_by_depth_group = variants;
      });
    } else if (action === 'separate-site-types') {
      this.change(recipe => {
        const site = recipe.sites.find(site => site.id === id);
        const profile = recipe.depth_profiles.find(profile => profile.id === site.depth_id);
        site.type_id_by_depth_group = Array(Math.ceil(profile.count / 2)).fill(site.type_id);
      });
    } else if (action === 'unify-site-types') {
      this.change(recipe => { delete recipe.sites.find(site => site.id === id).type_id_by_depth_group; });
    }
  }
}


