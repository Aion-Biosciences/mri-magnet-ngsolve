// Numerical helpers for saved field samples. No mesh solve or data decimation.
const COMPONENTS = { Bx: 0, By: 1, Bz: 2 };
const finite = value => typeof value === 'number' && Number.isFinite(value);

export function fieldQuantity(component = 'magnitude') {
  if (component === 'gradient') return { label: '断面内 |∇|B||', unit: 'T/m', isGradient: true };
  if (component === 'magnitude' || Object.hasOwn(COMPONENTS, component)) {
    return { label: component === 'magnitude' ? '|B|' : component, unit: 'mT', isGradient: false };
  }
  throw Error('表示する磁場成分が不正です。');
}

function axisName(value) {
  const axis = String(value || '').toLowerCase().replace(/_mm$/, '');
  if (!['x', 'y', 'z'].includes(axis)) throw Error('断面の座標軸が不正です。');
  return axis;
}

function orderedAxis(values, name) {
  if (!values || values.length < 2 || !Array.from(values).every(finite)) {
    throw Error(`${name}座標には2点以上の有限な保存値が必要です。`);
  }
  const descending = values[1] < values[0];
  for (let i = 1; i < values.length; i++) {
    if (descending ? values[i] >= values[i - 1] : values[i] <= values[i - 1]) {
      throw Error(`${name}座標は重複のない単調な格子である必要があります。`);
    }
  }
  const axis = Float64Array.from(descending ? Array.from(values).reverse() : values);
  let minStep = Infinity;
  for (let i = 1; i < axis.length; i++) minStep = Math.min(minStep, axis[i] - axis[i - 1]);
  return { values: axis, descending, minStep };
}

export function normalizeField(data) {
  const ua = orderedAxis(data.u_mm, '横'), va = orderedAxis(data.v_mm, '縦');
  const nx = ua.values.length, ny = va.values.length, count = nx * ny;
  if (data.shape && (data.shape[0] !== ny || data.shape[1] !== nx)) throw Error('断面の格子サイズと保存配列が一致しません。');
  if (!data.B_T || data.B_T.length !== count * 3) throw Error('磁場配列は格子点ごとのXYZ成分が必要です。');
  if (data.mask != null && data.mask.length !== count) throw Error('ROIマスクと格子点数が一致しません。');
  if (data.valid_mask != null && data.valid_mask.length !== count) throw Error('有効点マスクと格子点数が一致しません。');
  const uAxis = axisName(data.u_axis), vAxis = axisName(data.v_axis), fixedAxis = axisName(data.fixed_axis);
  if (new Set([uAxis, vAxis, fixedAxis]).size !== 3 || !finite(data.fixed_mm)) throw Error('断面の座標軸または固定座標が不正です。');
  const vectors = new Float64Array(count * 3), valid = new Uint8Array(count);
  const roi = data.mask == null ? null : new Uint8Array(count);
  let validCount = 0, roiCount = 0;
  for (let j = 0; j < ny; j++) {
    for (let i = 0; i < nx; i++) {
      const source = (va.descending ? ny - 1 - j : j) * nx + (ua.descending ? nx - 1 - i : i);
      const target = j * nx + i;
      const triple = [data.B_T[source * 3], data.B_T[source * 3 + 1], data.B_T[source * 3 + 2]];
      const ok = triple.every(finite) && (data.valid_mask == null || data.valid_mask[source] === true || data.valid_mask[source] === 1);
      for (let k = 0; k < 3; k++) vectors[target * 3 + k] = finite(triple[k]) ? triple[k] : NaN;
      valid[target] = ok ? 1 : 0;
      if (roi) roi[target] = data.mask[source] === true || data.mask[source] === 1 ? 1 : 0;
      if (ok) { validCount++; if (roi?.[target]) roiCount++; }
    }
  }
  return {
    nx, ny, count, u: ua.values, v: va.values, vectors, valid, roi,
    validCount, roiCount, uAxis, vAxis, fixedAxis, fixed: data.fixed_mm,
    uComponent: ['x', 'y', 'z'].indexOf(uAxis), vComponent: ['x', 'y', 'z'].indexOf(vAxis),
    minStep: Math.min(ua.minStep, va.minStep),
    bounds: { uMin: ua.values[0], uMax: ua.values[nx - 1], vMin: va.values[0], vMax: va.values[ny - 1] }
  };
}

