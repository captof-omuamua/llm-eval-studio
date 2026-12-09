import type {
  CompareResponse,
  CreateRunBody,
  Dataset,
  DatasetItemsPage,
  Health,
  LeaderboardEntry,
  ModelInfo,
  Prompt,
  ResultFilter,
  ResultsPage,
  Run,
  Scorer,
  TraceResponse,
} from "./types";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ApiError(`Cannot reach the API at ${API_URL}`, 0);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      const d = body?.detail ?? body?.error;
      detail = typeof d === "string" ? d : d ? JSON.stringify(d) : detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(`${res.status}: ${detail}`, res.status);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

function qs(params: Record<string, string | number | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

export const api = {
  health: () => request<Health>("/api/health"),
  models: () => request<ModelInfo[]>("/api/models"),
  datasets: () => request<Dataset[]>("/api/datasets"),
  datasetItems: (id: string, offset = 0, limit = 50) =>
    request<DatasetItemsPage>(`/api/datasets/${encodeURIComponent(id)}/items${qs({ offset, limit })}`),
  prompts: (datasetId?: string) => request<Prompt[]>(`/api/prompts${qs({ dataset_id: datasetId })}`),
  scorers: () => request<Scorer[]>("/api/scorers"),
  createRun: (body: CreateRunBody) =>
    request<Run>("/api/runs", { method: "POST", body: JSON.stringify(body) }),
  runs: (opts: { dataset_id?: string; model_id?: string } = {}) =>
    request<Run[]>(`/api/runs${qs(opts)}`),
  run: (id: string) => request<Run>(`/api/runs/${encodeURIComponent(id)}`),
  deleteRun: (id: string) => request<void>(`/api/runs/${encodeURIComponent(id)}`, { method: "DELETE" }),
  cancelRun: (id: string) => request<Run>(`/api/runs/${encodeURIComponent(id)}/cancel`, { method: "POST" }),
  results: (
    id: string,
    opts: { filter?: ResultFilter; offset?: number; limit?: number; q?: string } = {},
  ) => request<ResultsPage>(`/api/runs/${encodeURIComponent(id)}/results${qs(opts)}`),
  trace: (resultId: number) => request<TraceResponse>(`/api/results/${resultId}/trace`),
  compare: (base: string, head: string) =>
    request<CompareResponse>(`/api/compare${qs({ base, head })}`),
  leaderboard: (datasetId?: string) =>
    request<LeaderboardEntry[]>(`/api/leaderboard${qs({ dataset_id: datasetId })}`),
};

export const isActiveStatus = (s: Run["status"]) => s === "queued" || s === "running" || s === "judging";
