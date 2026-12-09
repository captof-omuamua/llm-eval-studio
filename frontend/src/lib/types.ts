export type RunStatus = "queued" | "running" | "judging" | "done" | "failed" | "cancelled";
export type ModelKind = "local" | "api" | "mock";
export type ResultFilter = "all" | "passed" | "failed" | "errors";
export type Change = "improved" | "regressed" | "same_pass" | "same_fail";

export interface Health {
  ok: boolean;
  version: string;
  mock_only: boolean;
}

export interface ModelInfo {
  id: string;
  provider: string;
  display_name: string;
  kind: ModelKind;
  available: boolean;
  reason?: string | null;
  price_in_per_mtok: number;
  price_out_per_mtok: number;
  params_b?: number | null;
  quant?: string | null;
}

export interface Dataset {
  id: string;
  name: string;
  description: string;
  task_type: string;
  size: number;
  default_scorers: string[];
}

export interface DatasetItem {
  id: number;
  idx: number;
  input: Record<string, unknown>;
  expected: Record<string, unknown>;
}

export interface DatasetItemsPage {
  total: number;
  items: DatasetItem[];
}

export interface Prompt {
  id: string;
  dataset_id: string;
  version: number;
  name: string;
  system: string | null;
  template: string;
  notes: string | null;
}

export interface Scorer {
  id: string;
  name: string;
  description: string;
  deterministic: boolean;
}

export interface RunParams {
  temperature?: number;
  max_tokens?: number;
  limit?: number | null;
  concurrency?: number;
  seed?: number | null;
  [key: string]: unknown;
}

export interface ScorerSummary {
  mean: number;
  pass_rate: number;
}

export interface RunSummary {
  n: number;
  n_errors: number;
  pass_rate: number;
  scores: Record<string, ScorerSummary>;
  latency_ms: { mean: number; p50: number; p95: number };
  tokens_in: number;
  tokens_out: number;
  tokens_per_s: number;
  cost_usd: number;
  energy_wh: number | null;
  energy_cost_inr: number | null;
  wall_s: number;
  judge_agreement?: { vs: string; agree: number; kappa: number; n: number } | null;
}

export interface Run {
  id: string;
  created_at: string;
  finished_at: string | null;
  status: RunStatus;
  dataset_id: string;
  prompt_id: string;
  model_id: string;
  judge_model_id: string | null;
  scorers: string[];
  params: RunParams;
  error: string | null;
  summary: RunSummary | null;
  progress: { done: number; total: number };
  model_display_name: string;
}

export interface CreateRunBody {
  dataset_id: string;
  prompt_id: string;
  model_id: string;
  scorers?: string[];
  judge_model_id?: string | null;
  limit?: number | null;
  concurrency?: number;
  temperature?: number;
  max_tokens?: number;
}

export interface ScoreDetail {
  score: number;
  passed: boolean;
  detail: string;
}

export interface ResultRow {
  id: number;
  item_id: number;
  idx: number;
  input: Record<string, unknown>;
  expected: Record<string, unknown>;
  output: string;
  passed: boolean;
  scores: Record<string, ScoreDetail>;
  latency_ms: number;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  error: string | null;
}

export interface ResultsPage {
  total: number;
  items: ResultRow[];
}

export interface TraceMessage {
  role: "system" | "user" | "assistant" | string;
  content: string;
}

export interface Trace {
  messages: TraceMessage[];
  request: Record<string, unknown>;
  response_raw: Record<string, unknown>;
  timings: {
    started_at?: string | number;
    ended_at?: string | number;
    latency_ms?: number;
    ttft_ms?: number | null;
  };
  judge: {
    messages: TraceMessage[];
    response_raw: Record<string, unknown>;
    verdict: string;
    reasoning: string;
  } | null;
}

export interface TraceResponse {
  result_id: number;
  run_id: string;
  trace: Trace;
}

export interface CompareSide {
  output: string;
  passed: boolean;
  scores: Record<string, ScoreDetail>;
  latency_ms: number;
}

export interface CompareItem {
  item_id: number;
  idx: number;
  input: Record<string, unknown>;
  expected: Record<string, unknown>;
  base: CompareSide;
  head: CompareSide;
  change: Change;
}

export interface CompareResponse {
  base: Run;
  head: Run;
  delta: {
    pass_rate: number;
    latency_p50_ms: number;
    latency_p95_ms: number;
    cost_usd: number;
    tokens_out: number;
  };
  counts: Record<Change, number>;
  items: CompareItem[];
}

export interface LeaderboardEntry {
  model_id: string;
  display_name: string;
  prompt_id: string;
  run_id: string;
  pass_rate: number;
  p50_ms: number;
  p95_ms: number;
  tokens_per_s: number;
  cost_usd: number;
  energy_wh: number | null;
  n: number;
}
