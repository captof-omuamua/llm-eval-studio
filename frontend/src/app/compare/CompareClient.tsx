"use client";
import { useMemo } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { useAsync } from "@/lib/hooks";
import type { Change, CompareItem, Run } from "@/lib/types";
import { formatMs, formatPct, formatUsd } from "@/lib/format";
import { expectedText, inputPreview } from "@/lib/display";
import { Card, Chip, EmptyState, ErrorBanner, PageHeader, Skeleton, Stat, cx } from "@/components/ui";
import { DeltaCard } from "@/components/DeltaCard";

const GROUPS: { id: Change; label: string; tone: "fail" | "pass" | "neutral" | "sand" }[] = [
  { id: "regressed", label: "Regressed", tone: "fail" },
  { id: "improved", label: "Improved", tone: "pass" },
  { id: "same_fail", label: "Still failing", tone: "sand" },
  { id: "same_pass", label: "Still passing", tone: "neutral" },
];

function Side({ title, side, tone }: { title: string; side: CompareItem["base"]; tone: "base" | "head" }) {
  return (
    <div className={cx("rounded-md border px-3 py-2", side.passed ? "border-navy/25 bg-navy-soft/50" : "border-ember/35 bg-ember-soft/50")}>
      <div className="mb-1 flex items-center justify-between text-[11px]">
        <span className="font-semibold uppercase tracking-wider text-slate">{title}</span>
        <span className="flex items-center gap-2">
          <span className="tabular text-slate">{formatMs(side.latency_ms)}</span>
          <Chip tone={side.passed ? "pass" : "fail"} testId={`${tone}-verdict`}>{side.passed ? "pass" : "fail"}</Chip>
        </span>
      </div>
      <pre className="max-h-40 overflow-auto whitespace-pre-wrap break-words font-mono text-xs">{side.output}</pre>
    </div>
  );
}

function ItemCard({ it }: { it: CompareItem }) {
  return (
    <details className="group border-b border-line/70 last:border-0" data-testid="compare-item" data-change={it.change}>
      <summary className="flex cursor-pointer list-none items-center gap-3 px-4 py-2 text-[13px] hover:bg-sand-soft/50">
        <span className="tabular w-8 text-xs text-slate">#{it.idx}</span>
        <span className="min-w-0 flex-1 truncate">{inputPreview(it.input, 140)}</span>
        <Chip tone={it.base.passed ? "pass" : "fail"}>{it.base.passed ? "pass" : "fail"}</Chip>
        <span aria-hidden className="text-slate">→</span>
        <Chip tone={it.head.passed ? "pass" : "fail"}>{it.head.passed ? "pass" : "fail"}</Chip>
      </summary>
      <div className="space-y-2 bg-paper/60 px-4 py-3">
        <div className="text-xs text-slate">Expected: <span className="font-mono text-ink">{expectedText(it.expected).replace(/\s+/g, " ")}</span></div>
        <div className="grid gap-3 md:grid-cols-2">
          <Side title="Base" side={it.base} tone="base" />
          <Side title="Head" side={it.head} tone="head" />
        </div>
      </div>
    </details>
  );
}

function RunSelect({ label, value, runs, onChange, testId }: { label: string; value: string; runs: Run[]; onChange: (v: string) => void; testId: string }) {
  return (
    <label className="block min-w-[260px] flex-1">
      <span className="mb-1 block text-xs font-semibold uppercase tracking-wider text-slate">{label}</span>
      <select
        data-testid={testId}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-md border border-line bg-white px-2.5 py-1.5 text-sm outline-none focus:border-navy"
      >
        <option value="">Select a run…</option>
        {runs.map((r) => (
          <option key={r.id} value={r.id}>
            {r.id} · {r.model_display_name || r.model_id} · {r.prompt_id}{r.summary ? ` · ${formatPct(r.summary.pass_rate)}` : ""}
          </option>
        ))}
      </select>
    </label>
  );
}

