import type { CompareResponse, ResultRow, Run, Trace } from "@/lib/types";

export const run: Run = {
  id: "a1b2c3d4",
  created_at: "2026-12-07T10:00:00Z",
  finished_at: "2026-12-07T10:01:00Z",
  status: "done",
  dataset_id: "gsm8k-100",
  prompt_id: "gsm8k-direct-v1",
  model_id: "mock-good",
  judge_model_id: null,
  scorers: ["numeric_match"],
  params: { temperature: 0, max_tokens: 512, limit: 20, concurrency: 4 },
  error: null,
  summary: {
    n: 20,
    n_errors: 0,
    pass_rate: 0.8,
    scores: { numeric_match: { mean: 0.8, pass_rate: 0.8 } },
    latency_ms: { mean: 50, p50: 48, p95: 77 },
    tokens_in: 1000,
    tokens_out: 400,
    tokens_per_s: 120,
    cost_usd: 0,
    energy_wh: null,
    energy_cost_inr: null,
    wall_s: 2.1,
  },
  progress: { done: 20, total: 20 },
  model_display_name: "Mock (good)",
};

export const row: ResultRow = {
  id: 11,
  item_id: 3,
  idx: 2,
  input: { question: "What is 6 times 7?" },
  expected: { answer: "42" },
  output: "The answer is 41",
  passed: false,
  scores: {
    numeric_match: { score: 0, passed: false, detail: "expected 42, got 41" },
    llm_judge: { score: 0, passed: false, detail: "incorrect" },
  },
  latency_ms: 55.2,
  tokens_in: 30,
  tokens_out: 6,
  cost_usd: 0,
  error: null,
};

export const trace: Trace = {
  messages: [
    { role: "system", content: "You are a careful math tutor." },
    { role: "user", content: "What is 6 times 7?" },
  ],
  request: { model: "mock-good", temperature: 0 },
  response_raw: { choices: [{ message: { content: "The answer is 41" } }] },
  timings: { started_at: "2026-12-07T10:00:01Z", ended_at: "2026-12-07T10:00:01Z", latency_ms: 55.2, ttft_ms: 12 },
  judge: {
    messages: [{ role: "user", content: "Judge this" }],
    response_raw: { text: "{}" },
    verdict: "incorrect",
    reasoning: "The candidate says 41 but the reference is 42.",
  },
};

export const compare: CompareResponse = {
  base: run,
  head: { ...run, id: "e5f6a7b8", model_id: "mock-bad" },
  delta: { pass_rate: -0.3, latency_p50_ms: -120, latency_p95_ms: 30, cost_usd: 0, tokens_out: -500 },
  counts: { improved: 1, regressed: 6, same_pass: 10, same_fail: 3 },
  items: [],
};
