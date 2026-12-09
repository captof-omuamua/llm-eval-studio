"use client";
import { useState, type ReactNode } from "react";
import type { RunStatus } from "@/lib/types";
import { API_URL } from "@/lib/api";
import { formatPct } from "@/lib/format";

export function cx(...c: (string | false | null | undefined)[]): string {
  return c.filter(Boolean).join(" ");
}

const STATUS_STYLE: Record<RunStatus, string> = {
  queued: "bg-line/60 text-slate border-line",
  running: "bg-navy-soft text-navy border-navy/30",
  judging: "bg-sand-soft text-ink border-sand",
  done: "bg-navy text-white border-navy",
  failed: "bg-ember text-white border-ember",
  cancelled: "bg-paper text-slate border-line",
};

export function StatusChip({ status }: { status: RunStatus }) {
  const live = status === "running" || status === "judging";
  return (
    <span
      data-testid="status-chip"
      data-status={status}
      className={cx(
        "inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium uppercase tracking-wide",
        STATUS_STYLE[status],
      )}
    >
      {live && <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-current" />}
      {status}
    </span>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cx("skeleton", className)} />;
}

export function SkeletonRows({ rows = 6, cols = 6 }: { rows?: number; cols?: number }) {
  return (
    <div data-testid="skeleton" className="space-y-2 p-3">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="flex gap-3">
          {Array.from({ length: cols }, (_, j) => (
            <Skeleton key={j} className={cx("h-4", j === 0 ? "w-20" : "flex-1")} />
          ))}
        </div>
      ))}
    </div>
  );
}

export function ErrorBanner({ message, onRetry }: { message: string; onRetry?: () => void }) {
  const unreachable = message.startsWith("Cannot reach");
  return (
    <div
      role="alert"
      data-testid="error-banner"
      className="flex items-start justify-between gap-4 rounded-md border border-ember/40 bg-ember-soft px-4 py-3 text-sm text-ink"
    >
      <div>
        <div className="font-medium text-ember">{unreachable ? "API unreachable" : "Request failed"}</div>
        <div className="mt-0.5">{message}</div>
        {unreachable && (
          <div className="mt-1 text-xs text-slate">
            Expected at <code className="font-mono">{API_URL}</code> — start it with{" "}
            <code className="font-mono">cd backend &amp;&amp; uv run evalstudio serve</code>.
          </div>
        )}
      </div>
      {onRetry && (
        <button
          onClick={onRetry}
          className="shrink-0 rounded border border-ember/50 bg-white px-2.5 py-1 text-xs font-medium text-ember hover:bg-ember hover:text-white"
        >
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) {
  return (
    <div data-testid="empty-state" className="flex flex-col items-center gap-2 px-6 py-14 text-center">
      <div className="text-base font-medium text-ink">{title}</div>
      {hint && <div className="max-w-md text-sm text-slate">{hint}</div>}
      {action}
    </div>
  );
}

export function Card({
  title,
  right,
  children,
  className,
  bodyClassName,
  testId,
}: {
  title?: ReactNode;
  right?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
  testId?: string;
}) {
  return (
    <section data-testid={testId} className={cx("rounded-lg border border-line bg-card", className)}>
      {(title || right) && (
        <header className="flex items-center justify-between border-b border-line px-4 py-2.5">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate">{title}</h2>
          {right}
        </header>
      )}
      <div className={bodyClassName}>{children}</div>
    </section>
  );
}

export function Stat({
  label,
  value,
  sub,
  testId,
}: {
  label: string;
  value: ReactNode;
  sub?: ReactNode;
  testId?: string;
}) {
  return (
    <div data-testid={testId} className="rounded-lg border border-line bg-card px-4 py-3">
      <div className="text-[11px] font-semibold uppercase tracking-wider text-slate">{label}</div>
      <div className="tabular mt-1 text-xl font-semibold text-ink">{value}</div>
      {sub && <div className="tabular mt-0.5 text-xs text-slate">{sub}</div>}
    </div>
  );
}

export function PassBar({ value, width = "w-24" }: { value: number | null | undefined; width?: string }) {
  const v = value ?? 0;
  return (
    <div className="flex items-center gap-2">
      <div className={cx("h-1.5 overflow-hidden rounded-full bg-line", width)}>
        <div className="h-full rounded-full bg-navy" style={{ width: `${Math.round(v * 100)}%` }} />
      </div>
      <span className="tabular w-12 text-right text-xs font-medium">{value == null ? "—" : formatPct(v)}</span>
    </div>
  );
}

export function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      data-testid="copy-button"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setDone(true);
          setTimeout(() => setDone(false), 1200);
        } catch {
          /* clipboard unavailable */
        }
      }}
      className="rounded border border-line bg-white px-2 py-0.5 text-[11px] font-medium text-slate hover:border-navy hover:text-navy"
    >
      {done ? "Copied" : label}
    </button>
  );
}

export function Chip({
  children,
  tone = "neutral",
  testId,
  title,
}: {
  children: ReactNode;
  tone?: "pass" | "fail" | "neutral" | "sand";
  testId?: string;
  title?: string;
}) {
  const style = {
    pass: "bg-navy-soft text-navy border-navy/25",
    fail: "bg-ember-soft text-ember border-ember/30",
    neutral: "bg-paper text-slate border-line",
    sand: "bg-sand-soft text-ink border-sand",
  }[tone];
  return (
    <span
      data-testid={testId}
      title={title}
      className={cx("inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[11px] font-medium", style)}
    >
      {children}
    </span>
  );
}

export function Button({
  children,
  variant = "secondary",
  className,
  ...rest
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "cta" | "secondary" | "ghost" }) {
  const style = {
    primary: "bg-navy text-white hover:bg-ink border-navy",
    cta: "bg-ember text-white hover:brightness-95 border-ember",
    secondary: "bg-white text-ink border-line hover:border-navy",
    ghost: "bg-transparent text-slate border-transparent hover:text-ink",
  }[variant];
  return (
    <button
      {...rest}
      className={cx(
        "inline-flex items-center justify-center gap-1.5 rounded-md border px-3 py-1.5 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50",
        style,
        className,
      )}
    >
      {children}
    </button>
  );
}

export function PageHeader({ title, subtitle, right }: { title: ReactNode; subtitle?: ReactNode; right?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-ink">{title}</h1>
        {subtitle && <div className="mt-0.5 text-sm text-slate">{subtitle}</div>}
      </div>
      {right && <div className="flex items-center gap-2">{right}</div>}
    </div>
  );
}
