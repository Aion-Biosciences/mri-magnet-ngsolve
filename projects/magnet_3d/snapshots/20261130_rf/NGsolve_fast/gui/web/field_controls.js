import {FieldView} from './field_view.js';
import {fieldQuantity} from './field_math.js';

const finite = value => typeof value === 'number' && Number.isFinite(value);
const format = value => finite(value) ? value.toLocaleString('ja-JP', {maximumFractionDigits:6}) : '—';

// View settings and loaded samples are deliberately separate from project edits.
export class FieldPanel {
  constructor(root) {
    this.root = root;
    this.find = id => root.querySelector('#' + id);
    this.results = null;
    this.active = false;
    this.generation = 0;
    this.cache = new Map();
    this.find('field-show-controls').onchange = () => this.updateChrome();
    this.find('field-show-notes').onchange = () => this.updateChrome();
    this.find('field-mode').onchange = () => this.showMode();
    this.find('field-select').onchange = () => this.loadField();
    this.find('map-select').onchange = () => this.showImage();
    this.find('field-component').onchange = () => { this.resetRange(); this.find('field-filter').checked = false; this.applyOptions(); this.updateQuantity(); };
    for (const id of ['field-heatmap','field-contours','field-streamlines','field-filter','field-roi-only','field-outlines']) {
      this.find(id).onchange = () => this.applyOptions();
    }
    this.find('field-dense-streamlines').onchange = () => {
      if (this.find('field-dense-streamlines').checked) this.find('field-streamlines').checked = true;
      this.applyOptions();
    };
    this.find('field-levels').oninput = () => {
      clearTimeout(this.levelTimer);
      this.levelTimer = setTimeout(() => this.applyOptions(), 180);
    };
    this.find('field-levels').onchange = () => { clearTimeout(this.levelTimer); this.applyOptions(); };
    this.find('field-levels').onkeydown = event => {
      if (event.key === 'Enter') { clearTimeout(this.levelTimer); this.applyOptions(); }
    };
    this.find('field-range-apply').onclick = () => this.applyOptions();
    this.find('field-range-auto').onclick = () => {
      this.resetRange(); this.find('field-filter').checked = false; this.applyOptions();
    };
    for (const id of ['field-min','field-max']) this.find(id).onkeydown = event => {
      if (event.key === 'Enter') this.applyOptions();
    };
    this.find('field-fit').onclick = () => this.viewer?.fit();
    this.find('field-zoom-in').onclick = () => this.viewer?.zoom(1.4);
    this.find('field-zoom-out').onclick = () => this.viewer?.zoom(1 / 1.4);
    this.updateQuantity();
    this.setResults(null);
  }

  updateQuantity() {
    const quantity = fieldQuantity(this.viewer?.getStats().component || this.find('field-component').value);
    this.find('field-range-unit').textContent = quantity.unit;
    this.find('field-min').setAttribute('aria-label', `表示範囲の下限 ${quantity.unit}`);
    this.find('field-max').setAttribute('aria-label', `表示範囲の上限 ${quantity.unit}`);
    this.find('field-quantity-note').textContent = quantity.isGradient
      ? '断面内 |∇|B|| [T/m] = √((∂|B|/∂u)² + (∂|B|/∂v)²)。保存格子からの差分値です。断面に垂直な方向の微分は含みません。材料境界付近は格子間の変化を表します。流線は磁場の面内成分から描画します。'
      : '';
    this.updateChrome();
  }

  updateChrome() {
    this.root.classList.toggle('controls-collapsed', !this.find('field-show-controls').checked);
    this.root.classList.toggle('notes-collapsed', !this.find('field-show-notes').checked);
    const numeric = this.find('field-mode').value === 'numeric';
    for (const id of ['field-fit','field-zoom-in','field-zoom-out']) this.find(id).disabled = !numeric || !this.data;
    const requested = this.find('field-component').value;
    const displayed = this.viewer?.getStats().component || requested;
    const quantity = fieldQuantity(displayed);
    const source = this.results?.computed ? '計算ジョブの結果' : '元ケースの保存場';
    const note = this.find('field-result-note');
    if (note) note.textContent = this.results?.computed
      ? `計算ジョブ ${this.results.source?.job_id || this.results.source?.run_id || ''} の保存場 · 生成時の条件に対応`
      : '元ケースの保存場 · 現在の編集内容は未反映';
    this.find('field-compact-caption').textContent = numeric
      ? this.data ? `${source} · ${this.data.label} · ${quantity.label} [${quantity.unit}]${displayed !== requested ? '（表示量の変更は未適用）' : ''}` : source + ' · ' + this.find('field-status').textContent
      : this.results?.computed ? '計算ジョブの保存画像' : '元ケースの保存画像';
  }

