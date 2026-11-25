import {
  normalizeField, scalarField, displayField, colorAt, contourLevels,
  marchingSquares, streamlines, imageStyleStreamlines, nearestProbe, fieldQuantity
} from './field_math.js';
import {STREAMLINE_STYLES, streamlineArrows} from './field_style.js';

const DEFAULTS = {
  component: 'magnitude', heatmap: true, contours: true, levels: 12,
  streamlines: false, denseStreamlines: false, outlines: false, rangeMin: null, rangeMax: null, filter: false, roiOnly: false
};
const label = component => fieldQuantity(component).label;
const unit = component => fieldQuantity(component).unit;
const fmt = (value, digits = 6) => Number.isFinite(value) ? String(Number(value.toPrecision(digits))) : '—';

function edges(axis) {
  const values = new Float64Array(axis.length + 1);
  values[0] = axis[0] - (axis[1] - axis[0]) / 2;
  for (let i = 1; i < axis.length; i++) values[i] = (axis[i - 1] + axis[i]) / 2;
  values[axis.length] = axis[axis.length - 1] + (axis[axis.length - 1] - axis[axis.length - 2]) / 2;
  return values;
}
function uniform(axis) {
  const step = (axis[axis.length - 1] - axis[0]) / (axis.length - 1);
  for (let i = 1; i < axis.length; i++) if (Math.abs(axis[i] - axis[i - 1] - step) > Math.abs(step) * 1e-8) return false;
  return true;
}
function ticks(min, max, target) {
  const raw = (max - min) / Math.max(2, target);
  if (!Number.isFinite(raw) || raw <= 0) return [];
  const power = 10 ** Math.floor(Math.log10(raw)), ratio = raw / power;
  const step = (ratio <= 1 ? 1 : ratio <= 2 ? 2 : ratio <= 5 ? 5 : 10) * power;
  const result = [];
  for (let value = Math.ceil(min / step) * step; value <= max + step * 1e-9 && result.length < 100; value += step) {
    result.push(Math.abs(value) < step * 1e-10 ? 0 : value);
  }
  return result;
}

/** Canvas view of complete saved samples; all distances are physical millimetres. */
export class FieldView {
  constructor(container, { onProbe } = {}) {
    this.container = container;
    this.onProbe = typeof onProbe === 'function' ? onProbe : () => {};
    this.options = { ...DEFAULTS };
    this.grid = null;
    this.data = null;
    this.error = '';
    this.frame = 0;
    this.disposed = false;
    this.fitted = true;
    this.camera = { u: 0, v: 0, scale: 1 };
    this.cache = { heat: null, contours: null, lines: null, lineKey: null };
    this.canvas = document.createElement('canvas');
    this.canvas.className = 'field-render-canvas';
    this.canvas.setAttribute('role', 'img');
    this.canvas.setAttribute('aria-label', '保存磁場の数値断面。データ未選択。');
    Object.assign(this.canvas.style, { display: 'block', width: '100%', height: '100%', touchAction: 'none', cursor: 'crosshair' });
    this.context = this.canvas.getContext('2d');
    if (!this.context) throw Error('Canvasの2D描画を開始できません。');
    this.originalPosition = container.style.position;
    if (getComputedStyle(container).position === 'static') container.style.position = 'relative';
    container.append(this.canvas);
    this.tooltip = document.createElement('div');
    this.tooltip.className = 'field-probe-tooltip';
    Object.assign(this.tooltip.style, {
      position: 'absolute', display: 'none', pointerEvents: 'none', zIndex: '3',
      maxWidth: 'calc(100% - 20px)', padding: '9px 11px', borderRadius: '5px',
      border: '1px solid #73869a', background: '#111b26f0', color: '#e0edf5',
      font: '12px/1.65 "Segoe UI", Meiryo, sans-serif', whiteSpace: 'pre-line', boxShadow: '0 5px 20px #0005'
    });
    container.append(this.tooltip);
    this.listeners = {
      pointerdown: event => this.pointerDown(event), pointermove: event => this.pointerMove(event),
      pointerup: event => this.pointerUp(event), pointercancel: event => this.pointerUp(event),
      pointerleave: () => { if (!this.drag) this.clearProbe(); },
      wheel: event => this.wheel(event), dblclick: () => this.fit()
    };
    for (const [type, listener] of Object.entries(this.listeners)) this.canvas.addEventListener(type, listener, type === 'wheel' ? { passive: false } : undefined);
    this.observer = new ResizeObserver(() => this.resize());
    this.observer.observe(container);
    this.resize();
  }

