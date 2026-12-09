import { describe, expect, it } from "vitest";
import { histogramBins, mean, niceTicks, percentile } from "@/lib/stats";

describe("percentile", () => {
  it("interpolates", () => {
    const v = [1, 2, 3, 4, 5];
    expect(percentile(v, 0)).toBe(1);
    expect(percentile(v, 50)).toBe(3);
    expect(percentile(v, 100)).toBe(5);
    expect(percentile([1, 2, 3, 4], 50)).toBe(2.5);
    expect(percentile(v, 95)).toBeCloseTo(4.8);
  });
  it("is order independent and does not mutate", () => {
    const v = [5, 1, 3];
    expect(percentile(v, 50)).toBe(3);
    expect(v).toEqual([5, 1, 3]);
  });
  it("handles edge cases", () => {
    expect(percentile([], 50)).toBeNaN();
    expect(percentile([7], 99)).toBe(7);
    expect(percentile([1, 2], 150)).toBe(2);
    expect(percentile([1, 2], -5)).toBe(1);
  });
});

describe("mean", () => {
  it("averages", () => {
    expect(mean([1, 2, 3])).toBe(2);
    expect(mean([])).toBeNaN();
  });
});

describe("histogramBins", () => {
  it("bins into equal widths and keeps every value", () => {
    const values = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10];
    const bins = histogramBins(values, 5);
    expect(bins).toHaveLength(5);
    expect(bins.reduce((a, b) => a + b.count, 0)).toBe(values.length);
    expect(bins[0].x0).toBe(0);
    expect(bins[4].x1).toBeCloseTo(10);
  });
  it("puts the max in the last bin", () => {
    const bins = histogramBins([0, 10], 2);
    expect(bins.map((b) => b.count)).toEqual([1, 1]);
  });
  it("handles identical values with one bin", () => {
    expect(histogramBins([5, 5, 5], 10)).toEqual([{ x0: 5, x1: 5, count: 3 }]);
  });
  it("handles empty, NaN and bad bin counts", () => {
    expect(histogramBins([])).toEqual([]);
    expect(histogramBins([NaN, Infinity])).toEqual([]);
    expect(histogramBins([1, 2], 0)).toEqual([]);
  });
});

describe("niceTicks", () => {
  it("produces round ticks covering max", () => {
    const t = niceTicks(87, 4);
    expect(t[0]).toBe(0);
    expect(t[t.length - 1]).toBeGreaterThanOrEqual(87);
    expect(t).toEqual([0, 20, 40, 60, 80, 100]);
  });
  it("handles zero", () => expect(niceTicks(0)).toEqual([0]));
});
