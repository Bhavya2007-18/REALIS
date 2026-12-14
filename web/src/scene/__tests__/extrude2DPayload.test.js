// 2D Draft -> `/api/cad/extrude_2d` Payload Builder Tests.
// Run with: cd web && node --test src/scene/__tests__/extrude2DPayload.test.js

import test from 'node:test';
import assert from 'node:assert/strict';

import { buildExtrude2DPayload } from '../extract2DProfileForCad.js';

test('buildExtrude2DPayload converts rect + interior circles into SI metres at 1000 px/m', () => {
  // 200 mm x 30 mm rect at 1000 px/m = 200 px x 30 px
  const rect = { id: 'r1', type: 'rect', x: 0, y: 0, width: 200, height: 30 };
  const bigHole = { id: 'c1', type: 'circle', name: 'big_end_bore', cx: 25, cy: 15, r: 10 };
  const smallHole = { id: 'c2', type: 'circle', name: 'small_end_bore', cx: 175, cy: 15, r: 6 };
  const outsideHole = { id: 'c3', type: 'circle', name: 'outside', cx: 300, cy: 15, r: 5 };

  const res = buildExtrude2DPayload(rect, [rect, bigHole, smallHole, outsideHole], { thicknessMm: 10 });
  assert.equal(res.ok, true);
  assert.equal(res.payload.outer_profile.kind, 'rect');
  assert.equal(res.payload.outer_profile.width_m, 0.2);
  assert.equal(res.payload.outer_profile.height_m, 0.03);
  assert.equal(res.payload.thickness_m, 0.01);
  assert.equal(res.payload.interior_circles.length, 2);
  assert.equal(res.payload.interior_circles[0].name, 'big_end_bore');
  assert.equal(res.payload.interior_circles[0].center_m[0], -0.075);
  assert.equal(res.payload.interior_circles[0].radius_m, 0.01);
  assert.equal(res.payload.interior_circles[1].name, 'small_end_bore');
  assert.equal(res.payload.interior_circles[1].center_m[0], 0.075);
  assert.equal(res.payload.interior_circles[1].radius_m, 0.006);
});

test('buildExtrude2DPayload rejects missing or unsupported draft shapes cleanly', () => {
  const res = buildExtrude2DPayload(null, []);
  assert.equal(res.ok, false);
  assert.ok(res.error);
});

test('buildExtrude2DPayload uses polygon inradius for interior bore containment', () => {
  // Hexagon r=100px has inradius = 100*cos(pi/6) ~= 86.6px
  const hex = { id: 'p1', type: 'polygon', cx: 0, cy: 0, r: 100, sides: 6 };
  const innerBore = { id: 'c_in', type: 'circle', name: 'center_bore', cx: 0, cy: 0, r: 20 };
  const protrudingBore = { id: 'c_edge', type: 'circle', name: 'edge_bore', cx: 75, cy: 0, r: 15 }; // 75+15=90 > 86.6

  const res = buildExtrude2DPayload(hex, [hex, innerBore, protrudingBore], { thicknessMm: 10 });
  assert.equal(res.ok, true);
  assert.equal(res.payload.outer_profile.kind, 'polygon');
  assert.equal(res.payload.interior_circles.length, 1);
  assert.equal(res.payload.interior_circles[0].name, 'center_bore');
});
