"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { api, API_URL } from "@/lib/api";
import { useAsync } from "@/lib/hooks";
import { cx } from "./ui";

const LINKS = [
  { href: "/", label: "Runs" },
  { href: "/datasets", label: "Datasets" },
  { href: "/compare", label: "Compare" },
];

export function Nav() {
  const path = usePathname();
  const health = useAsync(() => api.health(), []);
  const active = (href: string) => (href === "/" ? path === "/" || path.startsWith("/runs") : path.startsWith(href));
  return (
    <header className="bg-ink text-paper">
      <div className="mx-auto flex h-12 max-w-[1280px] items-center justify-between gap-4 px-4 sm:px-6">
        <div className="flex items-center gap-6">
          <Link href="/" className="flex items-center gap-2 font-semibold tracking-tight" data-testid="brand">
            <span aria-hidden className="inline-block h-3 w-3 rounded-full bg-ember" />
            llm-eval-studio
          </Link>
          <nav className="flex items-center gap-1" aria-label="Main">
            {LINKS.map((l) => (
              <Link
                key={l.href}
                href={l.href}
                className={cx(
                  "rounded px-2.5 py-1 text-[13px]",
                  active(l.href) ? "bg-white/10 text-white" : "text-slate hover:text-white",
                )}
              >
                {l.label}
              </Link>
            ))}
          </nav>
        </div>
        <div className="flex items-center gap-3">
          <span
            data-testid="api-status"
            title={API_URL}
            className="hidden items-center gap-1.5 text-[11px] text-slate sm:flex"
          >
            <span className={cx("h-1.5 w-1.5 rounded-full", health.error ? "bg-ember" : health.data ? "bg-sand" : "bg-slate")} />
            {health.error ? "API offline" : health.data ? `API v${health.data.version}${health.data.mock_only ? " · mock only" : ""}` : "…"}
          </span>
          <Link href="/runs/new" data-testid="nav-new-run" className="rounded-md bg-ember px-3 py-1 text-[13px] font-medium text-white hover:brightness-95">
            New run
          </Link>
        </div>
      </div>
    </header>
  );
}
