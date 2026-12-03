import { describe, expect, it } from "vitest";
import { clearShift, hitsLine } from "./labelspace.js";

const rect = { left: 100, right: 180, top: 100, bottom: 122 };
const horizontalLine = (y, x0 = 0, x1 = 400) => Array.from({ length: (x1 - x0) / 4 + 1 }, (_, k) => [x0 + 4 * k, y]);
const verticalLine = (x, y0 = 0, y1 = 400) => Array.from({ length: (y1 - y0) / 4 + 1 }, (_, k) => [x, y0 + 4 * k]);

describe("labels and the lines of other arrows", () => {
  it("sees a line through the label and ignores a distant one", () => {
    expect(hitsLine(rect, horizontalLine(110))).toBe(true);
    expect(hitsLine(rect, horizontalLine(300))).toBe(false);
    expect(hitsLine(rect, horizontalLine(125))).toBe(true);       // within the padding
  });
  it("needs no shift when the label is clear", () => {
    expect(clearShift(rect, horizontalLine(300))).toEqual([0, 0]);
  });
  it("moves a label off a horizontal line by the smallest vertical step", () => {
    const [dx, dy] = clearShift(rect, horizontalLine(110));
    expect(dx).toBe(0);
    expect(Math.abs(dy)).toBeGreaterThanOrEqual(12); expect(Math.abs(dy)).toBeLessThanOrEqual(30);
    expect(hitsLine({ ...rect, top: rect.top + dy, bottom: rect.bottom + dy }, horizontalLine(110))).toBe(false);
  });
  it("moves a label sideways when the line through it is vertical", () => {
    const [dx, dy] = clearShift(rect, verticalLine(140));
    expect(dy).toBe(0); expect(Math.abs(dx)).toBeGreaterThanOrEqual(40);
    expect(hitsLine({ left: rect.left + dx, right: rect.right + dx, top: rect.top, bottom: rect.bottom }, verticalLine(140))).toBe(false);
  });
  it("gives up (null) when no shift within the limit clears it", () => {
    const wall = [...horizontalLine(110), ...verticalLine(140), ...horizontalLine(0), ...horizontalLine(300)];
    const dense = Array.from({ length: 100 }, (_, k) => horizontalLine(k * 5)).flat();
    expect(clearShift(rect, dense, { max: 30 })).toBeNull();
    expect(wall.length).toBeGreaterThan(0);
  });
});