// Differentiate the saved scalar norm, not the vector Jacobian and not B/|B|.
// Three adjacent points give a quadratic-interpolation derivative on unequal
// spacing; two adjacent points give a first-order slope. No gap is crossed.
function normDerivative(norm, index, position, stride, axis) {
  const left = position > 0 && finite(norm[index - stride]);
  const right = position + 1 < axis.length && finite(norm[index + stride]);
  let a, b = null;
  if (left && right) { a = -1; b = 1; }
  else if (right) {
    a = 1;
    if (position + 2 < axis.length && finite(norm[index + 2 * stride])) b = 2;
  } else if (left) {
    a = -1;
    if (position >= 2 && finite(norm[index - 2 * stride])) b = -2;
  } else return NaN;
  const ha = (axis[position + a] - axis[position]) * 1e-3;
  const slopeA = (norm[index + a * stride] - norm[index]) / ha;
  if (b === null) return slopeA;
  const hb = (axis[position + b] - axis[position]) * 1e-3;
  const slopeB = (norm[index + b * stride] - norm[index]) / hb;
  return (hb * slopeA - ha * slopeB) / (hb - ha);
}

function planarNormGradient(grid) {
  const norm = new Float64Array(grid.count).fill(NaN);
  for (let index = 0; index < grid.count; index++) {
    if (!grid.valid[index]) continue;
    const value = Math.hypot(grid.vectors[index * 3], grid.vectors[index * 3 + 1], grid.vectors[index * 3 + 2]);
    if (finite(value)) norm[index] = value;
  }
  const gradient = new Float64Array(grid.count).fill(NaN);
  for (let j = 0; j < grid.ny; j++) {
    for (let i = 0; i < grid.nx; i++) {
      const index = j * grid.nx + i;
      if (!finite(norm[index])) continue;
      const du = normDerivative(norm, index, i, 1, grid.u);
      const dv = normDerivative(norm, index, j, grid.nx, grid.v);
      // An unavailable derivative must not be silently replaced by zero.
      if (finite(du) && finite(dv)) gradient[index] = Math.hypot(du, dv);
    }
  }
  return gradient;
}

export function scalarField(grid, component = 'magnitude', roiOnly = false) {
  const quantity = fieldQuantity(component);
  // ROI masks select what is shown only. Derivatives use the finite saved
  // neighbours outside the ROI too, so cropping cannot change a local value.
  const gradient = quantity.isGradient ? planarNormGradient(grid) : null;
  const values = new Float64Array(grid.count).fill(NaN);
  let min = Infinity, max = -Infinity, count = 0;
  for (let index = 0; index < grid.count; index++) {
    if (!grid.valid[index] || (roiOnly && !grid.roi?.[index])) continue;
    const value = gradient ? gradient[index] : component === 'magnitude'
      ? Math.hypot(grid.vectors[index * 3], grid.vectors[index * 3 + 1], grid.vectors[index * 3 + 2]) * 1000
      : grid.vectors[index * 3 + COMPONENTS[component]] * 1000;
    if (!finite(value)) continue;
    values[index] = value;
    min = Math.min(min, value); max = Math.max(max, value); count++;
  }
  return { values, min: count ? min : null, max: count ? max : null, count, ...quantity };
}

export function displayField(scalar, rangeMin = null, rangeMax = null, filter = false) {
  const min = rangeMin ?? scalar.min, max = rangeMax ?? scalar.max;
  if (min != null && max != null && min > max) throw Error('表示範囲の上限を下限以上にしてください。');
  const values = scalar.values.slice(), valid = new Uint8Array(values.length);
  let count = 0;
  for (let i = 0; i < values.length; i++) {
    if (finite(values[i]) && (!filter || (values[i] >= min && values[i] <= max))) {
      valid[i] = 1; count++;
    } else values[i] = NaN;
  }
  return { values, valid, count, min, max };
}

const PALETTE = [
  [0, 25, 43, 112], [.22, 34, 93, 168], [.45, 28, 184, 183],
  [.7, 176, 219, 108], [.88, 249, 192, 74], [1, 232, 93, 63]
];
export function colorAt(value, min, max) {
  if (![value, min, max].every(finite) || min > max) return [0, 0, 0, 0];
  const t = max === min ? .5 : Math.max(0, Math.min(1, (value - min) / (max - min)));
  let index = 1;
  while (index < PALETTE.length - 1 && t > PALETTE[index][0]) index++;
  const a = PALETTE[index - 1], b = PALETTE[index], fraction = (t - a[0]) / (b[0] - a[0]);
  return [1, 2, 3].map(k => Math.round(a[k] + fraction * (b[k] - a[k]))).concat(255);
}