  setResults(results) {
    if (results === this.results && this.initialized) return;
    this.initialized = true;
    this.generation++;
    clearTimeout(this.levelTimer);
    this.controller?.abort();
    this.results = results;
    this.data = null;
    this.loadedId = null;
    this.cache.clear();
    this.viewer?.dispose();
    this.viewer = null;
    this.find('field-canvas').replaceChildren();
    this.probe(null);
    this.find('field-error').textContent = '';
    this.find('field-meta').textContent = '';
    this.resetRange();
    this.find('field-filter').checked = false;
    this.find('field-roi-only').checked = false;
    const fields = results?.fields || [];
    const select = this.find('field-select');
    select.replaceChildren(...fields.map(field => new Option(field.label, field.id)));
    if (!fields.length) select.add(new Option('数値断面なし', ''));
    this.enableControls(false);
    const maps = results?.maps || [];
    this.find('map-select').replaceChildren(...maps.map((map,i) => new Option(map.label || map.id, String(i))));
    this.showImage();
    this.showMode();
  }

  setActive(active) {
    this.active = active;
    if (active) this.showMode();
  }

  showMode() {
    const numeric = this.find('field-mode').value === 'numeric';
    this.find('field-native').classList.toggle('hidden', !numeric);
    this.find('field-archive').classList.toggle('hidden', numeric);
    this.updateChrome();
    if (!numeric || !this.active) return;
    if (this.loadedId === this.find('field-select').value && this.data) {
      this.viewer?.resize();
    } else this.loadField();
  }

  enableControls(enabled) {
    for (const input of this.root.querySelectorAll('[data-field-control]')) input.disabled = !enabled;
    this.find('field-select').disabled = !(this.results?.fields?.length);
    this.find('field-roi-only').disabled = !enabled || !this.data?.mask;
    this.find('field-outlines').disabled = !enabled || this.data?.outlines?.status !== 'available';
    this.find('field-outlines').title = this.data?.outlines?.reason || ['保存時の磁石と断面の交線', this.data?.outlines?.note].filter(Boolean).join('。');
    if (!enabled) this.find('field-line-count').textContent = '';
    if (!enabled) this.find('field-outline-note').textContent = '';
    this.updateChrome();
  }

  async loadField() {
    const generation = ++this.generation;
    this.controller?.abort();
    const descriptor = this.results?.fields?.find(field => field.id === this.find('field-select').value);
    this.data = null;
    this.loadedId = null;
    this.viewer?.dispose();
    this.viewer = null;
    this.find('field-canvas').replaceChildren();
    this.probe(null);
    this.enableControls(false);
    this.find('field-error').textContent = '';
    this.find('field-meta').textContent = '';
    this.find('field-status').textContent = descriptor ? '保存された数値データを読み込み中…' : 'このケースには対応する数値断面がありません。' + (this.results?.maps?.length ? '「保存画像」から従来の図を確認できます。' : '保存された磁場画像もありません。');
    this.updateChrome();
    if (!descriptor) {
      if (this.results?.fields_error) this.find('field-error').textContent = this.results.fields_error;
      return;
    }
    this.controller = new AbortController();
    try {
      let data = this.cache.get(descriptor.url);
      if (!data) {
        const response = await fetch(descriptor.url, {signal:this.controller.signal, cache:'no-store'});
        data = await response.json();
        if (!response.ok) throw Error(data.error || `数値データを読み込めません (${response.status})`);
      }
      if (generation !== this.generation) return;
      this.cache.set(descriptor.url, data);
      while (this.cache.size > 2) this.cache.delete(this.cache.keys().next().value);
      this.data = data;
      this.loadedId = descriptor.id;
      this.resetRange();
      this.find('field-filter').checked = false;
      this.find('field-roi-only').checked = false;
      this.viewer = new FieldView(this.find('field-canvas'), {onProbe:value => this.probe(value)});
      this.viewer.setData(data);
      this.enableControls(true);
      this.applyOptions();
      this.find('field-status').textContent = `${data.label} · ${data.shape[1]} × ${data.shape[0]} 点 · ${data.fixed_axis.toUpperCase()} = ${format(data.fixed_mm)} mm`;
      this.find('field-meta').textContent = `出典: ${data.source_file} · 座標 mm / 磁場 mT（元データ T）`;
      this.updateChrome();
    } catch (error) {
      if (generation !== this.generation || error.name === 'AbortError') return;
      this.find('field-status').textContent = '数値断面を表示できません。';
      this.find('field-error').textContent = error.message;
      this.data = null;
      this.loadedId = null;
      this.enableControls(false);
    }
  }

