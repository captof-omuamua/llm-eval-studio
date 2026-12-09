import { describe, expect, it } from "vitest";
import {
  deltaTone,
  formatDelta,
  formatEnergy,
  formatMs,
  formatNumber,
  formatPct,
  formatTokens,
  formatUsd,
  truncate,
} from "@/lib/format";

describe("formatMs", () => {
  it("handles sub-ms, ms, seconds and minutes", () => {
    expect(formatMs(0.4)).toBe("<1 ms");
    expect(formatMs(760)).toBe("760 ms");
    expect(formatMs(1400)).toBe("1.40 s");
    expect(formatMs(12_340)).toBe("12.3 s");
    expect(formatMs(125_000)).toBe("2m 5s");
  });
  it("returns a dash for missing values", () => {
    expect(formatMs(null)).toBe("—");
    expect(formatMs(undefined)).toBe("—");
    expect(formatMs(NaN)).toBe("—");
  });
});

describe("formatPct", () => {
  it("formats fractions", () => {
    expect(formatPct(0.62)).toBe("62.0%");
    expect(formatPct(1)).toBe("100.0%");
    expect(formatPct(0.12345, 2)).toBe("12.35%");
    expect(formatPct(0, 0)).toBe("0%");
  });
  it("dashes missing", () => expect(formatPct(null)).toBe("—"));
});

describe("formatUsd / tokens / energy / number", () => {
  it("formats currency", () => {
    expect(formatUsd(0)).toBe("$0");
    expect(formatUsd(0.00123)).toBe("$0.0012");
    expect(formatUsd(1.234)).toBe("$1.23");
  });
  it("formats tokens", () => {
    expect(formatTokens(950)).toBe("950");
    expect(formatTokens(12_500)).toBe("12.5k");
    expect(formatTokens(2_500_000)).toBe("2.50M");
  });
  it("formats energy", () => {
    expect(formatEnergy(1.9)).toBe("1.90 Wh");
    expect(formatEnergy(0.004)).toBe("4.0 mWh");
    expect(formatEnergy(null)).toBe("—");
  });
  it("formats numbers", () => {
    expect(formatNumber(1234.5, 1)).toBe("1,234.5");
    expect(formatNumber(undefined)).toBe("—");
  });
  it("truncates", () => {
    expect(truncate("abcdef", 4)).toBe("abc…");
    expect(truncate("abc", 4)).toBe("abc");
  });
});

describe("formatDelta", () => {
  it("shows signed percentage points for pass rate", () => {
    expect(formatDelta(0.07, "pass_rate")).toBe("+7.0 pp");
    expect(formatDelta(-0.125, "pass_rate")).toBe("−12.5 pp");
    expect(formatDelta(0, "pass_rate")).toBe("±0.0 pp");
  });
  it("shows signed durations", () => {
    expect(formatDelta(-120, "latency_p50_ms")).toBe("−120 ms");
    expect(formatDelta(1500, "latency_p95_ms")).toBe("+1.50 s");
  });
  it("shows signed cost and tokens", () => {
    expect(formatDelta(0.0123, "cost_usd")).toBe("+$0.01");
    expect(formatDelta(-500, "tokens_out")).toBe("−500 tok");
  });
  it("dashes missing", () => expect(formatDelta(null, "pass_rate")).toBe("—"));
});

describe("deltaTone", () => {
  it("higher pass rate is better", () => {
    expect(deltaTone("pass_rate", 0.05)).toBe("better");
    expect(deltaTone("pass_rate", -0.05)).toBe("worse");
  });
  it("lower latency is better", () => {
    expect(deltaTone("latency_p50_ms", -100)).toBe("better");
    expect(deltaTone("latency_p95_ms", 100)).toBe("worse");
  });
  it("lower cost and energy are better", () => {
    expect(deltaTone("cost_usd", -0.01)).toBe("better");
    expect(deltaTone("cost_usd", 0.01)).toBe("worse");
    expect(deltaTone("energy_wh", 1)).toBe("worse");
  });
  it("higher throughput is better", () => {
    expect(deltaTone("tokens_per_s", 10)).toBe("better");
  });
  it("zero, null and token counts are neutral", () => {
    expect(deltaTone("pass_rate", 0)).toBe("neutral");
    expect(deltaTone("cost_usd", null)).toBe("neutral");
    expect(deltaTone("tokens_out", 300)).toBe("neutral");
  });
});
