import { deltaTone, formatDelta, type Metric, type Tone } from "@/lib/format";
import { cx } from "./ui";

const TONE: Record<Tone, string> = {
  better: "text-navy",
  worse: "text-ember",
  neutral: "text-slate",
};

export function DeltaCard({
  label,
  metric,
  base,
  head,
  delta,
  testId,
}: {
  label: string;
  metric: Metric;
  base: string;
  head: string;
  delta: number;
  testId?: string;
}) {
  const tone = deltaTone(metric, delta);
  const arrow = delta > 0 ? "▲" : delta < 0 ? "▼" : "•";
  return (
    <div data-testid={testId ?? `delta-${metric}`} data-tone={tone} className="rounded-lg border border-line bg-card px-4 py-3">
      <div className="text-[11px] font-semibold uppercase tracking-wider text-slate">{label}</div>
      <div className={cx("tabular mt-1 flex items-baseline gap-1.5 text-xl font-semibold", TONE[tone])}>
        <span aria-hidden className="text-xs">{arrow}</span>
        <span data-testid="delta-value">{formatDelta(delta, metric)}</span>
      </div>
      <div className="tabular mt-0.5 text-xs text-slate">
        {base} → {head}
      </div>
    </div>
  );
}
