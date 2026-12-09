export type Metric =
  | "pass_rate"
  | "latency_p50_ms"
  | "latency_p95_ms"
  | "latency_ms"
  | "cost_usd"
  | "energy_wh"
  | "tokens_out"
  | "tokens_per_s";
export type Tone = "better" | "worse" | "neutral";

const DASH = "—";

export function formatMs(ms: number | null | undefined): string {
  if (ms == null || Number.isNaN(ms)) return DASH;
  if (ms < 1) return "<1 ms";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  if (ms < 60_000) return `${(ms / 1000).toFixed(ms < 10_000 ? 2 : 1)} s`;
  const m = Math.floor(ms / 60_000);
  const s = Math.round((ms % 60_000) / 1000);
  return `${m}m ${s}s`;
}

export function formatPct(v: number | null | undefined, digits = 1): string {
  if (v == null || Number.isNaN(v)) return DASH;
  return `${(v * 100).toFixed(digits)}%`;
}

export function formatUsd(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return DASH;
  if (v === 0) return "$0";
  if (Math.abs(v) < 0.01) return `$${v.toFixed(4)}`;
  return `$${v.toFixed(2)}`;
}

export function formatNumber(v: number | null | undefined, digits = 0): string {
  if (v == null || Number.isNaN(v)) return DASH;
  return v.toLocaleString("en-US", { maximumFractionDigits: digits, minimumFractionDigits: digits });
}

export function formatTokens(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return DASH;
  if (Math.abs(v) >= 1_000_000) return `${(v / 1_000_000).toFixed(2)}M`;
  if (Math.abs(v) >= 10_000) return `${(v / 1000).toFixed(1)}k`;
  return Math.round(v).toLocaleString("en-US");
}

export function formatEnergy(wh: number | null | undefined): string {
  if (wh == null || Number.isNaN(wh)) return DASH;
  if (wh < 0.01) return `${(wh * 1000).toFixed(1)} mWh`;
  return `${wh.toFixed(wh < 10 ? 2 : 1)} Wh`;
}

export function formatInr(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return DASH;
  return `₹${v < 1 ? v.toFixed(3) : v.toFixed(2)}`;
}

function metricKind(metric: Metric): "pct" | "ms" | "usd" | "count" | "wh" {
  switch (metric) {
    case "pass_rate":
      return "pct";
    case "latency_p50_ms":
    case "latency_p95_ms":
    case "latency_ms":
      return "ms";
    case "cost_usd":
      return "usd";
    case "energy_wh":
      return "wh";
    default:
      return "count";
  }
}

/** Signed delta with unit, e.g. +7.0 pp, -120 ms, +$0.0123, -500 tok. */
export function formatDelta(delta: number | null | undefined, metric: Metric = "pass_rate"): string {
  if (delta == null || Number.isNaN(delta)) return DASH;
  const sign = delta > 0 ? "+" : delta < 0 ? "−" : "±";
  const abs = Math.abs(delta);
  switch (metricKind(metric)) {
    case "pct":
      return `${sign}${(abs * 100).toFixed(1)} pp`;
    case "ms":
      return `${sign}${formatMs(abs)}`;
    case "usd":
      return `${sign}${formatUsd(abs)}`;
    case "wh":
      return `${sign}${formatEnergy(abs)}`;
    default:
      return `${sign}${Math.round(abs).toLocaleString("en-US")}${metric === "tokens_out" ? " tok" : ""}`;
  }
}

const HIGHER_IS_BETTER: Metric[] = ["pass_rate", "tokens_per_s"];

/** Direction-aware tone: lower latency/cost/energy is better, higher pass rate is better. */
export function deltaTone(metric: Metric, delta: number | null | undefined, epsilon = 1e-9): Tone {
  if (delta == null || Number.isNaN(delta) || Math.abs(delta) <= epsilon) return "neutral";
  const higherBetter = HIGHER_IS_BETTER.includes(metric);
  if (metric === "tokens_out") return "neutral";
  return delta > 0 === higherBetter ? "better" : "worse";
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return DASH;
  const d = new Date(iso.endsWith("Z") || /[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function formatDuration(s: number | null | undefined): string {
  if (s == null || Number.isNaN(s)) return DASH;
  return formatMs(s * 1000);
}

export function truncate(s: string, n: number): string {
  return s.length > n ? `${s.slice(0, n - 1)}…` : s;
}

export function stringifyValue(v: unknown): string {
  if (typeof v === "string") return v;
  return JSON.stringify(v, null, 2);
}