export function contourLevels(min, max, count = 12) {
  if (![min, max].every(finite) || max <= min) return [];
  const n = Math.max(2, Math.min(40, Math.round(count)));
  return Array.from({ length: n }, (_, index) => min + (index + 1) * (max - min) / (n + 1));
}

export function marchingSquares(grid, values, levels) {
  return levels.map(level => {
    const segments = [];
    const append = (a, b) => {
      if (Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) > 1e-14) segments.push(a[0], a[1], b[0], b[1]);
    };
    for (let j = 0; j < grid.ny - 1; j++) {
      for (let i = 0; i < grid.nx - 1; i++) {
        const indices = [j * grid.nx + i, j * grid.nx + i + 1, (j + 1) * grid.nx + i + 1, (j + 1) * grid.nx + i];
        const f = indices.map(index => values[index]);
        if (!f.every(finite) || Math.min(...f) > level || Math.max(...f) < level) continue;
        const points = [[grid.u[i], grid.v[j]], [grid.u[i + 1], grid.v[j]], [grid.u[i + 1], grid.v[j + 1]], [grid.u[i], grid.v[j + 1]]];
        const intersections = new Map();
        for (let edge = 0; edge < 4; edge++) {
          const next = (edge + 1) % 4;
          if ((f[edge] >= level) === (f[next] >= level)) continue;
          const fraction = (level - f[edge]) / (f[next] - f[edge]);
          intersections.set(edge, [points[edge][0] + fraction * (points[next][0] - points[edge][0]), points[edge][1] + fraction * (points[next][1] - points[edge][1])]);
        }
        if (intersections.size === 2) {
          const pair = [...intersections.values()]; append(pair[0], pair[1]);
        } else if (intersections.size === 4) {
          // Asymptotic decider: preserve the topology of the bilinear saddle.
          const a = f[0] - level, b = f[1] - level, c = f[2] - level, d = f[3] - level;
          const q = a * c - b * d;
          const tolerance = Number.EPSILON * 16 * Math.max(Math.abs(a * c), Math.abs(b * d), Number.MIN_VALUE);
          if (Math.abs(q) <= tolerance) {
            const mixed = a - b + c - d;
            const tx = mixed ? (a - d) / mixed : .5, ty = mixed ? (a - b) / mixed : .5;
            const saddle = [grid.u[i] + tx * (grid.u[i + 1] - grid.u[i]), grid.v[j] + ty * (grid.v[j + 1] - grid.v[j])];
            for (const point of intersections.values()) append(point, saddle);
          } else {
            const pairs = q > 0 ? [[0, 1], [2, 3]] : [[0, 3], [1, 2]];
            for (const [first, second] of pairs) append(intersections.get(first), intersections.get(second));
          }
        }
      }
    }
    return { value: level, segments: Float64Array.from(segments) };
  });
}

export function nearestIndex(axis, coordinate) {
  let lo = 0, hi = axis.length - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (axis[mid] <= coordinate) lo = mid; else hi = mid; }
  return Math.abs(axis[lo] - coordinate) <= Math.abs(axis[hi] - coordinate) ? lo : hi;
}
function cellIndex(axis, coordinate) {
  if (!finite(coordinate) || coordinate < axis[0] || coordinate > axis[axis.length - 1]) return -1;
  let lo = 0, hi = axis.length - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (axis[mid] <= coordinate) lo = mid; else hi = mid; }
  return Math.min(lo, axis.length - 2);
}

export function bilinearVector(grid, u, v, valid = grid.valid) {
  const i = cellIndex(grid.u, u), j = cellIndex(grid.v, v);
  if (i < 0 || j < 0) return null;
  const tx = (u - grid.u[i]) / (grid.u[i + 1] - grid.u[i]);
  const ty = (v - grid.v[j]) / (grid.v[j + 1] - grid.v[j]);
  const indices = [j * grid.nx + i, j * grid.nx + i + 1, (j + 1) * grid.nx + i, (j + 1) * grid.nx + i + 1];
  const weights = [(1 - tx) * (1 - ty), tx * (1 - ty), (1 - tx) * ty, tx * ty];
  const result = [0, 0, 0];
  for (let corner = 0; corner < 4; corner++) {
    if (weights[corner] === 0) continue;
    if (!valid[indices[corner]]) return null;
    for (let component = 0; component < 3; component++) result[component] += grid.vectors[indices[corner] * 3 + component] * weights[corner];
  }
  return result.every(finite) ? result : null;
}

