"use client";
import { use, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, isActiveStatus } from "@/lib/api";
import { useAsync, useDebounced } from "@/lib/hooks";
import type { ResultFilter, ResultRow, Run } from "@/lib/types";
import { formatDateTime, formatDuration, formatEnergy, formatInr, formatMs, formatNumber, formatPct, formatTokens, formatUsd } from "@/lib/format";
import { Button, Card, ErrorBanner, PageHeader, PassBar, Skeleton, Stat, StatusChip } from "@/components/ui";
import { LatencyHistogram } from "@/components/Charts";
import { ResultsTable } from "@/components/ResultsTable";
import { TraceDrawer } from "@/components/TraceDrawer";

const PAGE = 25;

function RunSummaryCards({ run }: { run: Run }) {
  const s = run.summary;
  if (!s) return null;
  return (
    <div className="mb-5 space-y-3" data-testid="summary-cards">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-6">
        <Stat label="Pass rate" testId="stat-pass-rate" value={formatPct(s.pass_rate)} sub={`${s.n} items · ${s.n_errors} errors`} />
        {Object.entries(s.scores).map(([name, v]) => (
          <Stat key={name} label={name} testId={`stat-score-${name}`} value={formatPct(v.mean)} sub={`pass ${formatPct(v.pass_rate)}`} />
        ))}
        <Stat label="Latency p50" value={formatMs(s.latency_ms.p50)} sub={`mean ${formatMs(s.latency_ms.mean)}`} />
        <Stat label="Latency p95" value={formatMs(s.latency_ms.p95)} />
        <Stat label="Throughput" value={`${formatNumber(s.tokens_per_s, 1)} tok/s`} sub={`${formatTokens(s.tokens_in)} in · ${formatTokens(s.tokens_out)} out`} />
        <Stat label="Cost" value={formatUsd(s.cost_usd)} sub={`wall ${formatDuration(s.wall_s)}`} />
        {s.energy_wh != null && <Stat label="Energy" value={formatEnergy(s.energy_wh)} sub={formatInr(s.energy_cost_inr)} />}
        {s.judge_agreement && (
          <Stat
            label="Judge agreement"
            testId="stat-judge-agreement"
            value={formatPct(s.judge_agreement.agree)}
            sub={`κ ${s.judge_agreement.kappa.toFixed(2)} vs ${s.judge_agreement.vs}`}
          />
        )}
      </div>
    </div>
  );
}

