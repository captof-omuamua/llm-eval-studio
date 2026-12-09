"use client";
import { useEffect, useState } from "react";
import type { ResultRow, Trace, TraceMessage } from "@/lib/types";
import { formatMs, formatUsd } from "@/lib/format";
import { expectedText } from "@/lib/display";
import { Chip, CopyButton, ErrorBanner, Skeleton, cx } from "./ui";

function Bubble({ m }: { m: TraceMessage }) {
  const style =
    m.role === "system"
      ? "border-line bg-paper text-slate"
      : m.role === "user"
        ? "border-navy/20 bg-navy-soft text-ink"
        : "border-sand bg-sand-soft text-ink";
  return (
    <div data-testid={`msg-${m.role}`} className={cx("rounded-md border px-3 py-2", style)}>
      <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate">{m.role}</div>
      <pre className="whitespace-pre-wrap break-words font-mono text-xs leading-relaxed">{m.content}</pre>
    </div>
  );
}

function JsonBlock({ title, value, testId }: { title: string; value: unknown; testId: string }) {
  const [open, setOpen] = useState(false);
  const text = JSON.stringify(value, null, 2);
  return (
    <div className="rounded-md border border-line" data-testid={testId}>
      <div className="flex items-center justify-between px-3 py-1.5">
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="flex items-center gap-1.5 text-xs font-medium text-ink"
        >
          <span aria-hidden className={cx("inline-block text-[9px] transition-transform", open && "rotate-90")}>▶</span>
          {title}
        </button>
        <CopyButton text={text} />
      </div>
      {open && (
        <pre className="max-h-72 overflow-auto border-t border-line bg-ink px-3 py-2 font-mono text-[11px] leading-relaxed text-paper">
          {text}
        </pre>
      )}
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-2">
      <h3 className="text-[11px] font-semibold uppercase tracking-wider text-slate">{title}</h3>
      {children}
    </section>
  );
}

