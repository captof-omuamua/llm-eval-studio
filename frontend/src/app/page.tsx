"use client";
import { useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, isActiveStatus } from "@/lib/api";
import { useAsync } from "@/lib/hooks";
import { formatMs, formatPct } from "@/lib/format";
import { Button, Card, ErrorBanner, PageHeader, SkeletonRows, Skeleton, Stat } from "@/components/ui";
import { RunsTable } from "@/components/RunsTable";
import { LeaderboardScatter } from "@/components/Charts";

export default function RunsPage() {
  const router = useRouter();
  const [selected, setSelected] = useState<string[]>([]);
  const [dsId, setDsId] = useState<string | null>(null);

  const runs = useAsync(() => api.runs(), [], {
    pollMs: 2000,
    shouldPoll: (d) => !!d?.some((r) => isActiveStatus(r.status)),
  });
  const datasets = useAsync(() => api.datasets(), []);
  const models = useAsync(() => api.models(), []);
  const activeDs = dsId ?? datasets.data?.[0]?.id ?? null;
  const leaderboard = useAsync(() => (activeDs ? api.leaderboard(activeDs) : Promise.resolve([])), [activeDs]);

  const kpi = useMemo(() => {
    const list = runs.data ?? [];
    const done = list.filter((r) => r.summary);
    const best = done.reduce<number | null>((b, r) => (b == null || r.summary!.pass_rate > b ? r.summary!.pass_rate : b), null);
    return { total: list.length, models: new Set(list.map((r) => r.model_id)).size, best };
  }, [runs.data]);

  const toggle = (id: string) =>
    setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : s.length < 2 ? [...s, id] : s));

  const error = runs.error ?? datasets.error;

  return (
    <div>
      <PageHeader
        title="Runs"
        subtitle="Every prompt × model evaluation, newest first."
        right={
          <>
            <Button
              variant="primary"
              data-testid="compare-button"
              disabled={selected.length !== 2}
              onClick={() => router.push(`/compare?base=${selected[0]}&head=${selected[1]}`)}
            >
              Compare{selected.length ? ` (${selected.length}/2)` : ""}
            </Button>
            <Link href="/runs/new" className="rounded-md border border-ember bg-ember px-3 py-1.5 text-sm font-medium text-white hover:brightness-95">
              New run
            </Link>
          </>
        }
      />
      {error && <div className="mb-4"><ErrorBanner message={error} onRetry={() => { runs.reload(); datasets.reload(); }} /></div>}

      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4" data-testid="kpi-strip">
        <Stat label="Runs" value={runs.loading ? <Skeleton className="h-6 w-10" /> : kpi.total} testId="kpi-runs" />
        <Stat label="Models used" value={runs.loading ? <Skeleton className="h-6 w-10" /> : kpi.models} sub={models.data ? `${models.data.filter((m) => m.available).length} available` : undefined} />
        <Stat label="Best pass rate" value={runs.loading ? <Skeleton className="h-6 w-16" /> : kpi.best == null ? "—" : formatPct(kpi.best)} testId="kpi-best" />
        <Stat label="Datasets" value={datasets.loading ? <Skeleton className="h-6 w-10" /> : datasets.data?.length ?? "—"} testId="kpi-datasets" />
      </div>

      <div className="mb-5 grid gap-5 lg:grid-cols-5">
        <Card
          className="lg:col-span-3"
          title="Leaderboard · pass rate vs p50 latency"
          right={
            <select
              aria-label="Dataset"
              value={activeDs ?? ""}
              onChange={(e) => setDsId(e.target.value)}
              data-testid="leaderboard-dataset"
              className="rounded border border-line bg-white px-2 py-0.5 text-xs"
            >
              {datasets.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
          }
          bodyClassName="p-3"
        >
          {leaderboard.loading || datasets.loading ? (
            <Skeleton className="h-60 w-full" />
          ) : leaderboard.data && leaderboard.data.length > 0 ? (
            <LeaderboardScatter entries={leaderboard.data} />
          ) : (
            <div className="px-4 py-16 text-center text-sm text-slate">No finished runs for this dataset yet.</div>
          )}
        </Card>
        <Card className="lg:col-span-2" title="Best per model · prompt" bodyClassName="p-0">
          {leaderboard.loading ? (
            <SkeletonRows rows={4} cols={3} />
          ) : (
            <table className="w-full text-left text-[13px]" data-testid="leaderboard-table">
              <tbody>
                {(leaderboard.data ?? []).slice(0, 8).map((e) => (
                  <tr key={e.run_id} className="border-b border-line/70 last:border-0">
                    <td className="px-3 py-2">
                      <Link href={`/runs/${e.run_id}`} className="font-medium text-navy hover:underline">{e.display_name}</Link>
                      <div className="font-mono text-[10px] text-slate">{e.prompt_id}</div>
                    </td>
                    <td className="tabular px-2 py-2 text-right font-medium">{formatPct(e.pass_rate)}</td>
                    <td className="tabular px-3 py-2 text-right text-xs text-slate">{formatMs(e.p50_ms)}</td>
                  </tr>
                ))}
                {(leaderboard.data ?? []).length === 0 && (
                  <tr><td className="px-3 py-8 text-center text-sm text-slate">Nothing to rank yet.</td></tr>
                )}
              </tbody>
            </table>
          )}
        </Card>
      </div>

      <Card title="All runs" bodyClassName="p-0" testId="runs-card">
        {runs.loading ? <SkeletonRows rows={6} cols={8} /> : <RunsTable runs={runs.data ?? []} selected={selected} onToggle={toggle} />}
      </Card>
    </div>
  );
}
