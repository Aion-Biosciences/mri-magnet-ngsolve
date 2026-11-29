import test from 'node:test';
import assert from 'node:assert/strict';

import {axisSeries} from '../web/charts.js';
import {bodyBounds, geometryParts} from '../web/scene.js';

test('saved canonical field series wins over historical p4 series and converts T to mT', () => {
  const series = axisSeries({
    x_key: 'z_mm',
    series: {
      z_mm: [35, 36],
      p4_magnitude_T: [0.9, 0.8],
      magnitude_T: [0.028, 0.0615],
    },
  }, 'magnitude');
  assert.equal(series.ykey, 'magnitude_T');
  assert.equal(series.unit, 'mT');
  assert.deepEqual(series.points, [[35, 28], [36, 61.5]]);
});

test('CSV row input already in mT keeps its units and signed components', () => {
  const series = axisSeries({
    x_key: 'z_mm',
    columns: ['z_mm', 'Bx_mT'],
    rows: [[10, -15.5], [11, 0], [12, 18.25]],
  }, 'Bx');
  assert.equal(series.unit, 'mT');
  assert.deepEqual(series.points, [[10, -15.5], [11, 0], [12, 18.25]]);
});

test('missing samples stay missing and absent vector components are not replaced with zero', () => {
  const saved = axisSeries({series: {
    z_mm: [1, 2, 3], Bz_T: [0.02, null, 0.03],
  }}, 'Bz');
  assert.deepEqual(saved.points, [[1, 20], [2, null], [3, 30]]);

  const complete = axisSeries({series: {
    z_mm: [1, 2], Bx_T: [0.03, 0.03], By_T: [0.04, null], Bz_T: [0, 0],
  }}, 'magnitude');
  assert.deepEqual(complete.points, [[1, 50], [2, null]]);

  const incomplete = axisSeries({series: {
    z_mm: [1], Bx_T: [0.03], Bz_T: [0.04],
  }}, 'magnitude');
  assert.deepEqual(incomplete.points, [[1, null]]);
  assert.equal(axisSeries({series: {z_mm: [1], Bx_T: [0.03]}}, 'By'), null);
});

test('local field gradient remains T/m and uses the canonical saved gradient', () => {
  const series = axisSeries({series: {
    z_mm: [35, 36, 37],
    p4_direct_gradient_T_m: [8, 9, 10],
    gradient_T_m: [-0.125, null, 0.25],
  }}, 'gradient');
  assert.equal(series.unit, 'T/m');
  assert.equal(series.label, 'd|B|/dz');
  assert.deepEqual(series.points, [[35, -0.125], [36, null], [37, 0.25]]);
});

test('prism physical bounds preserve sub-Float32 position differences', () => {
  const x = 8.30000001234567;
  const body = {geometry: {
    kind: 'prism',
    vertices_mm: [[x, 1.23456789123], [x + 5, 1.23456789123],
      [x + 5, 6.23456789123], [x, 6.23456789123]],
    y_interval_mm: [-29.123456789, -17.123456789],
  }};
  const before = JSON.stringify(body);
  const bounds = bodyBounds(body);
  assert.equal(bounds.min.x, x);
  assert.notEqual(bounds.min.x, Math.fround(x));
  assert.equal(bounds.min.y, -29.123456789);
  assert.equal(bounds.max.z, 6.23456789123);
  assert.equal(JSON.stringify(body), before);
});

test('cylinder bounds use the analytic radius, independent of display tessellation', () => {
  const x = 17.123456789123, z = 9.876543219876, radius = 2.345678912345;
  const bounds = bodyBounds({geometry: {
    kind: 'cylinder', center_xz_mm: [x, z], radius_mm: radius,
    y_interval_mm: [-30.111111111, 30.222222222],
  }});
  assert.deepEqual(bounds.min.toArray(), [x - radius, -30.111111111, z - radius]);
  assert.deepEqual(bounds.max.toArray(), [x + radius, 30.222222222, z + radius]);
  assert.notEqual(bounds.max.x, Math.fround(x + radius));
});

test('nested yoke unions retain exact arc and prism extents including vertical offset', () => {
  const offset = 0.123456789123;
  const geometry = {
    kind: 'union',
    parts: [{kind: 'union', parts: [{
      kind: 'arc_support', radius_mm: 30, thickness_mm: 11.5,
      alpha_rad: 16 * Math.PI / 180, pivot_x_mm: -20, side: -1,
      z_offset_mm: offset, y_interval_mm: [-35, 35],
    }]}, {
      kind: 'prism', vertices_mm: [[-20, -11.5 + offset], [20.123456789, -11.5 + offset],
        [20.123456789, offset], [-20, offset]],
      y_interval_mm: [-35.0123456789, 35],
    }],
  };
  const bounds = bodyBounds({geometry});
  assert.equal(bounds.min.x, -20 - 30 * Math.cos(16 * Math.PI / 180));
  assert.equal(bounds.max.x, 20.123456789);
  assert.equal(bounds.min.y, -35.0123456789);
  assert.equal(bounds.min.z, offset - 11.5);
  assert.equal(bounds.max.z, offset);
  assert.notEqual(bounds.max.z, Math.fround(offset));
});

test('inward circular supports include the outer bulge and raised support in physical and displayed bounds', () => {
  for (const side of [-1, 1]) {
    const geometry = {kind: 'arc_support', radius_mm: 20, thickness_mm: 8,
      alpha_rad: -Math.PI / 6, pivot_x_mm: side * 15, side,
      z_offset_mm: 2.5, y_interval_mm: [-4, 6]};
    const bounds = bodyBounds({geometry});
    assert.equal(bounds.min.x, side === -1 ? -35 : 15);
    assert.equal(bounds.max.x, side === -1 ? -15 : 35);
    assert.ok(Math.abs(bounds.max.z - 12.5) < 1e-12);
    assert.equal(bounds.min.z, -5.5);
    const [mesh] = geometryParts(geometry);
    mesh.computeBoundingBox();
    assert.ok(Math.abs(mesh.boundingBox.max.z - 12.5) < 1e-6);
    // Display tessellation may slightly under-estimate the exact circle apex.
    const displayedEdge = side === 1 ? mesh.boundingBox.max.x : mesh.boundingBox.min.x;
    assert.ok(Math.abs(displayedEdge - side * 35) < .001);
    mesh.dispose();
  }
});