export function CompareClient() {
  const sp = useSearchParams();
  const router = useRouter();
  const base = sp.get("base") ?? "";
  const head = sp.get("head") ?? "";

  const runs = useAsync(() => api.runs(), []);
  const done = useMemo(() => (runs.data ?? []).filter((r) => r.status === "done"), [runs.data]);
  const baseRun = done.find((r) => r.id === base);
  const headCandidates = baseRun ? done.filter((r) => r.dataset_id === baseRun.dataset_id && r.id !== base) : done.filter((r) => r.id !== base);
  const baseCandidates = done;

  const set = (b: string, h: string) => {
    const p = new URLSearchParams();
    if (b) p.set("base", b);
    if (h) p.set("head", h);
    router.replace(`/compare?${p.toString()}`);
  };

  const cmp = useAsync(() => (base && head ? api.compare(base, head) : Promise.resolve(null)), [base, head]);
  const c = cmp.data;
  const grouped = useMemo(() => {
    const m = new Map<Change, CompareItem[]>();
    for (const it of c?.items ?? []) m.set(it.change, [...(m.get(it.change) ?? []), it]);
    return m;
  }, [c]);

  return (
    <div>
      <PageHeader title="Compare runs" subtitle="Regression diff between two runs on the same dataset." />
      {runs.error && <div className="mb-4"><ErrorBanner message={runs.error} onRetry={runs.reload} /></div>}
      <Card bodyClassName="flex flex-wrap items-end gap-4 p-4" className="mb-5">
        <RunSelect label="Base" testId="select-base" value={base} runs={baseCandidates} onChange={(v) => set(v, v === head ? "" : head)} />
        <RunSelect label="Head" testId="select-head" value={head} runs={headCandidates} onChange={(v) => set(base, v)} />
      </Card>

      {!runs.loading && done.length < 2 && !runs.error && (
        <Card><EmptyState title="Need at least two finished runs" hint="Run the same dataset with two models or prompts, then compare." action={<Link href="/runs/new" className="mt-2 rounded-md bg-ember px-3 py-1.5 text-sm font-medium text-white">New run</Link>} /></Card>
      )}
      {done.length >= 2 && (!base || !head) && <Card><EmptyState title="Pick a base and a head run" hint="Only runs on the same dataset can be compared." /></Card>}
      {cmp.error && <ErrorBanner message={cmp.error} />}
      {cmp.loading && base && head && <div className="grid grid-cols-2 gap-3 md:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-20" />)}</div>}

      {c && (
        <div data-testid="compare-result">
          <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
            <DeltaCard label="Pass rate" metric="pass_rate" delta={c.delta.pass_rate} base={formatPct(c.base.summary?.pass_rate)} head={formatPct(c.head.summary?.pass_rate)} />
            <DeltaCard label="Latency p50" metric="latency_p50_ms" delta={c.delta.latency_p50_ms} base={formatMs(c.base.summary?.latency_ms.p50)} head={formatMs(c.head.summary?.latency_ms.p50)} />
            <DeltaCard label="Latency p95" metric="latency_p95_ms" delta={c.delta.latency_p95_ms} base={formatMs(c.base.summary?.latency_ms.p95)} head={formatMs(c.head.summary?.latency_ms.p95)} />
            <DeltaCard label="Cost" metric="cost_usd" delta={c.delta.cost_usd} base={formatUsd(c.base.summary?.cost_usd)} head={formatUsd(c.head.summary?.cost_usd)} />
          </div>
          <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-4" data-testid="compare-counts">
            <Stat label="Regressed" testId="count-regressed" value={<span className={c.counts.regressed > 0 ? "text-ember" : ""}>{c.counts.regressed}</span>} />
            <Stat label="Improved" testId="count-improved" value={<span className={c.counts.improved > 0 ? "text-navy" : ""}>{c.counts.improved}</span>} />
            <Stat label="Still failing" testId="count-same_fail" value={c.counts.same_fail} />
            <Stat label="Still passing" testId="count-same_pass" value={c.counts.same_pass} />
          </div>
          <div className="mb-4 grid gap-3 text-xs text-slate md:grid-cols-2">
            {[["Base", c.base], ["Head", c.head]].map(([l, r]) => (
              <div key={l as string} className="rounded-md border border-line bg-card px-3 py-2">
                <span className="font-semibold uppercase tracking-wider">{l as string}</span>{" "}
                <Link href={`/runs/${(r as Run).id}`} className="font-medium text-navy hover:underline">{(r as Run).model_display_name}</Link>
                <span className="font-mono"> · {(r as Run).prompt_id} · {(r as Run).id}</span>
              </div>
            ))}
          </div>
          <div className="space-y-4">
            {GROUPS.map((g) => {
              const list = grouped.get(g.id) ?? [];
              if (list.length === 0) return null;
              return (
                <Card
                  key={g.id}
                  testId={`group-${g.id}`}
                  title={<span className="flex items-center gap-2">{g.label} <Chip tone={g.tone}>{list.length}</Chip></span>}
                  bodyClassName="p-0"
                >
                  {list.slice(0, g.id === "same_pass" ? 25 : 200).map((it) => <ItemCard key={it.item_id} it={it} />)}
                  {g.id === "same_pass" && list.length > 25 && <div className="px-4 py-2 text-xs text-slate">Showing first 25 of {list.length}.</div>}
                </Card>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