export function nearestProbe(grid, u, v, valid = grid.valid) {
  const b = grid.bounds;
  if (!finite(u) || !finite(v) || u < b.uMin || u > b.uMax || v < b.vMin || v > b.vMax) return null;
  const i = nearestIndex(grid.u, u), j = nearestIndex(grid.v, v), index = j * grid.nx + i;
  if (!valid[index]) return null;
  const vector = Array.from(grid.vectors.slice(index * 3, index * 3 + 3));
  return { index, u_mm: grid.u[i], v_mm: grid.v[j], B_T: vector, magnitude_T: Math.hypot(...vector),
    ...(grid.roi ? { insideROI: Boolean(grid.roi[index]) } : {}) };
}

function inside(grid, point) {
  const b = grid.bounds;
  return point[0] >= b.uMin && point[0] <= b.uMax && point[1] >= b.vMin && point[1] <= b.vMax;
}
function boundaryPoint(grid, a, b) {
  let t = 1;
  const bounds = [[grid.bounds.uMin, grid.bounds.uMax], [grid.bounds.vMin, grid.bounds.vMax]];
  for (let axis = 0; axis < 2; axis++) {
    if (b[axis] < bounds[axis][0]) t = Math.min(t, (bounds[axis][0] - a[axis]) / (b[axis] - a[axis]));
    if (b[axis] > bounds[axis][1]) t = Math.min(t, (bounds[axis][1] - a[axis]) / (b[axis] - a[axis]));
  }
  return [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])];
}

export function traceStreamline(grid, seed, { valid = grid.valid, step = grid.minStep * .65, maxSteps = 1600, direction = 1 } = {}) {
  if (!inside(grid, seed) || !finite(step) || step <= 0) return [];
  const unit = point => {
    const vector = bilinearVector(grid, point[0], point[1], valid);
    if (!vector) return null;
    const u = vector[grid.uComponent], v = vector[grid.vComponent], length = Math.hypot(u, v);
    return length > 0 && finite(length) ? [direction * u / length, direction * v / length] : null;
  };
  if (!unit(seed)) return [];
  const points = [seed.slice()];
  for (let index = 0; index < maxSteps; index++) {
    const point = points[points.length - 1], first = unit(point);
    if (!first) break;
    const midpoint = [point[0] + step * first[0] / 2, point[1] + step * first[1] / 2];
    if (!inside(grid, midpoint)) {
      const end = boundaryPoint(grid, point, [point[0] + step * first[0], point[1] + step * first[1]]);
      if (unit(end) && Math.hypot(end[0] - point[0], end[1] - point[1]) > step * 1e-8) points.push(end);
      break;
    }
    const second = unit(midpoint);
    if (!second) break;
    const next = [point[0] + step * second[0], point[1] + step * second[1]];
    if (!inside(grid, next)) {
      const end = boundaryPoint(grid, point, next);
      if (unit(end) && Math.hypot(end[0] - point[0], end[1] - point[1]) > step * 1e-8) points.push(end);
      break;
    }
    if (!unit(next)) break;
    if (index > 12 && Math.hypot(next[0] - seed[0], next[1] - seed[1]) < step * .65) { points.push(seed.slice()); break; }
    points.push(next);
  }
  return points;
}

export function streamlines(grid, valid = grid.valid, density = 16) {
  const b = grid.bounds, width = b.uMax - b.uMin, height = b.vMax - b.vMin;
  const spacing = Math.max(width, height) / Math.max(4, Math.min(32, density));
  const nx = Math.max(2, Math.ceil(width / spacing)), ny = Math.max(2, Math.ceil(height / spacing));
  const occupancySpacing = spacing * .65, occupied = new Set(), lines = [];
  const key = point => `${Math.floor((point[0] - b.uMin) / occupancySpacing)},${Math.floor((point[1] - b.vMin) / occupancySpacing)}`;
  for (let j = 0; j < ny; j++) {
    for (let i = 0; i < nx; i++) {
      const seed = [b.uMin + (i + .5) * width / nx, b.vMin + (j + .5) * height / ny];
      if (occupied.has(key(seed))) continue;
      const backward = traceStreamline(grid, seed, { valid, direction: -1 });
      const forward = traceStreamline(grid, seed, { valid, direction: 1 });
      const line = backward.reverse().concat(forward.slice(1));
      if (line.length < 4) continue;
      lines.push(line);
      for (const point of line) occupied.add(key(point));
    }
  }
  return lines;
}

