"use client";
import { useMemo, useState } from "react";
import Link from "next/link";
import type { LeaderboardEntry } from "@/lib/types";
import { histogramBins, niceTicks } from "@/lib/stats";
import { formatMs, formatPct } from "@/lib/format";

/** Pass rate (y) vs p50 latency (x). Dot = model + prompt. */
export function LeaderboardScatter({ entries }: { entries: LeaderboardEntry[] }) {
  const [hover, setHover] = useState<LeaderboardEntry | null>(null);
  const W = 560;
  const H = 260;
  const m = { l: 44, r: 16, t: 14, b: 34 };
  const maxX = Math.max(10, ...entries.map((e) => e.p50_ms)) * 1.1;
  const xTicks = niceTicks(maxX, 4);
  const xMax = xTicks[xTicks.length - 1] || maxX;
  const x = (v: number) => m.l + (v / xMax) * (W - m.l - m.r);
  const y = (v: number) => H - m.b - v * (H - m.t - m.b);
  const palette = ["#1E3C6E", "#E76C28", "#8294A8", "#EBAE7F", "#0B1634"];
  const models = useMemo(() => Array.from(new Set(entries.map((e) => e.model_id))), [entries]);

  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Pass rate versus p50 latency" data-testid="scatter">
        {[0, 0.25, 0.5, 0.75, 1].map((t) => (
          <g key={t}>
            <line x1={m.l} x2={W - m.r} y1={y(t)} y2={y(t)} stroke="#E1D8C7" strokeWidth={1} />
            <text x={m.l - 6} y={y(t) + 3} textAnchor="end" fontSize={10} fill="#8294A8">
              {Math.round(t * 100)}%
            </text>
          </g>
        ))}
        {xTicks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={m.t} y2={H - m.b} stroke="#E1D8C7" strokeDasharray="2 3" />
            <text x={x(t)} y={H - m.b + 14} textAnchor="middle" fontSize={10} fill="#8294A8">
              {formatMs(t)}
            </text>
          </g>
        ))}
        <text x={(W + m.l) / 2} y={H - 4} textAnchor="middle" fontSize={10} fill="#8294A8">
          p50 latency →
        </text>
        {entries.map((e) => {
          const color = palette[models.indexOf(e.model_id) % palette.length];
          return (
            <Link key={`${e.run_id}`} href={`/runs/${e.run_id}`}>
              <circle
                data-testid="scatter-dot"
                cx={x(e.p50_ms)}
                cy={y(e.pass_rate)}
                r={hover?.run_id === e.run_id ? 8 : 6}
                fill={color}
                fillOpacity={0.85}
                stroke="#F6F3EE"
                strokeWidth={1.5}
                onMouseEnter={() => setHover(e)}
                onMouseLeave={() => setHover(null)}
                style={{ cursor: "pointer" }}
              />
            </Link>
          );
        })}
      </svg>
      <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 px-1 text-[11px] text-slate">
        {models.map((id, i) => (
          <span key={id} className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full" style={{ background: palette[i % palette.length] }} />
            {entries.find((e) => e.model_id === id)?.display_name ?? id}
          </span>
        ))}
      </div>
      {hover && (
        <div className="pointer-events-none absolute right-2 top-2 rounded-md border border-line bg-white px-3 py-2 text-xs shadow-sm">
          <div className="font-medium">{hover.display_name}</div>
          <div className="text-slate">{hover.prompt_id}</div>
          <div className="tabular mt-1">
            {formatPct(hover.pass_rate)} pass · p50 {formatMs(hover.p50_ms)} · n={hover.n}
          </div>
        </div>
      )}
    </div>
  );
}

export function LatencyHistogram({ values, p50, p95 }: { values: number[]; p50?: number; p95?: number }) {
  const bins = useMemo(() => histogramBins(values, 24), [values]);
  const W = 1000;
  const H = 190;
  const m = { l: 34, r: 10, t: 10, b: 28 };
  if (bins.length === 0) return <div className="px-4 py-8 text-center text-sm text-slate">No latency data</div>;
  const lo = bins[0].x0;
  const hi = bins[bins.length - 1].x1 || lo + 1;
  const span = hi - lo || 1;
  const maxC = Math.max(...bins.map((b) => b.count));
  const yTicks = niceTicks(maxC, 3);
  const yMax = yTicks[yTicks.length - 1] || maxC;
  const x = (v: number) => m.l + ((v - lo) / span) * (W - m.l - m.r);
  const y = (c: number) => H - m.b - (c / yMax) * (H - m.t - m.b);
  const single = bins.length === 1;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Latency histogram" data-testid="histogram">
      {yTicks.map((t) => (
        <g key={t}>
          <line x1={m.l} x2={W - m.r} y1={y(t)} y2={y(t)} stroke="#E1D8C7" />
          <text x={m.l - 6} y={y(t) + 3} textAnchor="end" fontSize={10} fill="#8294A8">{t}</text>
        </g>
      ))}
      {bins.map((b, i) => (
        <rect
          key={i}
          x={single ? m.l + 4 : x(b.x0) + 0.5}
          width={single ? W - m.l - m.r - 8 : Math.max(1, x(b.x1) - x(b.x0) - 1)}
          y={y(b.count)}
          height={Math.max(0, H - m.b - y(b.count))}
          fill="#1E3C6E"
          fillOpacity={0.85}
        >
          <title>{`${formatMs(b.x0)}–${formatMs(b.x1)}: ${b.count}`}</title>
        </rect>
      ))}
      {[
        { v: p50, label: "p50", color: "#EBAE7F" },
        { v: p95, label: "p95", color: "#E76C28" },
      ].map(
        (mk) =>
          mk.v != null &&
          !single && (
            <g key={mk.label}>
              <line x1={x(mk.v)} x2={x(mk.v)} y1={m.t} y2={H - m.b} stroke={mk.color} strokeWidth={1.5} strokeDasharray="4 3" />
              <text x={x(mk.v) + 3} y={m.t + 8} fontSize={10} fill={mk.color === "#EBAE7F" ? "#0B1634" : mk.color}>
                {mk.label}
              </text>
            </g>
          ),
      )}
      <text x={m.l} y={H - 8} fontSize={10} fill="#8294A8">{formatMs(lo)}</text>
      <text x={W - m.r} y={H - 8} textAnchor="end" fontSize={10} fill="#8294A8">{formatMs(hi)}</text>
    </svg>
  );
}