export function TraceDrawer({
  row,
  trace,
  loading,
  error,
  onClose,
  onPrev,
  onNext,
}: {
  row: ResultRow;
  trace: Trace | null;
  loading?: boolean;
  error?: string | null;
  onClose: () => void;
  onPrev?: () => void;
  onNext?: () => void;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA")) return;
      if (e.key === "Escape") onClose();
      else if (e.key === "j") onNext?.();
      else if (e.key === "k") onPrev?.();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, onNext, onPrev]);

  const timings = trace?.timings;
  const judge = trace?.judge;
  const verdictOk = judge?.verdict === "correct";

  return (
    <div className="fixed inset-0 z-40 flex justify-end" data-testid="trace-drawer-root">
      <div className="absolute inset-0 bg-ink/30" onClick={onClose} aria-hidden />
      <aside
        role="dialog"
        aria-label={`Trace for item ${row.idx}`}
        data-testid="trace-drawer"
        className="drawer-in relative flex h-full w-full max-w-[880px] flex-col border-l border-line bg-card shadow-xl"
      >
        <header className="flex items-center justify-between gap-3 border-b border-line px-5 py-3">
          <div className="flex items-center gap-3">
            <h2 className="text-sm font-semibold">Item #{row.idx}</h2>
            {row.error ? <Chip tone="fail">error</Chip> : row.passed ? <Chip tone="pass" testId="trace-verdict">passed</Chip> : <Chip tone="fail" testId="trace-verdict">failed</Chip>}
          </div>
          <div className="flex items-center gap-2 text-xs text-slate">
            <span className="hidden sm:inline"><kbd className="rounded border border-line px-1">j</kbd>/<kbd className="rounded border border-line px-1">k</kbd> next/prev · <kbd className="rounded border border-line px-1">esc</kbd> close</span>
            <button onClick={onPrev} disabled={!onPrev} aria-label="Previous result" className="rounded border border-line px-2 py-0.5 disabled:opacity-40">↑</button>
            <button onClick={onNext} disabled={!onNext} aria-label="Next result" className="rounded border border-line px-2 py-0.5 disabled:opacity-40">↓</button>
            <button onClick={onClose} aria-label="Close trace" data-testid="trace-close" className="rounded border border-line px-2 py-0.5 hover:border-navy">✕</button>
          </div>
        </header>

        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-4">
          {row.error && (
            <div className="rounded-md border border-ember/40 bg-ember-soft px-3 py-2 font-mono text-xs text-ember">{row.error}</div>
          )}

          <Section title="Expected vs output">
            <div className="grid gap-3 md:grid-cols-2">
              <div>
                <div className="mb-1 text-xs text-slate">Expected</div>
                <pre data-testid="trace-expected" className="min-h-12 whitespace-pre-wrap break-words rounded-md border border-line bg-paper px-3 py-2 font-mono text-xs">{expectedText(row.expected)}</pre>
              </div>
              <div>
                <div className="mb-1 text-xs text-slate">Output</div>
                <pre data-testid="trace-output" className={cx("min-h-12 whitespace-pre-wrap break-words rounded-md border px-3 py-2 font-mono text-xs", row.passed ? "border-navy/30 bg-navy-soft/60" : "border-ember/40 bg-ember-soft/60")}>{row.output}</pre>
              </div>
            </div>
          </Section>

          <Section title="Scorers">
            <div className="flex flex-wrap gap-2" data-testid="scorer-chips">
              {Object.entries(row.scores).length === 0 && <span className="text-xs text-slate">No scores</span>}
              {Object.entries(row.scores).map(([name, s]) => (
                <Chip key={name} tone={s.passed ? "pass" : "fail"} testId={`scorer-${name}`} title={s.detail}>
                  <span aria-hidden>{s.passed ? "✓" : "✗"}</span>
                  {name} · {s.score.toFixed(2)}
                  {s.detail && <span className="font-normal opacity-80"> — {s.detail.length > 60 ? `${s.detail.slice(0, 59)}…` : s.detail}</span>}
                </Chip>
              ))}
            </div>
          </Section>

          <Section title="Timings">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4" data-testid="trace-timings">
              {[
                ["Latency", formatMs(row.latency_ms)],
                ["TTFT", formatMs(timings?.ttft_ms ?? null)],
                ["Tokens in", row.tokens_in.toLocaleString("en-US")],
                ["Tokens out", row.tokens_out.toLocaleString("en-US")],
              ].map(([k, v]) => (
                <div key={k} className="rounded-md border border-line px-3 py-1.5">
                  <div className="text-[10px] uppercase tracking-wider text-slate">{k}</div>
                  <div className="tabular text-sm font-medium">{v}</div>
                </div>
              ))}
            </div>
            {row.cost_usd > 0 && <div className="text-xs text-slate">Cost {formatUsd(row.cost_usd)}</div>}
          </Section>

          {loading && (
            <div className="space-y-2" data-testid="trace-loading">
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-24 w-full" />
            </div>
          )}
          {error && <ErrorBanner message={error} />}

          {trace && (
            <>
              <Section title="Conversation">
                <div className="space-y-2" data-testid="trace-messages">
                  {trace.messages.map((m, i) => <Bubble key={i} m={m} />)}
                  <Bubble m={{ role: "assistant", content: row.output }} />
                </div>
              </Section>

              {judge && (
                <Section title="LLM judge">
                  <div data-testid="judge-section" className="space-y-2 rounded-md border border-sand bg-sand-soft/50 px-3 py-2.5">
                    <div className="flex items-center gap-2">
                      <Chip tone={verdictOk ? "pass" : "fail"} testId="judge-verdict">{judge.verdict}</Chip>
                    </div>
                    <p data-testid="judge-reasoning" className="whitespace-pre-wrap text-sm">{judge.reasoning}</p>
                    <JsonBlock title="Judge raw response" value={judge.response_raw} testId="judge-raw" />
                  </div>
                </Section>
              )}

              <Section title="Raw">
                <JsonBlock title="Request JSON" value={trace.request} testId="raw-request" />
                <JsonBlock title="Response JSON" value={trace.response_raw} testId="raw-response" />
              </Section>
            </>
          )}
        </div>
      </aside>
    </div>
  );
}