  resetRange() {
    for (const id of ['field-min','field-max']) {
      this.find(id).value = '';
      this.find(id).removeAttribute('aria-invalid');
    }
  }

  applyOptions() {
    if (!this.viewer || !this.data) return;
    try {
      const parse = id => {
        const input = this.find(id), raw = input.value.trim();
        const value = raw === '' ? null : Number(raw);
        input.removeAttribute('aria-invalid');
        if (input.validity?.badInput || (value !== null && !finite(value))) { input.setAttribute('aria-invalid','true'); throw Error('磁場範囲には有限の数値を入力してください。'); }
        return value;
      };
      const rangeMin = parse('field-min'), rangeMax = parse('field-max');
      if (rangeMin !== null && rangeMax !== null && rangeMin >= rangeMax) throw Error('磁場範囲の下限は上限より小さくしてください。');
      const levels = Number(this.find('field-levels').value);
      if (!Number.isInteger(levels) || levels < 2 || levels > 40) throw Error('等高線のレベル数は2〜40の整数で指定してください。');
      this.viewer.setOptions({component:this.find('field-component').value,
        heatmap:this.find('field-heatmap').checked, contours:this.find('field-contours').checked,
        streamlines:this.find('field-streamlines').checked, denseStreamlines:this.find('field-dense-streamlines').checked, levels, rangeMin, rangeMax,
        filter:this.find('field-filter').checked, roiOnly:this.find('field-roi-only').checked,
        outlines:this.find('field-outlines').checked});
      const range = this.viewer.getRange();
      this.find('field-line-count').textContent = this.find('field-streamlines').checked ? `流線 ${this.viewer.getStats().streamlineCount} 本` : '';
      this.find('field-min').placeholder = format(range?.min);
      this.find('field-max').placeholder = format(range?.max);
      this.find('field-error').textContent = '';
      this.find('field-outline-note').textContent = !this.find('field-outlines').checked ? ''
        : this.data.outlines?.status !== 'available' ? (this.data.outlines?.reason || '輪郭データなし')
        : this.data.outlines.items.length ? '保存時の磁石の断面' : 'この断面と交差する磁石はありません';
      this.updateQuantity();
    } catch (error) { this.find('field-error').textContent = error.message; this.updateQuantity(); }
  }

  probe(value) {
    const output = this.find('field-probe');
    if (!value || !this.data) {
      output.textContent = 'カーソル位置の最近傍サンプルを表示 · ホイール: 拡大縮小 / ドラッグ: 移動';
      return;
    }
    const b = value.B_T || [], mt = v => finite(v) ? format(v * 1000) : '—';
    output.textContent = `${this.data.u_axis.toUpperCase()} ${format(value.u_mm)} / ${this.data.v_axis.toUpperCase()} ${format(value.v_mm)} mm　|B| ${mt(value.magnitude_T)} mT　Bx ${mt(b[0])} / By ${mt(b[1])} / Bz ${mt(b[2])} mT${value.insideROI === false ? ' · ROI外' : ''}`;
    if (value.display_unit === 'T/m') output.textContent += `　${value.display_label} ${format(value.display_value)} T/m（差分）`;
  }

  showImage() {
    const map = this.results?.maps?.[Number(this.find('map-select').value) || 0];
    const container = this.find('map-container'), link = this.find('map-download');
    container.replaceChildren();
    if (!map) {
      const message = document.createElement('div');
      message.className = 'empty-state'; message.textContent = 'このケースには保存された図がありません。';
      container.append(message); link.removeAttribute('href'); return;
    }
    const image = document.createElement('img');
    image.src = map.url || map.image_url; image.alt = map.label || map.id;
    container.append(image);
    link.href = image.src; link.target = '_blank'; link.download = map.id || 'field.png';
  }
}
