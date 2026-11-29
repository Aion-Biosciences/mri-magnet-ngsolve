import test from 'node:test';
import assert from 'node:assert/strict';
import {
  normalizeField, scalarField, displayField, colorAt, contourLevels,
  marchingSquares, bilinearVector, nearestProbe, traceStreamline, streamlines,
  imageStyleStreamlines, IMAGE_STYLE_STREAMLINE_SETTINGS, fieldQuantity
} from '../web/field_math.js';

function data(u, v, vector, extra = {}) {
  return {
    id: 'test', label: 'test field', plane: 'XZ', u_axis: 'x', v_axis: 'z', fixed_axis: 'y', fixed_mm: 0,
    u_mm: u, v_mm: v, shape: [v.length, u.length],
    B_T: v.flatMap((z, j) => u.flatMap((x, i) => vector(x, z, i, j))), mask: null, ...extra
  };
}
function close(actual, expected, tolerance = 1e-10) {
  assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} is not within ${tolerance} of ${expected}`);
}

test('gradient metadata and linear saved norms use T/m on both plane axes, including the normal B component', () => {
  assert.deepEqual(fieldQuantity('gradient'), { label: '断面内 |∇|B||', unit: 'T/m', isGradient: true });
  assert.deepEqual(fieldQuantity('magnitude'), { label: '|B|', unit: 'mT', isGradient: false });
  assert.deepEqual(fieldQuantity('Bz'), { label: 'Bz', unit: 'mT', isGradient: false });
  assert.throws(() => fieldQuantity('toString'), /不正/);
  const grid = normalizeField(data([0, .5, 2, 4], [-1, 0, 2, 3.5], (u, v) => [0, .1 + .002 * u - .003 * v, 0]));
  const gradient = scalarField(grid, 'gradient');
  assert.equal(gradient.unit, 'T/m');
  assert.equal(gradient.isGradient, true);
  assert.equal(gradient.count, grid.count);
  for (const value of gradient.values) close(value, Math.sqrt(13));
  assert.equal(displayField(gradient, 3.5, 3.7, true).count, grid.count);
  assert.ok(scalarField(grid, 'magnitude').min > 80); // Ordinary quantities remain mT.
});

test('constant norm gives zero gradient even when B rotates, and zero-field samples do not require division by the norm', () => {
  const axis = [-2, -1, 0, 1, 2];
  for (const vector of [() => [0, 0, 0], () => [.003, -.004, .012], (u, v) => [.025 * Math.cos(u + .3 * v), .025 * Math.sin(u + .3 * v), 0]]) {
    const gradient = scalarField(normalizeField(data(axis, axis, vector)), 'gradient');
    assert.equal(gradient.count, axis.length ** 2);
    for (const value of gradient.values) close(value, 0, 1e-10);
  }
  const tiny = scalarField(normalizeField(data(axis, axis, (u, v) => [0, 1e-20 * (u * u + v * v), 0])), 'gradient');
  assert.equal(tiny.values[12], 0);
  close(tiny.values[0], Math.hypot(-4e-17, -4e-17), 1e-30);
});

test('nonuniform quadratic norms have exact central and one-sided three-point derivatives including all boundaries', () => {
  const u = [-3, -.8, 0, 1.7, 4], v = [-2, .4, 1, 3];
  const norm = (x, z) => .1 + .003 * x + .004 * z + .002 * x * x + .0015 * x * z + .001 * z * z;
  const grid = normalizeField(data(u, v, (x, z) => [norm(x, z), 0, 0]));
  const gradient = scalarField(grid, 'gradient');
  for (let j = 0; j < v.length; j++) {
    for (let i = 0; i < u.length; i++) {
      const du = (.003 + .004 * u[i] + .0015 * v[j]) * 1000;
      const dv = (.004 + .0015 * u[i] + .002 * v[j]) * 1000;
      close(gradient.values[j * u.length + i], Math.hypot(du, dv));
    }
  }
});

test('two-point axes fall back to a first-order secant rather than inventing extra samples', () => {
  const grid = normalizeField(data([2, 5], [-3, 7], (u, v) => [.1 + .001 * u * u + .002 * v * v, 0, 0]));
  const gradient = scalarField(grid, 'gradient');
  // dB/du secant = 7 T/m and dB/dv secant = 8 T/m at all four points.
  for (const value of gradient.values) close(value, Math.sqrt(113));
});

test('ROI clipping happens after differentiation, preserving gradients at isolated ROI samples', () => {
  const axis = [0, .3, 1, 2.2, 4];
  const source = data(axis, axis, (u, v) => [.1 + .002 * u * u + .003 * v * v, 0, 0], {
    mask: axis.flatMap((v, j) => axis.map((u, i) => i === 2 && j === 2))
  });
  const grid = normalizeField(source), full = scalarField(grid, 'gradient'), clipped = scalarField(grid, 'gradient', true);
  assert.equal(full.count, 25);
  assert.equal(clipped.count, 1);
  close(clipped.values[12], Math.hypot(4, 6));
  assert.equal(clipped.values[12], full.values[12]);
  for (let index = 0; index < clipped.values.length; index++) if (index !== 12) assert.ok(Number.isNaN(clipped.values[index]));
});

test('missing columns never enter gradient stencils; adjacent contiguous one-sided triples or pairs remain usable', () => {
  const u = [0, 1, 2, 3, 4, 5, 6], v = [0, 1, 2, 3];
  for (const holes of [[3], [2, 3]]) {
    const grid = normalizeField(data(u, v, (x, z, i) => holes.includes(i) ? [null, 0, 0]
      : [x < 3 ? 1 + .002 * x + .003 * z : 100 + .004 * x + .003 * z, 0, 0]));
    const gradient = scalarField(grid, 'gradient');
    for (let j = 0; j < v.length; j++) {
      for (let i = 0; i < u.length; i++) {
        if (holes.includes(i)) assert.ok(Number.isNaN(gradient.values[j * u.length + i]));
        else close(gradient.values[j * u.length + i], u[i] < 3 ? Math.sqrt(13) : 5, 1e-8);
      }
    }
  }
  const isolated = normalizeField(data([0, 1, 2, 3, 4], v, (u, z, i) => i === 2 ? [.1 + .001 * z, 0, 0] : [NaN, 0, 0]));
  assert.equal(scalarField(isolated, 'magnitude').count, v.length);
  const unknown = scalarField(isolated, 'gradient');
  assert.equal(unknown.count, 0);
  assert.equal(unknown.min, null);
  assert.ok(Array.from(unknown.values).every(Number.isNaN));
});

test('reversed saved coordinates give the same gradient and computation leaves original vectors and masks intact', () => {
  const u = [-2, -.5, 1, 4], v = [-3, 0, .2, 2];
  const vector = (x, z) => [0, 0, .2 + .001 * x * x + .002 * z * z];
  const ascending = normalizeField(data(u, v, vector));
  const source = data([...u].reverse(), [...v].reverse(), vector, { mask: Array(u.length * v.length).fill(true) });
  const sourceBefore = structuredClone(source), reversed = normalizeField(source);
  const savedVectors = reversed.vectors.slice(), savedMask = reversed.roi.slice(), savedValid = reversed.valid.slice();
  assert.deepEqual(scalarField(reversed, 'gradient').values, scalarField(ascending, 'gradient').values);
  assert.deepEqual(reversed.vectors, savedVectors);
  assert.deepEqual(reversed.roi, savedMask);
  assert.deepEqual(reversed.valid, savedValid);
  assert.deepEqual(source, sourceBefore);
});

test('T values convert once to mT; null and missing vector components remain invalid rather than zero', () => {
  const grid = normalizeField(data([0, 1], [0, 1], (u, v) => u === 1 && v === 1 ? [0.003, null, 0.004] : [0.003, 0, 0.004]));
  const magnitude = scalarField(grid, 'magnitude');
  assert.deepEqual(Array.from(magnitude.values).slice(0, 3), [5, 5, 5]);
  assert.ok(Number.isNaN(magnitude.values[3]));
  assert.equal(magnitude.count, 3);
  assert.equal(scalarField(grid, 'By').values[0], 0);
  assert.ok(Number.isNaN(scalarField(grid, 'Bx').values[3]));
  assert.equal(nearestProbe(grid, 1, 1), null);
  const probe = nearestProbe(grid, 0.1, 0.2);
  assert.deepEqual(probe.B_T, [0.003, 0, 0.004]);
  close(probe.magnitude_T, 0.005);
});

test('descending and nonuniform coordinates keep vectors and ROI mask attached to the original points', () => {
  const grid = normalizeField(data([4, 1, 0], [3, 0], (u, v) => [u / 1000, 0, v / 1000], { mask: [false, true, false, true, false, false] }));
  assert.deepEqual(Array.from(grid.u), [0, 1, 4]);
  assert.deepEqual(Array.from(grid.v), [0, 3]);
  assert.deepEqual(nearestProbe(grid, 4, 0), { index: 2, u_mm: 4, v_mm: 0, B_T: [.004, 0, 0], magnitude_T: .004, insideROI: true });
  assert.equal(nearestProbe(grid, 1, 3).insideROI, true);
  assert.equal(nearestProbe(grid, 0, 0).insideROI, false);
});

test('bilinear interpolation is exact for affine vector fields at interior and boundaries of irregular cells', () => {
  const grid = normalizeField(data([0, 1, 4], [-2, 0, 3], (u, v) => [(2 * u + 3 * v) / 1000, (u - v) / 1000, .01]));
  for (const [u, v] of [[.5, -1], [2.5, 1.5], [4, 3], [0, -2], [1, 0]]) {
    const value = bilinearVector(grid, u, v);
    close(value[0], (2 * u + 3 * v) / 1000);
    close(value[1], (u - v) / 1000);
    close(value[2], .01);
  }
  assert.equal(bilinearVector(grid, 4.00001, 0), null);
  assert.equal(bilinearVector(grid, 0, -2.00001), null);
});

test('interpolation never bridges a missing corner, but an exact valid boundary node remains valid', () => {
  const grid = normalizeField(data([0, 1], [0, 1], (u, v) => u === 1 && v === 1 ? [NaN, 0, 1] : [1, 0, 0]));
  assert.equal(bilinearVector(grid, .5, .5), null);
  assert.deepEqual(bilinearVector(grid, 0, 0), [1, 0, 0]);
  assert.deepEqual(bilinearVector(grid, .5, 0), [1, 0, 0]);
});

test('color scaling clamps without hiding values; filtering and ROI restriction are explicit independent operations', () => {
  const grid = normalizeField(data([0, 1, 2], [0, 1], u => [u / 1000, 0, 0], { mask: [false, true, false, false, true, false] }));
  const scalar = scalarField(grid, 'Bx');
  assert.equal(displayField(scalar, .5, 1.5, false).count, 6);
  const filtered = displayField(scalar, .5, 1.5, true);
  assert.equal(filtered.count, 2);
  assert.ok(Number.isNaN(filtered.values[0]));
  assert.deepEqual(colorAt(-99, .5, 1.5), colorAt(.5, .5, 1.5));
  assert.deepEqual(colorAt(99, .5, 1.5), colorAt(1.5, .5, 1.5));
  assert.deepEqual(colorAt(NaN, 0, 1), [0, 0, 0, 0]);
  assert.deepEqual(colorAt(0, 0, 1), [25, 43, 112, 255]);
  assert.deepEqual(colorAt(1, 0, 1), [232, 93, 63, 255]);
  assert.equal(colorAt(1, 1, 1)[3], 255);
  assert.equal(scalarField(grid, 'Bx', true).count, 2);
  assert.equal(scalarField(normalizeField(data([0, 1], [0, 1], () => [1, 0, 0])), 'Bx', true).count, 0);
  assert.throws(() => displayField(scalar, 2, 1), /上限/);
});

test('marching squares places linear contours at their true physical positions on an irregular grid', () => {
  const grid = normalizeField(data([0, 1, 4], [0, 2, 5], (u, v) => [(u + 2 * v) / 1000, 0, 0]));
  const contour = marchingSquares(grid, scalarField(grid, 'Bx').values, [3])[0];
  assert.ok(contour.segments.length >= 8);
  const vertices = [];
  for (let i = 0; i < contour.segments.length; i += 2) {
    const point = [contour.segments[i], contour.segments[i + 1]];
    close(point[0] + 2 * point[1], 3); vertices.push(point);
  }
  assert.ok(vertices.some(([u, v]) => Math.abs(u) < 1e-12 && Math.abs(v - 1.5) < 1e-12));
  assert.ok(vertices.some(([u, v]) => Math.abs(u - 3) < 1e-12 && Math.abs(v) < 1e-12));
  assert.equal(contourLevels(0, 1, 2).length, 2);
  assert.equal(contourLevels(0, 1, 100).length, 40);
  assert.deepEqual(contourLevels(1, 1), []);
});

test('bilinear saddle contours cross at the saddle; missing cells create no invented contour segments', () => {
  const grid = normalizeField(data([0, 1], [0, 1], (u, v) => [((u === v) ? 1 : -1) / 1000, 0, 0]));
  const saddle = marchingSquares(grid, scalarField(grid, 'Bx').values, [0])[0];
  assert.equal(saddle.segments.length, 16);
  for (let i = 0; i < saddle.segments.length; i += 4) {
    close(saddle.segments[i + 2], .5); close(saddle.segments[i + 3], .5);
  }
  const missing = scalarField(grid, 'Bx').values; missing[0] = NaN;
  assert.equal(marchingSquares(grid, missing, [0])[0].segments.length, 0);
});

test('streamline direction uses the in-plane components and reaches the saved boundary without extrapolation', () => {
  const grid = normalizeField(data([0, 1, 2], [0, 1, 2], () => [.002, 99, 0]));
  const forward = traceStreamline(grid, [1, .6], { step: .13 });
  assert.ok(forward.length > 3);
  for (let i = 1; i < forward.length; i++) {
    assert.ok(forward[i][0] > forward[i - 1][0]); close(forward[i][1], .6);
  }
  close(forward.at(-1)[0], 2);
  close(traceStreamline(grid, [1, .6], { step: .13, direction: -1 }).at(-1)[0], 0);
  const normalOnly = normalizeField(data([0, 1], [0, 1], () => [0, 5, 0]));
  assert.deepEqual(traceStreamline(normalOnly, [.5, .5]), []);
});

test('YZ plane projects By and Bz, preserving the signed field direction', () => {
  const grid = normalizeField(data([0, 1, 2], [0, 1, 2], () => [99, .004, .003], { plane: 'YZ', u_axis: 'y', fixed_axis: 'x' }));
  const line = traceStreamline(grid, [.5, .5], { step: .1 });
  for (let i = 1; i < line.length; i++) {
    assert.ok(line[i][0] > line[i - 1][0]);
    close((line[i][1] - .5) / (line[i][0] - .5), .75);
  }
});

test('RK2 follows a rotating in-plane field in the positive direction with controlled radial error', () => {
  const axis = Array.from({ length: 41 }, (_, i) => -2 + i * .1);
  const grid = normalizeField(data(axis, axis, (u, v) => [-v, 0, u]));
  const line = traceStreamline(grid, [1, 0], { step: .02, maxSteps: 80 });
  assert.ok(line[1][1] > 0);
  for (const [u, v] of line) close(Math.hypot(u, v), 1, .0001);
  assert.ok(line.at(-1)[1] > .99);
});

test('deterministic streamline seeds and point ordering are stable, and masked columns cannot be crossed', () => {
  const grid = normalizeField(data([0, 1, 2, 3, 4, 5, 6], [0, 1, 2], u => u === 3 ? [null, 0, 0] : [1, 0, 0]));
  const one = streamlines(grid, grid.valid, 8), two = streamlines(grid, grid.valid, 8);
  assert.deepEqual(one, two);
  assert.ok(one.length > 0);
  for (const line of one) {
    for (let i = 1; i < line.length; i++) assert.ok(line[i][0] >= line[i - 1][0]);
    assert.ok(line.every(([u]) => u <= 2) || line.every(([u]) => u >= 4));
  }
});

test('image-style occupancy produces distinct dense lines with boundary-first seeds, rather than overlaying the same curves', () => {
  const axis = Array.from({ length: 31 }, (_, i) => i / 30);
  const grid = normalizeField(data(axis, axis, () => [1, 0, 0]));
  const lines = imageStyleStreamlines(grid);
  assert.equal(lines.length, IMAGE_STYLE_STREAMLINE_SETTINGS.maskSize);
  assert.ok(lines.length > streamlines(grid).length * 3);
  assert.equal(new Set(lines.map(line => line[0][1])).size, lines.length);
  close(lines[0][0][0], 0); close(lines[0][0][1], 0);
  for (const line of lines) {
    close(line[0][0], 0); close(line.at(-1)[0], 1);
    for (let i = 1; i < line.length; i++) {
      assert.ok(line[i][0] > line[i - 1][0]);
      close(line[i][1], line[0][1]);
    }
  }
});

test('image-style rotation follows +B and stops at occupied regions without assigning one mask cell to different lines', () => {
  const axis = Array.from({ length: 41 }, (_, i) => -2 + i * .1);
  const grid = normalizeField(data(axis, axis, (u, v) => [-v, 0, u]));
  const lines = imageStyleStreamlines(grid), ownership = new Map();
  const size = IMAGE_STYLE_STREAMLINE_SETTINGS.maskSize;
  assert.ok(lines.length > streamlines(grid).length);
  for (const [lineIndex, line] of lines.entries()) {
    let length = 0;
    for (let i = 0; i < line.length; i++) {
      const [u, v] = line[i];
      assert.ok(u >= -2 && u <= 2 && v >= -2 && v <= 2);
      const key = `${Math.round((u + 2) / 4 * (size - 1))},${Math.round((v + 2) / 4 * (size - 1))}`;
      assert.ok(!ownership.has(key) || ownership.get(key) === lineIndex, 'different lines must not occupy the same spacing cell');
      ownership.set(key, lineIndex);
      if (!i) continue;
      const [a, b] = line[i - 1], du = u - a, dv = v - b;
      assert.ok(du * -(v + b) / 2 + dv * (u + a) / 2 > 0, 'point order must follow the projected positive field');
      length += Math.hypot(du / 4, dv / 4);
    }
    assert.ok(length >= IMAGE_STYLE_STREAMLINE_SETTINGS.minLength - 1e-9);
    assert.ok(length <= IMAGE_STYLE_STREAMLINE_SETTINGS.maxLength + 1e-9);
  }
});

test('image-style density uses axes coordinates while non-square YZ trajectories retain the physical By/Bz direction', () => {
  const u = Array.from({ length: 31 }, (_, i) => i / 3), v = Array.from({ length: 21 }, (_, i) => i / 10);
  const grid = normalizeField(data(u, v, () => [100, 4, 3], { plane: 'YZ', u_axis: 'y', fixed_axis: 'x' }));
  const lines = imageStyleStreamlines(grid);
  assert.ok(lines.length > 10);
  for (const line of lines) {
    for (let i = 1; i < line.length; i++) {
      const du = line[i][0] - line[i - 1][0], dv = line[i][1] - line[i - 1][1];
      assert.ok(du > 0 && dv > 0);
      close(dv / du, .75, 1e-8);
    }
  }
});

test('image-style paths cannot jump across a narrow missing column or a display-filter mask; repeats are deterministic', () => {
  const u = Array.from({ length: 401 }, (_, i) => i / 400), v = Array.from({ length: 11 }, (_, i) => i / 10);
  const grid = normalizeField(data(u, v, (x, z, i) => i === 200 ? [null, x, 0] : [1, x, 0]));
  const before = grid.valid.slice(), lines = imageStyleStreamlines(grid);
  assert.deepEqual(lines, imageStyleStreamlines(grid));
  assert.deepEqual(grid.valid, before);
  assert.ok(lines.some(line => line[0][0] < .5) && lines.some(line => line[0][0] > .5));
  for (const line of lines) assert.ok(line.every(([x]) => x <= .4975 + 1e-10) || line.every(([x]) => x >= .5025 - 1e-10));
  const filtered = displayField(scalarField(grid, 'By'), 0, 450, true);
  const restricted = imageStyleStreamlines(grid, filtered.valid);
  assert.ok(restricted.length > 0);
  for (const line of restricted) assert.ok(line.every(([x]) => x <= .45 + 1e-10));
  assert.deepEqual(imageStyleStreamlines(grid, new Uint8Array(grid.count)), []);
});

test('image-style trials shorter than the minimum length and fields normal to the plane produce no invented lines', () => {
  const axis = Array.from({ length: 101 }, (_, i) => i / 100);
  const grid = normalizeField(data(axis, axis, () => [1, 0, 0], {
    mask: axis.flatMap(() => axis.map(u => u >= .47 && u <= .53))
  }));
  const narrow = displayField(scalarField(grid, 'Bx', true));
  assert.deepEqual(imageStyleStreamlines(grid, narrow.valid), []);
  const normal = normalizeField(data([0, 1], [0, 1], () => [0, 1, 0]));
  assert.deepEqual(imageStyleStreamlines(normal), []);
});