export default function RunPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const run = useAsync(() => api.run(id), [id], {
    pollMs: 1000,
    shouldPoll: (r) => r == null || isActiveStatus(r.status),
  });
  const r = run.data;
  const active = r ? isActiveStatus(r.status) : false;

  const [filter, setFilter] = useState<ResultFilter>("all");
  const [q, setQ] = useState("");
  const dq = useDebounced(q, 250);
  const [page, setPage] = useState(0);
  const [selected, setSelected] = useState<ResultRow | null>(null);

  const status = r?.status;
  const doneCount = r?.progress.done ?? 0;
  const results = useAsync(
    () => api.results(id, { filter, q: dq, offset: page * PAGE, limit: PAGE }),
    [id, filter, dq, page, status, active ? 0 : 1],
    { pollMs: 2000, shouldPoll: () => status === "running" || status === "judging" },
  );
  void doneCount;

  // all results for the histogram, loaded once finished
  const all = useAsync(
    async () => {
      if (status !== "done" && status !== "cancelled" && status !== "failed") return null;
      const out: ResultRow[] = [];
      for (let off = 0; off < 5000; off += 100) {
        const p = await api.results(id, { offset: off, limit: 100 });
        out.push(...p.items);
        if (out.length >= p.total || p.items.length === 0) break;
      }
      return out;
    },
    [id, status],
  );

  const items = results.data?.items ?? [];
  const selIdx = selected ? items.findIndex((i) => i.id === selected.id) : -1;
  const trace = useAsync(() => (selected ? api.trace(selected.id) : Promise.resolve(null)), [selected?.id]);

  async function cancel() {
    await api.cancelRun(id);
    run.reload();
  }
  async function remove() {
    if (!confirm("Delete this run and its results?")) return;
    await api.deleteRun(id);
    router.push("/");
  }

  const pct = r && r.progress.total > 0 ? r.progress.done / r.progress.total : r?.status === "done" ? 1 : 0;

  return (
    <div>
      <div className="mb-3 text-xs text-slate"><Link href="/" className="hover:text-ink">Runs</Link> / <span className="font-mono">{id}</span></div>
      {run.error && <div className="mb-4"><ErrorBanner message={run.error} onRetry={run.reload} /></div>}
      {!r && run.loading && <Skeleton className="mb-5 h-16 w-full" />}
      {r && (
        <>
          <PageHeader
            title={
              <span className="flex items-center gap-3">
                <span data-testid="run-title">{r.model_display_name || r.model_id}</span>
                <StatusChip status={r.status} />
              </span>
            }
            subtitle={
              <span className="font-mono text-xs">
                {r.dataset_id} · {r.prompt_id} · {r.scorers.join(", ")}{r.judge_model_id ? ` · judge ${r.judge_model_id}` : ""} · {formatDateTime(r.created_at)}
              </span>
            }
            right={
              <>
                {active && <Button onClick={cancel} data-testid="cancel-run">Cancel</Button>}
                {r.status === "done" && (
                  <Link href={`/compare?base=${r.id}`} className="rounded-md border border-line bg-white px-3 py-1.5 text-sm font-medium hover:border-navy">Compare…</Link>
                )}
                <Button variant="ghost" onClick={remove}>Delete</Button>
              </>
            }
          />

          {(active || r.status === "queued") && (
            <div className="mb-5 rounded-lg border border-line bg-card px-4 py-3" data-testid="run-progress">
              <div className="mb-1.5 flex justify-between text-xs">
                <span className="font-medium capitalize">{r.status}{r.status === "judging" ? " — scoring with judge" : ""}</span>
                <span className="tabular text-slate" data-testid="progress-count">{r.progress.done} / {r.progress.total || "…"}</span>
              </div>
              <div className="h-2 overflow-hidden rounded-full bg-line">
                <div className="h-full rounded-full bg-navy transition-all duration-500" style={{ width: `${Math.round(pct * 100)}%` }} />
              </div>
            </div>
          )}
          {r.error && <div className="mb-5"><ErrorBanner message={`Run ${r.status}: ${r.error}`} /></div>}
          {r.status === "done" && r.summary && (
            <div className="mb-3 flex items-center gap-3" data-testid="pass-rate-headline">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate">Pass rate</span>
              <PassBar value={r.summary.pass_rate} width="w-56" />
            </div>
          )}
          <RunSummaryCards run={r} />

          {r.status === "done" && (
            <Card title="Latency distribution" className="mb-5" bodyClassName="p-3">
              {all.loading || !all.data ? <Skeleton className="h-40 w-full" /> : (
                <LatencyHistogram values={all.data.filter((x) => !x.error).map((x) => x.latency_ms)} p50={r.summary?.latency_ms.p50} p95={r.summary?.latency_ms.p95} />
              )}
            </Card>
          )}

          <Card title="Results" bodyClassName="p-0">
            {results.error && <div className="p-3"><ErrorBanner message={results.error} onRetry={results.reload} /></div>}
            <ResultsTable
              items={items}
              total={results.data?.total ?? 0}
              filter={filter}
              onFilter={(f) => { setFilter(f); setPage(0); }}
              query={q}
              onQuery={(v) => { setQ(v); setPage(0); }}
              selectedId={selected?.id ?? null}
              onSelect={setSelected}
              loading={results.loading}
              page={page}
              pageSize={PAGE}
              onPage={setPage}
            />
          </Card>

          {selected && (
            <TraceDrawer
              row={selected}
              trace={trace.loading ? null : (trace.data?.trace ?? null)}
              loading={trace.loading}
              error={trace.error}
              onClose={() => setSelected(null)}
              onPrev={selIdx > 0 ? () => setSelected(items[selIdx - 1]) : undefined}
              onNext={selIdx >= 0 && selIdx < items.length - 1 ? () => setSelected(items[selIdx + 1]) : undefined}
            />
          )}
        </>
      )}
    </div>
  );
}
