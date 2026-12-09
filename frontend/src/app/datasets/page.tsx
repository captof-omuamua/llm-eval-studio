"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAsync } from "@/lib/hooks";
import { Card, Chip, EmptyState, ErrorBanner, PageHeader, SkeletonRows, cx } from "@/components/ui";
import { expectedText, inputPreview } from "@/lib/display";

export default function DatasetsPage() {
  const datasets = useAsync(() => api.datasets(), []);
  const [sel, setSel] = useState<string | null>(null);
  const [page, setPage] = useState(0);
  const PAGE = 15;
  const id = sel ?? datasets.data?.[0]?.id ?? null;
  const items = useAsync(() => (id ? api.datasetItems(id, page * PAGE, PAGE) : Promise.resolve(null)), [id, page]);
  const prompts = useAsync(() => (id ? api.prompts(id) : Promise.resolve([])), [id]);
  const ds = datasets.data?.find((d) => d.id === id);

  return (
    <div>
      <PageHeader title="Datasets" subtitle="Built-in evaluation sets and the prompt templates that run on them." />
      {datasets.error && <ErrorBanner message={datasets.error} onRetry={datasets.reload} />}
      <div className="grid gap-5 lg:grid-cols-[280px_1fr]">
        <div className="space-y-2" data-testid="dataset-list">
          {datasets.loading && <SkeletonRows rows={3} cols={1} />}
          {datasets.data?.map((d) => (
            <button
              key={d.id}
              data-testid="dataset-card"
              onClick={() => { setSel(d.id); setPage(0); }}
              className={cx("w-full rounded-lg border bg-card px-4 py-3 text-left", d.id === id ? "border-navy ring-1 ring-navy" : "border-line hover:border-slate")}
            >
              <div className="flex items-center justify-between">
                <span className="font-medium">{d.name}</span>
                <span className="tabular text-xs text-slate">{d.size}</span>
              </div>
              <div className="font-mono text-[10px] text-slate">{d.id}</div>
              <div className="mt-0.5 line-clamp-2 text-xs text-slate">{d.description}</div>
              <div className="mt-2 flex flex-wrap gap-1">
                <Chip tone="sand">{d.task_type}</Chip>
                {d.default_scorers.map((s) => <Chip key={s}>{s}</Chip>)}
              </div>
            </button>
          ))}
        </div>
        <div className="space-y-5">
          {ds && (
            <Card title={`Items · ${ds.id}`} bodyClassName="p-0" testId="dataset-items">
              {items.loading ? <SkeletonRows rows={6} cols={3} /> : items.data && items.data.items.length > 0 ? (
                <>
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[560px] text-left text-[13px]">
                      <thead><tr className="border-b border-line text-[11px] uppercase tracking-wider text-slate">
                        <th className="w-12 px-3 py-2">#</th><th className="px-2 py-2">Input</th><th className="px-2 py-2">Expected</th>
                      </tr></thead>
                      <tbody>
                        {items.data.items.map((it) => (
                          <tr key={it.id} className="border-b border-line/70">
                            <td className="tabular px-3 py-2 text-xs text-slate">{it.idx}</td>
                            <td className="max-w-[420px] truncate px-2 py-2" title={inputPreview(it.input, 600)}>{inputPreview(it.input, 140)}</td>
                            <td className="max-w-[200px] truncate px-2 py-2 font-mono text-xs">{expectedText(it.expected).replace(/\s+/g, " ")}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <div className="flex items-center justify-between px-3 py-2 text-xs text-slate">
                    <span>{items.data.total} items</span>
                    <div className="flex items-center gap-2">
                      <button disabled={page === 0} onClick={() => setPage(page - 1)} className="rounded border border-line px-2 py-0.5 disabled:opacity-40">Prev</button>
                      <span className="tabular">{page + 1} / {Math.max(1, Math.ceil(items.data.total / PAGE))}</span>
                      <button disabled={(page + 1) * PAGE >= items.data.total} onClick={() => setPage(page + 1)} className="rounded border border-line px-2 py-0.5 disabled:opacity-40">Next</button>
                    </div>
                  </div>
                </>
              ) : <EmptyState title="No items" />}
            </Card>
          )}
          {ds && (
            <Card title="Prompts" bodyClassName="divide-y divide-line" testId="dataset-prompts">
              {prompts.loading && <SkeletonRows rows={2} cols={1} />}
              {prompts.data?.map((p) => (
                <div key={p.id} className="space-y-1.5 p-4">
                  <div className="flex items-center gap-2">
                    <span className="font-medium">{p.name}</span>
                    <Chip>v{p.version}</Chip>
                    <span className="font-mono text-[11px] text-slate">{p.id}</span>
                  </div>
                  {p.notes && <div className="text-xs text-slate">{p.notes}</div>}
                  <pre className="max-h-48 overflow-auto whitespace-pre-wrap rounded-md border border-line bg-paper px-3 py-2 font-mono text-xs">{p.system ? `[system]\n${p.system}\n\n[user]\n` : ""}{p.template}</pre>
                </div>
              ))}
              {prompts.data?.length === 0 && <EmptyState title="No prompts for this dataset" />}
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
