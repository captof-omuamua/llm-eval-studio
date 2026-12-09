"use client";
import { useCallback, useEffect, useRef, useState } from "react";

export interface AsyncState<T> {
  data: T | null;
  error: string | null;
  loading: boolean;
  reload: () => void;
}

/**
 * Fetch on mount / when deps change. `loading` is true until the first response for the
 * current deps arrives (stale data is kept meanwhile). If `pollMs` is given and
 * `shouldPoll(data)` is true, refetch silently on an interval.
 */
export function useAsync<T>(
  fn: () => Promise<T>,
  deps: unknown[],
  opts: { pollMs?: number; shouldPoll?: (data: T | null) => boolean } = {},
): AsyncState<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [settled, setSettled] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const fnRef = useRef(fn);
  const pollRef = useRef(opts.shouldPoll);
  useEffect(() => {
    fnRef.current = fn;
    pollRef.current = opts.shouldPoll;
  });
  const { pollMs } = opts;

  const key = JSON.stringify([...deps, tick, pollMs]);
  const reload = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const run = async () => {
      let latest: T | null = null;
      try {
        latest = await fnRef.current();
        if (cancelled) return;
        setData(latest);
        setError(null);
      } catch (e) {
        if (cancelled) return;
        setError(e instanceof Error ? e.message : String(e));
      } finally {
        if (!cancelled) setSettled(key);
      }
      if (!cancelled && pollMs && pollRef.current?.(latest)) {
        timer = setTimeout(run, pollMs);
      }
    };
    run();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [key, pollMs]);

  return { data, error, loading: settled !== key, reload };
}

export function useDebounced<T>(value: T, ms = 250): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}
