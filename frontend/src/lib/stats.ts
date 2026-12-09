export interface Bin {
  x0: number;
  x1: number;
  count: number;
}

/** Linear-interpolated percentile (p in 0..100). Returns NaN for empty input. */
export function percentile(values: number[], p: number): number {
  if (values.length === 0) return NaN;
  const sorted = [...values].sort((a, b) => a - b);
  if (sorted.length === 1) return sorted[0];
  const clamped = Math.min(100, Math.max(0, p));
  const rank = (clamped / 100) * (sorted.length - 1);
  const lo = Math.floor(rank);
  const hi = Math.ceil(rank);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (rank - lo);
}

export function mean(values: number[]): number {
  if (values.length === 0) return NaN;
  return values.reduce((a, b) => a + b, 0) / values.length;
}

/** Equal-width histogram. The max value falls into the last bin. */
export function histogramBins(values: number[], binCount = 20): Bin[] {
  const finite = values.filter((v) => Number.isFinite(v));
  if (finite.length === 0 || binCount < 1) return [];
  const min = Math.min(...finite);
  const max = Math.max(...finite);
  if (min === max) return [{ x0: min, x1: max, count: finite.length }];
  const width = (max - min) / binCount;
  const bins: Bin[] = Array.from({ length: binCount }, (_, i) => ({
    x0: min + i * width,
    x1: min + (i + 1) * width,
    count: 0,
  }));
  for (const v of finite) {
    const i = Math.min(binCount - 1, Math.floor((v - min) / width));
    bins[i].count += 1;
  }
  return bins;
}

/** "Nice" tick values for an axis from 0..max. */
export function niceTicks(max: number, target = 4): number[] {
  if (!(max > 0)) return [0];
  const rough = max / target;
  const mag = Math.pow(10, Math.floor(Math.log10(rough)));
  const norm = rough / mag;
  const step = (norm <= 1.5 ? 1 : norm <= 3 ? 2 : norm <= 7 ? 5 : 10) * mag;
  const ticks: number[] = [];
  for (let v = 0; ; v += step) {
    ticks.push(Number(v.toFixed(10)));
    if (v >= max - 1e-9) break;
  }
  return ticks;
}
