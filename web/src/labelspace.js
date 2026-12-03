// Keeping a rate label off the lines of OTHER arrows. Points are on-screen positions sampled along each arrow's path.

/** Does any point lie inside the rectangle (grown by `pad`)? */
export function hitsLine(rect, pts, pad = 3) {
  return pts.some(([x, y]) => x >= rect.left - pad && x <= rect.right + pad && y >= rect.top - pad && y <= rect.bottom + pad);
}

/** The smallest shift [dx, dy] (screen pixels, at most `max` in either direction) that takes the rectangle off every point. Up and down are tried
 *  first at each distance, then left and right (an arrow that is vertical there can only be cleared sideways). [0, 0] when it is already clear,
 *  null when no shift within `max` clears it. */
export function clearShift(rect, pts, { step = 6, max = 90, pad = 3 } = {}) {
  if (!hitsLine(rect, pts, pad)) return [0, 0];
  for (let d = step; d <= max; d += step) {
    for (const [sx, sy] of [[0, -1], [0, 1], [-1, 0], [1, 0]]) {
      const moved = { left: rect.left + sx * d, right: rect.right + sx * d, top: rect.top + sy * d, bottom: rect.bottom + sy * d };
      if (!hitsLine(moved, pts, pad)) return [sx * d, sy * d];
    }
  }
  return null;
}

/** Points along an SVG path, in screen coordinates, one every `every` pixels. */
export function samplePath(path, every = 6) {
  const len = path.getTotalLength();
  const m = path.getScreenCTM();
  if (!m || !Number.isFinite(len)) return [];
  const pts = [];
  for (let l = 0; l <= len; l += every) {
    const p = path.getPointAtLength(l);
    pts.push([m.a * p.x + m.c * p.y + m.e, m.b * p.x + m.d * p.y + m.f]);
  }
  return pts;
}