  setData(data) {
    this.clearProbe();
    this.data = data;
    this.error = '';
    this.grid = null;
    this.scalar = null;
    this.display = null;
    this.cache = { heat: null, contours: null, lines: null, lineKey: null };
    if (data) {
      try {
        this.grid = normalizeField(data);
        this.cache.outlines = this.makeOutlines();
        this.rebuild(true);
      } catch (error) {
        this.error = error.message;
        this.schedule();
        throw error;
      }
    }
    this.fit();
  }

  setOptions(options = {}) {
    const next = { ...this.options };
    for (const key of Object.keys(DEFAULTS)) if (key in options) next[key] = options[key];
    fieldQuantity(next.component);
    if (!Number.isFinite(next.levels)) throw Error('等高線の本数には数値を指定してください。');
    next.levels = Math.max(2, Math.min(40, Math.round(next.levels)));
    for (const key of ['rangeMin', 'rangeMax']) {
      if (next[key] != null && (typeof next[key] !== 'number' || !Number.isFinite(next[key]))) throw Error('磁場表示範囲には有限な数値を指定してください。');
      next[key] ??= null;
    }
    for (const key of ['heatmap', 'contours', 'streamlines', 'denseStreamlines', 'outlines', 'filter', 'roiOnly']) next[key] = Boolean(next[key]);
    const changed = Object.keys(DEFAULTS).filter(key => next[key] !== this.options[key]);
    if (!changed.length) return;
    if (this.grid) {
      const scalar = scalarField(this.grid, next.component, next.roiOnly);
      displayField(scalar, next.rangeMin, next.rangeMax, next.filter); // Validate atomically before replacing options.
    }
    this.options = next;
    this.error = '';
    this.clearProbe();
    this.rebuild(false, changed);
    this.schedule();
  }

  getRange() {
    return { min: this.scalar?.min ?? null, max: this.scalar?.max ?? null };
  }

  getStats() {
    return {
      nx: this.grid?.nx || 0, ny: this.grid?.ny || 0, totalSamples: this.grid?.count || 0,
      validSamples: this.grid?.validCount || 0, roiSamples: this.grid?.roiCount || 0,
      visibleSamples: this.display?.count || 0, roiAvailable: Boolean(this.grid?.roi),
      dataRange: this.getRange(), displayRange: { min: this.display?.min ?? null, max: this.display?.max ?? null },
      component: this.options.component, contourCount: this.options.contours ? this.cache.contours?.length || 0 : 0,
      unit: unit(this.options.component),
      streamlineCount: this.options.streamlines ? this.cache.lines?.length || 0 : 0,
      streamlineStyle: this.options.denseStreamlines ? 'image' : 'standard',
      source_file: this.data?.source_file || null
    };
  }

  rebuild(all = false, changed = []) {
    if (!this.grid) return;
    const scalarChanged = all || changed.some(key => ['component', 'roiOnly'].includes(key));
    const displayChanged = scalarChanged || changed.some(key => ['rangeMin', 'rangeMax', 'filter'].includes(key));
    if (scalarChanged || !this.scalar) this.scalar = scalarField(this.grid, this.options.component, this.options.roiOnly);
    if (displayChanged || !this.display) this.display = displayField(this.scalar, this.options.rangeMin, this.options.rangeMax, this.options.filter);
    if (displayChanged) { this.cache.heat = null; this.cache.contours = null; }
    if (changed.includes('levels')) this.cache.contours = null;
    if (this.options.heatmap && !this.cache.heat) this.cache.heat = this.makeHeatmap();
    if (this.options.contours && !this.cache.contours) {
      this.cache.contours = marchingSquares(this.grid, this.display.values, contourLevels(this.display.min, this.display.max, this.options.levels)).map(contour => {
        const path = new Path2D();
        for (let i = 0; i < contour.segments.length; i += 4) {
          path.moveTo(contour.segments[i], contour.segments[i + 1]);
          path.lineTo(contour.segments[i + 2], contour.segments[i + 3]);
        }
        return { value: contour.value, path };
      });
    }
    const lineKey = JSON.stringify([this.options.component, this.options.roiOnly, this.options.filter, this.options.filter ? [this.display.min, this.display.max] : null]);
    if (all || lineKey !== this.cache.lineKey) {
      this.cache.lines = null; this.cache.lineKey = lineKey; this.cache.lineStyles = new Map();
    }
    if (changed.includes('denseStreamlines')) this.cache.lines = null;
    if (this.options.streamlines && !this.cache.lines) {
      const style = this.options.denseStreamlines ? 'image' : 'standard';
      const cached = this.cache.lineStyles?.get(style);
      const trace = this.options.denseStreamlines ? imageStyleStreamlines : streamlines;
      this.cache.lines = cached || trace(this.grid, this.display.valid).map(points => {
        const path = new Path2D();
        points.forEach((point, i) => i ? path.lineTo(...point) : path.moveTo(...point));
        const arrows = streamlineArrows(points, this.options.denseStreamlines);
        return { path, arrows };
      });
      this.cache.lineStyles?.set(style, this.cache.lines);
    }
  }