export const IMAGE_STYLE_STREAMLINE_SETTINGS = Object.freeze({
  maskSize: 66, minLength: .1, maxLength: 4,
  maxStepsPerDirection: 4096, maxSamples: 2_000_000
});

/**
 * Dense display mode inspired by the archived streamplot's density=2.2.
 * Occupancy and lengths use normalized plot coordinates; integration still
 * follows the physical in-plane B direction. This is a display convention,
 * not a measure of magnetic flux and not an exact Matplotlib reproduction.
 */
export function imageStyleStreamlines(grid, valid = grid.valid) {
  const settings = IMAGE_STYLE_STREAMLINE_SETTINGS, size = settings.maskSize;
  const b = grid.bounds, width = b.uMax - b.uMin, height = b.vMax - b.vMin;
  const occupied = new Int32Array(size * size), lines = [];
  const maxStep = 1 / size, minStep = 1e-7, tolerance = .0015;
  let samplesLeft = settings.maxSamples, candidateId = 0;
  const physical = point => [
    Math.min(b.uMax, Math.max(b.uMin, b.uMin + point[0] * width)),
    Math.min(b.vMax, Math.max(b.vMin, b.vMin + point[1] * height))
  ];
  const inBounds = point => point[0] >= 0 && point[0] <= 1 && point[1] >= 0 && point[1] <= 1;
  const maskCell = point => Math.round(point[1] * (size - 1)) * size + Math.round(point[0] * (size - 1));
  const sample = point => {
    if (!inBounds(point) || samplesLeft-- <= 0) return null;
    const p = physical(point);
    return bilinearVector(grid, p[0], p[1], valid);
  };
  const directionAt = (point, sign) => {
    const vector = sample(point);
    if (!vector) return null;
    const du = vector[grid.uComponent] / width, dv = vector[grid.vComponent] / height;
    const speed = Math.hypot(du, dv);
    return finite(speed) && speed > 0 ? [sign * du / speed, sign * dv / speed] : null;
  };
  const clipBoundary = (a, endpoint) => {
    let fraction = 1;
    for (let axis = 0; axis < 2; axis++) {
      if (endpoint[axis] < 0) fraction = Math.min(fraction, -a[axis] / (endpoint[axis] - a[axis]));
      if (endpoint[axis] > 1) fraction = Math.min(fraction, (1 - a[axis]) / (endpoint[axis] - a[axis]));
    }
    return [0, 1].map(axis => Math.min(1, Math.max(0, a[axis] + fraction * (endpoint[axis] - a[axis]))));
  };

  // Check every crossed saved-grid cell. A large integration step must not
  // jump across a one-column NaN, ROI exclusion, or range-filter gap.
  const segmentValid = (a, endpoint) => {
    const p = physical(a), q = physical(endpoint), splits = [0, 1];
    for (let dimension = 0; dimension < 2; dimension++) {
      const axis = dimension ? grid.v : grid.u, delta = q[dimension] - p[dimension];
      if (delta === 0) continue;
      const first = Math.min(cellIndex(axis, p[dimension]), cellIndex(axis, q[dimension]));
      const last = Math.max(cellIndex(axis, p[dimension]), cellIndex(axis, q[dimension]));
      for (let index = first + 1; index <= last; index++) {
        const t = (axis[index] - p[dimension]) / delta;
        if (t > 0 && t < 1) splits.push(t);
      }
    }
    splits.sort((x, y) => x - y);
    for (let index = 1; index < splits.length; index++) {
      if (splits[index] - splits[index - 1] < 1e-14) continue;
      const t = (splits[index] + splits[index - 1]) / 2;
      if (!sample([a[0] + t * (endpoint[0] - a[0]), a[1] + t * (endpoint[1] - a[1])])) return false;
    }
    return Boolean(sample(endpoint));
  };

  // Intersect a segment with occupancy-cell boundaries rather than recording
  // only its endpoint: even a diagonal step cannot skip an occupied region.
  const crossedMaskCells = (a, endpoint) => {
    const splits = [0, 1];
    for (let axis = 0; axis < 2; axis++) {
      const delta = endpoint[axis] - a[axis];
      if (!delta) continue;
      const first = Math.min(Math.round(a[axis] * (size - 1)), Math.round(endpoint[axis] * (size - 1)));
      const last = Math.max(Math.round(a[axis] * (size - 1)), Math.round(endpoint[axis] * (size - 1)));
      for (let cell = first; cell < last; cell++) {
        const t = ((cell + .5) / (size - 1) - a[axis]) / delta;
        if (t > 0 && t < 1) splits.push(t);
      }
    }
    splits.sort((x, y) => x - y);
    const cells = [];
    const add = point => { const cell = maskCell(point); if (cells.at(-1) !== cell) cells.push(cell); };
    add(a);
    for (let index = 1; index < splits.length; index++) {
      if (splits[index] - splits[index - 1] < 1e-14) continue;
      const t = (splits[index] + splits[index - 1]) / 2;
      add([a[0] + t * (endpoint[0] - a[0]), a[1] + t * (endpoint[1] - a[1])]);
    }
    add(endpoint);
    return cells;
  };

  // Walk rectangular rings, prioritizing the domain boundary before interior
  // seeds. The order is fixed and contains each of the 66×66 seed cells once.
  function* seeds() {
    for (let low = 0, high = size - 1; low <= high; low++, high--) {
      for (let i = low; i <= high; i++) yield [i / (size - 1), low / (size - 1)];
      for (let j = low + 1; j <= high; j++) yield [high / (size - 1), j / (size - 1)];
      if (low === high) continue;
      for (let i = high - 1; i >= low; i--) yield [i / (size - 1), high / (size - 1)];
      for (let j = high - 1; j > low; j--) yield [low / (size - 1), j / (size - 1)];
    }
  }

  for (const seed of seeds()) {
    if (samplesLeft <= 0) break;
    const seedCell = maskCell(seed);
    if (occupied[seedCell] || !directionAt(seed, 1)) continue;
    const owner = ++candidateId, claimed = [seedCell];
    occupied[seedCell] = owner;

    const integrate = sign => {
      const points = [seed.slice()];
      let distance = 0, step = maxStep, currentCell = seedCell;
      const acceptSegment = endpoint => {
        const cells = crossedMaskCells(points.at(-1), endpoint);
        for (const cell of cells) if (cell !== currentCell && occupied[cell]) return false;
        for (const cell of cells) {
          if (!occupied[cell]) { occupied[cell] = owner; claimed.push(cell); }
        }
        currentCell = maskCell(endpoint);
        return true;
      };
      for (let attempt = 0; attempt < settings.maxStepsPerDirection && samplesLeft > 0; attempt++) {
        const point = points.at(-1), first = directionAt(point, sign);
        if (!first || distance >= settings.maxLength / 2) break;
        step = Math.min(step, settings.maxLength / 2 - distance);
        if (step < minStep) break;
        const predictor = [point[0] + step * first[0], point[1] + step * first[1]];
        let next, error = 0, boundary = !inBounds(predictor);
        if (boundary) next = clipBoundary(point, predictor);
        else {
          const second = directionAt(predictor, sign);
          if (!second) { step *= .5; continue; }
          next = [point[0] + step * (first[0] + second[0]) / 2, point[1] + step * (first[1] + second[1]) / 2];
          error = Math.hypot(next[0] - predictor[0], next[1] - predictor[1]);
          if (error > tolerance) { step *= Math.max(.2, .85 * Math.sqrt(tolerance / error)); continue; }
          if (!inBounds(next)) { next = clipBoundary(point, next); boundary = true; }
        }
        const length = Math.hypot(next[0] - point[0], next[1] - point[1]);
        if (length < minStep * .01) break;
        if (!segmentValid(point, next)) { step *= .5; continue; }
        if (!acceptSegment(next)) break;
        points.push(next); distance += length;
        if (boundary) break;
        step = Math.min(maxStep, step * (error ? Math.min(2, .9 * Math.sqrt(tolerance / error)) : 2));
      }
      return { points, distance };
    };

    const backward = integrate(-1), forward = integrate(1);
    if (backward.distance + forward.distance >= settings.minLength) {
      // Reverse the negative-B branch, so every returned segment follows +B.
      const points = backward.points.reverse().concat(forward.points.slice(1));
      if (points.length > 1) lines.push(points.map(physical));
    } else {
      // Rejected short trials must not reserve space and starve later seeds.
      for (const cell of claimed) occupied[cell] = 0;
    }
  }
  return lines;
}
