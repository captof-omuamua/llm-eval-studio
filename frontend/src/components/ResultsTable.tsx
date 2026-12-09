"use client";
import type { ResultFilter, ResultRow } from "@/lib/types";
import { formatMs } from "@/lib/format";
import { expectedText, inputPreview } from "@/lib/display";
import { Chip, EmptyState, SkeletonRows, cx } from "./ui";

const TABS: { id: ResultFilter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "passed", label: "Passed" },
  { id: "failed", label: "Failed" },
  { id: "errors", label: "Errors" },
];

export function ResultsTable({
  items,
  total,
  filter,
  onFilter,
  query,
  onQuery,
  selectedId,
  onSelect,
  loading,
  page,
  pageSize,
  onPage,
}: {
  items: ResultRow[];
  total: number;
  filter: ResultFilter;
  onFilter: (f: ResultFilter) => void;
  query: string;
  onQuery: (q: string) => void;
  selectedId: number | null;
  onSelect: (row: ResultRow) => void;
  loading?: boolean;
  page?: number;
  pageSize?: number;
  onPage?: (p: number) => void;
}) {
  const pages = pageSize ? Math.max(1, Math.ceil(total / pageSize)) : 1;
  return (
    <div data-testid="results-table">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-3 py-2">
        <div role="tablist" className="flex gap-1">
          {TABS.map((t) => (
            <button
              key={t.id}
              role="tab"
              aria-selected={filter === t.id}
              data-testid={`filter-${t.id}`}
              onClick={() => onFilter(t.id)}
              className={cx(
                "rounded-md px-2.5 py-1 text-xs font-medium",
                filter === t.id ? "bg-navy text-white" : "text-slate hover:bg-line/50 hover:text-ink",
              )}
            >
              {t.label}
            </button>
          ))}
        </div>
        <input
          type="search"
          value={query}
          onChange={(e) => onQuery(e.target.value)}
          placeholder="Search input / output…"
          aria-label="Search results"
          data-testid="results-search"
          className="w-56 rounded-md border border-line bg-white px-2.5 py-1 text-xs outline-none focus:border-navy"
        />
      </div>
      {loading && items.length === 0 ? (
        <SkeletonRows rows={8} cols={5} />
      ) : items.length === 0 ? (
        <EmptyState title="No results match" hint="Try another filter or clear the search." />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[820px] text-left text-[13px]">
            <thead>
              <tr className="border-b border-line text-[11px] uppercase tracking-wider text-slate">
                <th className="w-12 px-3 py-2 font-semibold">#</th>
                <th className="px-2 py-2 font-semibold">Input</th>
                <th className="px-2 py-2 font-semibold">Expected</th>
                <th className="px-2 py-2 font-semibold">Output</th>
                <th className="px-2 py-2 font-semibold">Result</th>
                <th className="px-3 py-2 text-right font-semibold">Latency</th>
              </tr>
            </thead>
            <tbody>
              {items.map((r) => (
                <tr
                  key={r.id}
                  data-testid="result-row"
                  data-passed={r.passed}
                  onClick={() => onSelect(r)}
                  className={cx(
                    "cursor-pointer border-b border-line/70 hover:bg-sand-soft/50",
                    selectedId === r.id && "bg-sand-soft",
                  )}
                >
                  <td className="tabular px-3 py-2 text-xs text-slate">{r.idx}</td>
                  <td className="max-w-[260px] truncate px-2 py-2">{inputPreview(r.input, 90)}</td>
                  <td className="max-w-[140px] truncate px-2 py-2 font-mono text-xs">{expectedText(r.expected).replace(/\s+/g, " ")}</td>
                  <td className="max-w-[260px] truncate px-2 py-2 font-mono text-xs">
                    {r.error ? <span className="text-ember">{r.error}</span> : r.output.replace(/\s+/g, " ")}
                  </td>
                  <td className="px-2 py-2">
                    {r.error ? <Chip tone="fail">error</Chip> : r.passed ? <Chip tone="pass">pass</Chip> : <Chip tone="fail">fail</Chip>}
                  </td>
                  <td className="tabular px-3 py-2 text-right text-xs">{formatMs(r.latency_ms)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="flex items-center justify-between px-3 py-2 text-xs text-slate">
        <span data-testid="results-total">{total} result{total === 1 ? "" : "s"}</span>
        {pageSize && onPage && pages > 1 && (
          <div className="flex items-center gap-2">
            <button disabled={(page ?? 0) <= 0} onClick={() => onPage((page ?? 0) - 1)} className="rounded border border-line px-2 py-0.5 disabled:opacity-40">Prev</button>
            <span className="tabular">{(page ?? 0) + 1} / {pages}</span>
            <button disabled={(page ?? 0) >= pages - 1} onClick={() => onPage((page ?? 0) + 1)} className="rounded border border-line px-2 py-0.5 disabled:opacity-40">Next</button>
          </div>
        )}
      </div>
    </div>
  );
}
