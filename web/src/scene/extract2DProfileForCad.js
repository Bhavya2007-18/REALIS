// Pure 2D Draft -> `/api/cad/extrude_2d` Payload Builder (Stage 3 2D/3D CAD Parity).
// Converts selected 2D closed profile (rect / circle / polygon) + automatically detected
// interior 2D circles into SI metres using `pixelsPerMetre` (default 1000 px/m = 1 mm/px).

import { DEFAULT_PIXELS_PER_METRE } from './units.js';

function boundsOfDraft(obj) {
  if (!obj) return null;
  if (obj.type === 'rect') {
    const x = Number(obj.x ?? 0);
    const y = Number(obj.y ?? 0);
    const w = Math.abs(Number(obj.width ?? 0));
    const h = Math.abs(Number(obj.height ?? 0));
    return { minX: x, maxX: x + w, minY: y, maxY: y + h, cx: x + w / 2, cy: y + h / 2, w, h };
  }
  if (obj.type === 'circle') {
    const cx = Number(obj.cx ?? 0);
    const cy = Number(obj.cy ?? 0);
    const r = Math.abs(Number(obj.r ?? 0));
    return { minX: cx - r, maxX: cx + r, minY: cy - r, maxY: cy + r, cx, cy, r };
  }
  if (obj.type === 'polygon' && Number.isFinite(obj.cx) && Number.isFinite(obj.cy) && Number.isFinite(obj.r)) {
    const cx = Number(obj.cx);
    const cy = Number(obj.cy);
    const r = Math.abs(Number(obj.r));
    return { minX: cx - r, maxX: cx + r, minY: cy - r, maxY: cy + r, cx, cy, r };
  }
  return null;
}

/**
 * Build `/api/cad/extrude_2d` payload from a primary closed 2D shape and all other 2D shapes.
 * Any `circle` strictly contained within the outer profile becomes a subtracted through-bore.
 */
export function buildExtrude2DPayload(outerObj, allObjects = [], {
  thicknessMm = 12,
  pixelsPerMetre = DEFAULT_PIXELS_PER_METRE,
} = {}) {
  const b = boundsOfDraft(outerObj);
  if (!b) {
    return { ok: false, error: 'Select a closed 2D Rectangle, Circle, or Polygon to extrude.' };
  }
  const scale = pixelsPerMetre > 0 ? pixelsPerMetre : DEFAULT_PIXELS_PER_METRE;
  const toM = (px) => px / scale;

  let outer_profile;
  if (outerObj.type === 'rect') {
    outer_profile = {
      kind: 'rect',
      width_m: toM(b.w),
      height_m: toM(b.h),
      center_m: [0.0, 0.0],
    };
  } else if (outerObj.type === 'circle') {
    outer_profile = {
      kind: 'circle',
      radius_m: toM(b.r),
      center_m: [0.0, 0.0],
    };
  } else if (outerObj.type === 'polygon') {
    const sides = Math.max(3, Number(outerObj.sides ?? 6));
    const pts = [];
    for (let i = 0; i < sides; i++) {
      const ang = (2 * Math.PI * i) / sides - Math.PI / 2;
      pts.push([toM(b.r * Math.cos(ang)), toM(b.r * Math.sin(ang))]);
    }
    outer_profile = { kind: 'polygon', closed: true, points_m: pts };
  } else {
    return { ok: false, error: `Unsupported 2D profile type "${outerObj.type}".` };
  }

  // Automatically detect interior circles strictly inside the outer profile as through-bores
  const interior_circles = [];
  for (const candidate of allObjects) {
    if (!candidate || candidate.id === outerObj.id || candidate.type !== 'circle') continue;
    const cb = boundsOfDraft(candidate);
    if (!cb || cb.r <= 0) continue;

    let inside = false;
    if (outerObj.type === 'rect') {
      inside =
        cb.cx - cb.r > b.minX &&
        cb.cx + cb.r < b.maxX &&
        cb.cy - cb.r > b.minY &&
        cb.cy + cb.r < b.maxY;
    } else if (outerObj.type === 'circle') {
      const dist = Math.hypot(cb.cx - b.cx, cb.cy - b.cy);
      inside = dist + cb.r < b.r;
    } else if (outerObj.type === 'polygon') {
      const sides = Math.max(3, Number(outerObj.sides ?? 6));
      const inradius = b.r * Math.cos(Math.PI / sides);
      const dist = Math.hypot(cb.cx - b.cx, cb.cy - b.cy);
      inside = dist + cb.r < inradius;
    }

    if (inside) {
      interior_circles.push({
        name: candidate.name || `bore_${interior_circles.length}`,
        center_m: [toM(cb.cx - b.cx), toM(-(cb.cy - b.cy))],
        radius_m: toM(cb.r),
      });
    }
  }

  return {
    ok: true,
    payload: {
      outer_profile,
      interior_circles,
      thickness_m: Math.max(0.0005, Number(thicknessMm) / 1000.0),
    },
  };
}