  makeOutlines() {
    const result = new Path2D();
    if (this.data?.outlines?.status !== 'available') return result;
    for (const item of this.data.outlines.items || []) {
      const points = item.points_mm;
      if (!Array.isArray(points) || points.length < 2 || !points.every(p => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite))) continue;
      result.moveTo(points[0][0], points[0][1]);
      for (const point of points.slice(1)) result.lineTo(point[0], point[1]);
      if (item.closed) result.closePath();
    }
    return result;
  }

  makeHeatmap() {
    const grid = this.grid, field = this.display;
    const source = document.createElement('canvas');
    source.width = grid.nx; source.height = grid.ny;
    const context = source.getContext('2d'), pixels = context.createImageData(grid.nx, grid.ny);
    for (let j = 0; j < grid.ny; j++) {
      for (let i = 0; i < grid.nx; i++) {
        const target = ((grid.ny - 1 - j) * grid.nx + i) * 4;
        pixels.data.set(colorAt(field.values[j * grid.nx + i], field.min, field.max), target);
      }
    }
    context.putImageData(pixels, 0, 0);
    const ue = edges(grid.u), ve = edges(grid.v);
    const bounds = { uMin: ue[0], uMax: ue[ue.length - 1], vMin: ve[0], vMax: ve[ve.length - 1] };
    if (uniform(grid.u) && uniform(grid.v)) return { canvas: source, bounds };
    // Cache a physical-space raster for irregular grids. Every original node
    // remains in grid/vectors/probes; only the display raster has a pixel budget.
    const width = bounds.uMax - bounds.uMin, height = bounds.vMax - bounds.vMin;
    let w = Math.min(8192, Math.max(grid.nx, Math.ceil(width / grid.minStep)));
    let h = Math.min(8192, Math.max(grid.ny, Math.ceil(height / grid.minStep)));
    const reduction = Math.min(1, Math.sqrt(16_777_216 / (w * h)));
    w = Math.max(1, Math.floor(w * reduction)); h = Math.max(1, Math.floor(h * reduction));
    const physical = document.createElement('canvas'); physical.width = w; physical.height = h;
    const ctx = physical.getContext('2d'); ctx.imageSmoothingEnabled = false;
    for (let j = 0; j < grid.ny; j++) {
      for (let i = 0; i < grid.nx; i++) {
        const x = (ue[i] - bounds.uMin) / width * w, y = (bounds.vMax - ve[j + 1]) / height * h;
        ctx.drawImage(source, i, grid.ny - 1 - j, 1, 1, x, y, (ue[i + 1] - ue[i]) / width * w, (ve[j + 1] - ve[j]) / height * h);
      }
    }
    return { canvas: physical, bounds };
  }

  resize() {
    if (this.disposed) return;
    const width = this.container.clientWidth, height = this.container.clientHeight;
    if (width < 2 || height < 2) return;
    this.width = width; this.height = height;
    this.dpr = Math.min(globalThis.devicePixelRatio || 1, 2);
    this.canvas.width = Math.max(1, Math.round(width * this.dpr));
    this.canvas.height = Math.max(1, Math.round(height * this.dpr));
    this.plot = { left: width < 420 ? 49 : 64, top: 37, right: width < 420 ? 66 : 86, bottom: 45 };
    this.plot.width = Math.max(1, width - this.plot.left - this.plot.right);
    this.plot.height = Math.max(1, height - this.plot.top - this.plot.bottom);
    if (this.fitted) this.fit();
    else this.schedule();
  }

  fit() {
    this.fitted = true;
    this.clearProbe();
    if (this.grid && this.plot) {
      const b = this.grid.bounds;
      this.camera = { u: (b.uMin + b.uMax) / 2, v: (b.vMin + b.vMax) / 2,
        scale: Math.min(this.plot.width / (b.uMax - b.uMin), this.plot.height / (b.vMax - b.vMin)) * .94 };
      this.fitScale = this.camera.scale;
    }
    this.schedule();
  }

  zoom(factor, anchor = null) {
    if (!this.grid || !this.plot || !Number.isFinite(factor) || factor <= 0) return;
    const p = anchor || [this.plot.left + this.plot.width / 2, this.plot.top + this.plot.height / 2];
    const before = this.toWorld(...p);
    this.camera.scale = Math.max((this.fitScale || 1) * .1, Math.min((this.fitScale || 1) * 1e5, this.camera.scale * factor));
    const after = this.toWorld(...p);
    this.camera.u += before[0] - after[0]; this.camera.v += before[1] - after[1];
    this.fitted = false;
    this.clearProbe();
    this.schedule();
  }

  toScreen(u, v) {
    return [this.plot.left + this.plot.width / 2 + (u - this.camera.u) * this.camera.scale,
      this.plot.top + this.plot.height / 2 - (v - this.camera.v) * this.camera.scale];
  }
  toWorld(x, y) {
    return [this.camera.u + (x - this.plot.left - this.plot.width / 2) / this.camera.scale,
      this.camera.v - (y - this.plot.top - this.plot.height / 2) / this.camera.scale];
  }
  eventPoint(event) {
    const rect = this.canvas.getBoundingClientRect();
    return [(event.clientX - rect.left) * this.width / rect.width, (event.clientY - rect.top) * this.height / rect.height];
  }
  inPlot(point) {
    return this.plot && point[0] >= this.plot.left && point[0] <= this.plot.left + this.plot.width && point[1] >= this.plot.top && point[1] <= this.plot.top + this.plot.height;
  }
  pointerDown(event) {
    if (event.isPrimary === false || event.button !== 0 || !this.grid || !this.inPlot(this.eventPoint(event))) return;
    this.drag = { pointer: event.pointerId, point: this.eventPoint(event), camera: { ...this.camera } };
    this.canvas.setPointerCapture(event.pointerId);
    this.canvas.style.cursor = 'grabbing';
    this.clearProbe();
  }
  pointerUp(event) {
    if (!this.drag || event.pointerId !== this.drag.pointer) return;
    const end = this.eventPoint(event);
    const inspect = event.type === 'pointerup' && Math.hypot(end[0] - this.drag.point[0], end[1] - this.drag.point[1]) < 3;
    if (this.canvas.hasPointerCapture(event.pointerId)) this.canvas.releasePointerCapture(event.pointerId);
    this.drag = null;
    this.canvas.style.cursor = 'crosshair';
    if (inspect) this.pointerMove(event);
  }
  pointerMove(event) {
    if (!this.grid || !this.plot) return;
    const point = this.eventPoint(event);
    if (this.drag) {
      if (event.pointerId !== this.drag.pointer) return;
      this.camera.u = this.drag.camera.u - (point[0] - this.drag.point[0]) / this.camera.scale;
      this.camera.v = this.drag.camera.v + (point[1] - this.drag.point[1]) / this.camera.scale;
      this.fitted = false;
      this.schedule();
      return;
    }
    const probe = this.inPlot(point) ? nearestProbe(this.grid, ...this.toWorld(...point), this.display?.valid || this.grid.valid) : null;
    if (!probe) { this.clearProbe(); return; }
    probe.display_value = this.scalar.values[probe.index];
    probe.display_label = label(this.options.component);
    probe.display_unit = unit(this.options.component);
    this.probe = probe;
    const key = `${probe.u_mm},${probe.v_mm}`;
    if (key !== this.probeKey) { this.probeKey = key; this.onProbe(probe); }
    this.tooltip.textContent = `${this.grid.uAxis.toUpperCase()} = ${fmt(probe.u_mm, 10)} mm  /  ${this.grid.vAxis.toUpperCase()} = ${fmt(probe.v_mm, 10)} mm\n` +
      `Bx ${fmt(probe.B_T[0] * 1000, 9)}  ·  By ${fmt(probe.B_T[1] * 1000, 9)}  ·  Bz ${fmt(probe.B_T[2] * 1000, 9)} mT\n` +
      `|B| = ${fmt(probe.magnitude_T * 1000, 9)} mT · 最近傍の保存値${probe.insideROI === undefined ? '' : probe.insideROI ? ' · ROI内' : ' · ROI外'}`;
    if (fieldQuantity(this.options.component).isGradient) this.tooltip.textContent += `\n${probe.display_label} = ${fmt(probe.display_value, 9)} ${probe.display_unit} · 保存格子の差分`;
    this.tooltip.style.display = 'block';
    this.tooltip.style.left = Math.max(8, Math.min(point[0] + 15, this.width - this.tooltip.offsetWidth - 8)) + 'px';
    this.tooltip.style.top = Math.max(8, Math.min(point[1] + 15, this.height - this.tooltip.offsetHeight - 8)) + 'px';
    this.schedule();
  }
  wheel(event) {
    if (!this.grid || !this.inPlot(this.eventPoint(event))) return;
    event.preventDefault();
    const delta = event.deltaY * (event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? this.height : 1);
    this.zoom(Math.exp(Math.max(-1.4, Math.min(1.4, -delta * .0015))), this.eventPoint(event));
  }
  clearProbe() {
    this.probe = null; this.probeKey = null;
    if (this.tooltip) this.tooltip.style.display = 'none';
    this.onProbe(null);
    this.schedule();
  }
  schedule() {
    if (this.disposed || this.frame) return;
    this.frame = requestAnimationFrame(() => { this.frame = 0; this.draw(); });
  }

  draw() {
    if (!this.plot || this.disposed) return;
    const ctx = this.context, p = this.plot;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.clearRect(0, 0, this.width, this.height);
    ctx.fillStyle = '#151d27'; ctx.fillRect(0, 0, this.width, this.height);
    ctx.font = '12px "Segoe UI", Meiryo, sans-serif';
    if (!this.grid || this.error || !this.display?.count) {
      const text = this.error || (!this.grid ? '数値断面を選択してください。' : this.options.roiOnly && !this.grid.roi ? 'ROIマスクが保存されていません。' : '指定した範囲に有効な保存値がありません。');
      ctx.fillStyle = '#a9bbcc'; ctx.textAlign = 'center'; ctx.fillText(text, this.width / 2, this.height / 2, Math.max(1, this.width - 30));
      this.canvas.setAttribute('aria-label', text);
      return;
    }
    const b = this.grid.bounds, low = this.toScreen(b.uMin, b.vMax), high = this.toScreen(b.uMax, b.vMin);
    ctx.save(); ctx.beginPath(); ctx.rect(p.left, p.top, p.width, p.height); ctx.clip();
    ctx.fillStyle = '#111923'; ctx.fillRect(p.left, p.top, p.width, p.height);
    if (this.options.heatmap && this.cache.heat) {
      ctx.save(); ctx.beginPath(); ctx.rect(low[0], low[1], high[0] - low[0], high[1] - low[1]); ctx.clip();
      const heat = this.cache.heat, top = this.toScreen(heat.bounds.uMin, heat.bounds.vMax), bottom = this.toScreen(heat.bounds.uMax, heat.bounds.vMin);
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(heat.canvas, top[0], top[1], bottom[0] - top[0], bottom[1] - top[1]);
      ctx.restore();
    }
    ctx.save();
    ctx.translate(p.left + p.width / 2, p.top + p.height / 2);
    ctx.scale(this.camera.scale, -this.camera.scale);
    ctx.translate(-this.camera.u, -this.camera.v);
    if (this.options.contours) {
      for (const contour of this.cache.contours || []) {
        ctx.lineWidth = 1.8 / this.camera.scale; ctx.strokeStyle = '#10203077'; ctx.stroke(contour.path);
        ctx.lineWidth = .8 / this.camera.scale; ctx.strokeStyle = '#eff8ffaf'; ctx.stroke(contour.path);
      }
    }
    if (this.options.streamlines) {
      const style = this.options.denseStreamlines ? STREAMLINE_STYLES.image : STREAMLINE_STYLES.standard;
      for (const line of this.cache.lines || []) {
        if (style.halo) { ctx.lineWidth = style.halo / this.camera.scale; ctx.strokeStyle = '#15243299'; ctx.stroke(line.path); }
        ctx.lineWidth = style.width / this.camera.scale; ctx.strokeStyle = style.color; ctx.stroke(line.path);
      }
    }
    ctx.restore();
    if (this.options.streamlines) this.drawArrows(ctx);
    if (this.options.outlines && this.cache.outlines) this.drawOutlines(ctx, low, high);
    ctx.strokeStyle = '#9bb3c1aa'; ctx.lineWidth = 1; ctx.strokeRect(low[0], low[1], high[0] - low[0], high[1] - low[1]);
    if (this.probe) {
      const point = this.toScreen(this.probe.u_mm, this.probe.v_mm);
      ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 1.3;
      ctx.beginPath(); ctx.arc(point[0], point[1], 4, 0, Math.PI * 2); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(point[0] - 9, point[1]); ctx.lineTo(point[0] + 9, point[1]); ctx.moveTo(point[0], point[1] - 9); ctx.lineTo(point[0], point[1] + 9); ctx.stroke();
    }
    ctx.restore();
    this.drawAxes(ctx);
    this.drawColorbar(ctx);
    this.updateAccessibleLabel();
  }

  drawArrows(ctx) {
    const style = this.options.denseStreamlines ? STREAMLINE_STYLES.image : STREAMLINE_STYLES.standard;
    const front = this.options.denseStreamlines ? style.arrowLength / 2 : 4;
    const back = style.arrowLength - front, half = style.arrowHalfWidth;
    for (const line of this.cache.lines || []) {
      for (const arrow of line.arrows) {
        const [x, y] = this.toScreen(arrow.u, arrow.v), dx = arrow.du, dy = -arrow.dv;
        ctx.beginPath(); ctx.moveTo(x + dx * front, y + dy * front);
        ctx.lineTo(x - dx * back - dy * half, y - dy * back + dx * half);
        ctx.lineTo(x - dx * back + dy * half, y - dy * back - dx * half); ctx.closePath();
        ctx.fillStyle = style.color; ctx.fill();
        if (!this.options.denseStreamlines) { ctx.strokeStyle = '#263745'; ctx.lineWidth = .7; ctx.stroke(); }
      }
    }
  }

  drawOutlines(ctx, low, high) {
    const p = this.plot, scale = this.camera.scale;
    ctx.save();
    // Geometry is a section of the saved case and is clipped to the sampled
    // field domain; panning cannot make unsupported field regions look valid.
    ctx.beginPath(); ctx.rect(low[0], low[1], high[0] - low[0], high[1] - low[1]); ctx.clip();
    ctx.translate(p.left + p.width / 2, p.top + p.height / 2);
    ctx.scale(scale, -scale); ctx.translate(-this.camera.u, -this.camera.v);
    ctx.setLineDash([.35 / scale, 1.8 / scale]); ctx.lineCap = 'round';
    ctx.lineWidth = 1.35 / scale; ctx.strokeStyle = '#10202ee0'; ctx.stroke(this.cache.outlines);
    ctx.lineWidth = .65 / scale; ctx.strokeStyle = '#f4f8ff'; ctx.stroke(this.cache.outlines);
    ctx.restore();
  }

  drawAxes(ctx) {
    const p = this.plot, first = this.toWorld(p.left, p.top + p.height), last = this.toWorld(p.left + p.width, p.top);
    ctx.font = '12px "Segoe UI", Meiryo, sans-serif';
    ctx.strokeStyle = '#566b7f'; ctx.lineWidth = 1; ctx.strokeRect(p.left, p.top, p.width, p.height);
    ctx.fillStyle = '#a8bdcf'; ctx.textAlign = 'center';
    for (const value of ticks(first[0], last[0], p.width / 85)) {
      const [x] = this.toScreen(value, 0);
      ctx.beginPath(); ctx.moveTo(x, p.top + p.height); ctx.lineTo(x, p.top + p.height + 5); ctx.stroke();
      ctx.fillText(fmt(value), x, p.top + p.height + 19);
    }
    ctx.textAlign = 'right';
    for (const value of ticks(first[1], last[1], p.height / 48)) {
      const [, y] = this.toScreen(0, value);
      ctx.beginPath(); ctx.moveTo(p.left - 5, y); ctx.lineTo(p.left, y); ctx.stroke();
      ctx.fillText(fmt(value), p.left - 9, y + 4);
    }
    ctx.fillStyle = '#d4e4ef'; ctx.textAlign = 'center';
    ctx.fillText(`${this.grid.uAxis.toUpperCase()} [mm]`, p.left + p.width / 2, this.height - 8);
    ctx.save(); ctx.translate(14, p.top + p.height / 2); ctx.rotate(-Math.PI / 2); ctx.fillText(`${this.grid.vAxis.toUpperCase()} [mm]`, 0, 0); ctx.restore();
    ctx.textAlign = 'left'; ctx.fillText(`${label(this.options.component)} [${unit(this.options.component)}]`, p.left, 22);
    ctx.textAlign = 'right'; ctx.fillStyle = '#9bb1c5';
    ctx.fillText(`${this.grid.fixedAxis.toUpperCase()}=${fmt(this.grid.fixed)} mm · ${this.grid.nx}×${this.grid.ny} 保存点`, p.left + p.width, 22, Math.max(40, p.width - 105));
  }

  drawColorbar(ctx) {
    const p = this.plot, x = p.left + p.width + 17, y = p.top + 13, width = 13, height = Math.max(1, p.height - 26);
    const gradient = ctx.createLinearGradient(0, y + height, 0, y);
    for (let i = 0; i <= 32; i++) { const c = colorAt(i / 32, 0, 1); gradient.addColorStop(i / 32, `rgb(${c[0]},${c[1]},${c[2]})`); }
    ctx.fillStyle = this.display.max === this.display.min ? `rgb(${colorAt(this.display.min, this.display.min, this.display.max).slice(0, 3).join(',')})` : gradient;
    ctx.fillRect(x, y, width, height); ctx.strokeStyle = '#758ba0'; ctx.strokeRect(x, y, width, height);
    ctx.font = '11px "Segoe UI", Meiryo, sans-serif'; ctx.textAlign = 'left'; ctx.fillStyle = '#b5c9d9';
    ctx.fillText(unit(this.options.component), x - 1, y - 6);
    for (const fraction of [0, .5, 1]) {
      const value = this.display.min + fraction * (this.display.max - this.display.min), tickY = y + height * (1 - fraction);
      ctx.fillText(fmt(value, 4), x + width + 5, tickY + 4, Math.max(25, this.width - x - width - 8));
    }
  }

  updateAccessibleLabel() {
    const p = this.plot, a = this.toWorld(p.left, p.top + p.height), b = this.toWorld(p.left + p.width, p.top);
    this.canvas.setAttribute('aria-label', `${this.data?.label || '保存磁場断面'}、${label(this.options.component)}。` +
      `${this.grid.uAxis.toUpperCase()} ${fmt(a[0])}から${fmt(b[0])} mm、${this.grid.vAxis.toUpperCase()} ${fmt(a[1])}から${fmt(b[1])} mm。` +
      `色範囲 ${fmt(this.display.min)}から${fmt(this.display.max)} ${unit(this.options.component)}。` +
      `ヒートマップ${this.options.heatmap ? '表示' : '非表示'}、等高線${this.options.contours ? this.options.levels + '本' : '非表示'}、` +
      `2D面内流線${this.options.streamlines ? '表示' : '非表示'}。${this.options.denseStreamlines ? '細密流線（保存画像風）' : '標準流線'}、${this.options.streamlines ? this.cache.lines?.length || 0 : 0}本。${this.options.outlines ? '保存磁石の断面輪郭を点線表示。' : ''}${this.options.filter ? '範囲外非表示。' : ''}${this.options.roiOnly ? 'ROI内のみ。' : ''}`);
  }

  dispose() {
    if (this.disposed) return;
    this.disposed = true;
    cancelAnimationFrame(this.frame);
    this.observer.disconnect();
    for (const [type, listener] of Object.entries(this.listeners)) this.canvas.removeEventListener(type, listener);
    this.canvas.remove(); this.tooltip.remove();
    this.container.style.position = this.originalPosition;
    this.cache = { heat: null, contours: null, lines: null };
    this.grid = null; this.data = null;
    this.onProbe(null);
  }
}
