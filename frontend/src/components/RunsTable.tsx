"use client";
import Link from "next/link";
import type { Run } from "@/lib/types";
import { formatDateTime, formatInr, formatMs, formatNumber, formatUsd } from "@/lib/format";
import { PassBar, StatusChip, EmptyState, cx } from "./ui";

export function RunsTable({
  runs,
  selected,
  onToggle,
}: {
  runs: Run[];
  selected: string[];
  onToggle: (id: string) => void;
}) {
  if (runs.length === 0) {
    return (
      <EmptyState
        title="No runs yet — start one"
        hint="Pick a dataset, a prompt and a model; results, traces and metrics show up here."
        action={
          <Link href="/runs/new" className="mt-2 rounded-md bg-ember px-3 py-1.5 text-sm font-medium text-white">
            New run
          </Link>
        }
      />
    );
  }
  const firstDataset = runs.find((r) => selected.includes(r.id))?.dataset_id;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[940px] text-left text-[13px]" data-testid="runs-table">
        <thead>
          <tr className="border-b border-line text-[11px] uppercase tracking-wider text-slate">
            <th className="w-8 px-3 py-2" />
            <th className="px-2 py-2 font-semibold">Status</th>
            <th className="px-2 py-2 font-semibold">Model</th>
            <th className="px-2 py-2 font-semibold">Prompt</th>
            <th className="px-2 py-2 font-semibold">Dataset</th>
            <th className="px-2 py-2 font-semibold">Pass rate</th>
            <th className="px-2 py-2 text-right font-semibold">p50 / p95</th>
            <th className="px-2 py-2 text-right font-semibold">tok/s</th>
            <th className="px-2 py-2 text-right font-semibold">Cost / energy</th>
            <th className="px-3 py-2 text-right font-semibold">Created</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((r) => {
            const s = r.summary;
            const disabled = !selected.includes(r.id) && selected.length >= 2;
            const wrongDs = firstDataset && firstDataset !== r.dataset_id && !selected.includes(r.id);
            return (
              <tr key={r.id} data-testid="run-row" data-run-id={r.id} className="border-b border-line/70 hover:bg-sand-soft/50">
                <td className="px-3 py-2">
                  <input
                    type="checkbox"
                    aria-label={`Select run ${r.id} for comparison`}
                    data-testid="run-select"
                    checked={selected.includes(r.id)}
                    disabled={disabled || !!wrongDs || r.status !== "done"}
                    title={wrongDs ? "Compare needs runs on the same dataset" : r.status !== "done" ? "Only finished runs can be compared" : undefined}
                    onChange={() => onToggle(r.id)}
                    className="h-3.5 w-3.5 accent-navy"
                  />
                </td>
                <td className="px-2 py-2"><StatusChip status={r.status} /></td>
                <td className="px-2 py-2">
                  <Link href={`/runs/${r.id}`} className="font-medium text-navy hover:underline" data-testid="run-link">
                    {r.model_display_name || r.model_id}
                  </Link>
                  <div className="font-mono text-[10px] text-slate">{r.id}</div>
                </td>
                <td className="px-2 py-2 font-mono text-xs">{r.prompt_id}</td>
                <td className="px-2 py-2 font-mono text-xs">{r.dataset_id}</td>
                <td className="px-2 py-2">
                  {s ? <PassBar value={s.pass_rate} /> : (
                    <span className="tabular text-xs text-slate">{r.progress.done}/{r.progress.total || "?"}</span>
                  )}
                </td>
                <td className="tabular px-2 py-2 text-right text-xs">
                  {s ? `${formatMs(s.latency_ms.p50)} / ${formatMs(s.latency_ms.p95)}` : "—"}
                </td>
                <td className="tabular px-2 py-2 text-right text-xs">{s ? formatNumber(s.tokens_per_s, 1) : "—"}</td>
                <td className={cx("tabular px-2 py-2 text-right text-xs")}>
                  {s ? (s.cost_usd > 0 ? formatUsd(s.cost_usd) : s.energy_wh != null ? `${formatInr(s.energy_cost_inr)}` : "$0") : "—"}
                </td>
                <td className="tabular px-3 py-2 text-right text-xs text-slate">{formatDateTime(r.created_at)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
