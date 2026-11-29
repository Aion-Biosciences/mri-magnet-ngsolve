import test from 'node:test';
import assert from 'node:assert/strict';
import {streamlineArrows} from '../web/field_style.js';

test('image-style arrow is halfway along arc length, independent of vertex density', () => {
  const a = streamlineArrows([[0,0],[1,0],[2,0],[2,8]], true);
  assert.deepEqual(a, [{u:2,v:3,du:0,dv:1}]);
  const subdivided = streamlineArrows([[0,0],[.5,0],[1,0],[2,0],[2,2],[2,4],[2,8]], true);
  assert.deepEqual(subdivided, a);
});

test('image-style arrow follows ordered field direction and skips degenerate lines', () => {
  assert.deepEqual(streamlineArrows([[2,8],[2,0],[0,0]], true), [{u:2,v:3,du:0,dv:-1}]);
  assert.deepEqual(streamlineArrows([[1,1],[1,1]], true), []);
  assert.deepEqual(streamlineArrows([[1,1]], true), []);
});
