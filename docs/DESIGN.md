# llm-eval-studio — design

Run prompt × model evals over datasets, score them (exact-match family + LLM-as-judge), inspect every trace, and diff two runs to catch regressions. Local GGUF models run on the GPU through `llama-server` (llama.cpp, OpenAI-compatible API); API models (OpenAI, Anthropic, any OpenAI-compatible endpoint) are enabled by env keys.

## Layout

```
llm-eval-studio/
  backend/                 FastAPI + SQLAlchemy 2 + SQLite (Postgres via DATABASE_URL)
    pyproject.toml         uv project, package name `evalstudio`, Python 3.12
    src/evalstudio/
      api.py               FastAPI app (all routes under /api)
      cli.py               `evalstudio` CLI (typer): run, seed, list, compare, serve
      config.py            settings (env: DATABASE_URL, EVALSTUDIO_MODELS_FILE, LLAMA_SERVER_BIN, OPENAI_API_KEY, ANTHROPIC_API_KEY, ENERGY_PRICE_INR_PER_KWH)
      db.py, models.py     ORM tables
      providers/           base.py, mock.py, llamacpp.py (spawns/manages llama-server), openai_compat.py, anthropic.py
      scorers/             exact.py (exact_match, numeric_match, contains, regex, json_valid, json_fields), judge.py (llm_judge)
      runner.py            async run executor (concurrency, retries, progress, judge phase)
      energy.py            NVML power sampling -> Wh during a run (no-op if no GPU)
      datasets/            builtin JSONL datasets + prompts.yaml + build scripts
    tests/                 pytest (unit + API via httpx TestClient, mock provider only)
  frontend/                Next.js (App Router) + TypeScript + Tailwind CSS
    tests/unit             Vitest
    tests/e2e              Playwright (runs against backend with EVALSTUDIO_MOCK_ONLY=1)
  models.yaml              model registry (local gguf paths + api models + prices)
  scripts/                 dev.ps1 / dev.sh, run_benchmarks.py
  .github/workflows/ci.yml
  docs/media/              screenshots + GIF
```

## Data model (SQLite)

- `datasets(id TEXT pk, name, description, task_type, default_scorers JSON, size)`
- `dataset_items(id INTEGER pk, dataset_id, idx, input JSON, expected JSON, meta JSON)` — `input` is a dict of template variables, `expected` is whatever the scorers need.
- `prompts(id TEXT pk, dataset_id, version INTEGER, name, system TEXT, template TEXT, notes)` — Jinja2-style `{{var}}` templates.
- `runs(id TEXT pk (short uuid), created_at, status [queued|running|judging|done|failed|cancelled], dataset_id, prompt_id, model_id, judge_model_id NULL, scorers JSON, params JSON {temperature, max_tokens, limit, concurrency, seed}, error TEXT NULL, summary JSON NULL, finished_at NULL)`
- `results(id INTEGER pk, run_id, item_id, output TEXT, error TEXT NULL, latency_ms REAL, ttft_ms REAL NULL, tokens_in INT, tokens_out INT, cost_usd REAL, scores JSON {scorer: {score: float 0..1, passed: bool, detail: str}}, passed BOOL, trace JSON)`
  - `trace = {messages: [...], request: {...}, response_raw: {...}, timings: {started_at, ended_at, latency_ms, ttft_ms}, judge: {messages, response_raw, verdict, reasoning} | null}`

`summary` JSON on a finished run:
```json
{"n": 100, "n_errors": 0, "pass_rate": 0.62,
 "scores": {"numeric_match": {"mean": 0.62, "pass_rate": 0.62}, "llm_judge": {"mean": 0.6, "pass_rate": 0.6}},
 "latency_ms": {"mean": 812, "p50": 760, "p95": 1400},
 "tokens_in": 12000, "tokens_out": 9000, "tokens_per_s": 85.2,
 "cost_usd": 0.0, "energy_wh": 1.9, "energy_cost_inr": 0.015, "wall_s": 61.3,
 "judge_agreement": {"vs": "numeric_match", "agree": 0.94, "kappa": 0.87, "n": 100} }
```
`judge_agreement` appears only when both `llm_judge` and a deterministic scorer ran.

## Pass rule
An item `passed` = all *deterministic* scorers passed (if any), else the judge verdict. `pass_rate` = mean of `passed`.

## REST API (JSON, all under `/api`) — the frontend contract

| Method | Path | Returns |
|---|---|---|
| GET | `/api/health` | `{"ok": true, "version": "0.1.0", "mock_only": bool}` |
| GET | `/api/models` | `[{id, provider, display_name, kind: "local"\|"api"\|"mock", available: bool, reason?: str, price_in_per_mtok, price_out_per_mtok, params_b?: number, quant?: str}]` |
| GET | `/api/datasets` | `[{id, name, description, task_type, size, default_scorers: [str]}]` |
| GET | `/api/datasets/{id}/items?offset=0&limit=50` | `{total, items: [{id, idx, input, expected}]}` |
| GET | `/api/prompts?dataset_id=` | `[{id, dataset_id, version, name, system, template, notes}]` |
| GET | `/api/scorers` | `[{id, name, description, deterministic: bool}]` |
| POST | `/api/runs` | body `{dataset_id, prompt_id, model_id, scorers?: [str], judge_model_id?: str, limit?: int, concurrency?: int (default 4), temperature?: float (0), max_tokens?: int (512)}` → `201` run object |
| GET | `/api/runs?dataset_id=&model_id=` | `[run]` newest first |
| GET | `/api/runs/{id}` | `run` (includes `summary`, `progress: {done, total}`) |
| DELETE | `/api/runs/{id}` | `204` |
| POST | `/api/runs/{id}/cancel` | run |
| GET | `/api/runs/{id}/results?filter=all\|passed\|failed\|errors&offset=0&limit=50&q=` | `{total, items: [{id, item_id, idx, input, expected, output, passed, scores, latency_ms, tokens_in, tokens_out, cost_usd, error}]}` |
| GET | `/api/results/{result_id}/trace` | `{result_id, run_id, trace}` |
| GET | `/api/compare?base={run_id}&head={run_id}` | see below |
| GET | `/api/leaderboard?dataset_id=` | `[{model_id, display_name, prompt_id, run_id, pass_rate, p50_ms, p95_ms, tokens_per_s, cost_usd, energy_wh, n}]` best run per (model,prompt) |

`run` object: `{id, created_at, finished_at, status, dataset_id, prompt_id, model_id, judge_model_id, scorers, params, error, summary, progress: {done, total}, model_display_name}`

Compare response:
```json
{"base": run, "head": run,
 "delta": {"pass_rate": 0.07, "latency_p50_ms": -120, "latency_p95_ms": 30, "cost_usd": 0, "tokens_out": -500},
 "counts": {"improved": 9, "regressed": 2, "same_pass": 55, "same_fail": 34},
 "items": [{"item_id", "idx", "input", "expected", "base": {output, passed, scores, latency_ms}, "head": {...}, "change": "improved"|"regressed"|"same_pass"|"same_fail"}]}
```
Compare is only allowed between runs on the same dataset (400 otherwise). `items` are sorted regressed → improved → same_fail → same_pass.

## Providers
- `mock` (always available): deterministic, no network. For each item returns `expected` answer for ~70% of items (hash of item+model id), else a wrong answer; simulates 20–80 ms latency; token counts = len(text)//4. Two mock models: `mock-good` (~80% right) and `mock-bad` (~50%) so compare/regression views have something to show.
- `llamacpp`: model entry has `gguf` path. Provider manager starts `llama-server -m <gguf> --port <p> -ngl 99 -c <ctx> --parallel <concurrency> --jinja` on first use, waits for `/health`, and keeps one model loaded at a time (stops the previous server before switching, to fit 6 GB VRAM). Calls `/v1/chat/completions` (OpenAI schema) with `stream: true` to measure TTFT; reads `usage` + `timings` from the final chunk.
- `openai_compat`: any OpenAI-compatible base_url + api_key env var name (OpenAI, Groq, OpenRouter, vLLM…).
- `anthropic`: Messages API via `anthropic` SDK; available only when `ANTHROPIC_API_KEY` set.
- Cost: `tokens_in/1e6*price_in + tokens_out/1e6*price_out` (USD), prices in `models.yaml`. Local models cost 0 USD; energy is reported instead (NVML-sampled GPU power integrated over run wall time; INR at `ENERGY_PRICE_INR_PER_KWH`, default 8).

## Scorers
- `exact_match` (normalised: strip, casefold, collapse whitespace, strip trailing punctuation) vs `expected.answer`
- `numeric_match`: last number in output (handles `1,234`, `$`, `####`, `\boxed{}`) vs `expected.answer` within 1e-6
- `contains`: expected.answer substring (casefold)
- `regex`: `expected.pattern`
- `json_valid`: output (or first ```json fenced block / first {...} span) parses as JSON object
- `json_fields`: per-field match vs `expected.fields` (strings normalised, numbers within 0.01); score = fraction of fields correct, passed = all correct; detail lists wrong fields
- `label_match`: output normalised and matched against `expected.label` (accept if output == label, or label is the only allowed label appearing in output; allowed labels in `expected.labels`)
- `llm_judge`: judge model gets question, reference answer, candidate output; must reply JSON `{"verdict": "correct"|"incorrect", "reason": "..."}`; score 1/0. Robust parse (fallback regex). Judge runs after generation in a second phase so only one local model is loaded at a time.

## Built-in datasets
1. `gsm8k-100` — first 100 items of GSM8K test (MIT). input `{question}`, expected `{answer: "<number>"}`. Scorers: numeric_match (+ llm_judge optional). Prompts: `gsm8k-direct-v1` (answer only), `gsm8k-cot-v2` (think step by step, end with `#### <number>`).
2. `banking77-10x8` — Banking77 test (CC-BY-4.0): 8 examples for each of 10 chosen intents = 80 items. input `{text, labels}`, expected `{label, labels}`. Scorer: label_match. Prompts: `intent-zeroshot-v1`, `intent-fewshot-v2` (one example per label).
3. `gst-invoice-extract-50` — 50 synthetic Indian GST invoice texts generated by a seeded script (`datasets/build_invoices.py`, varied layouts, OCR-ish noise, Indian number formats like 1,23,456.00). input `{document}`, expected `{fields: {invoice_number, invoice_date (YYYY-MM-DD), seller_gstin, buyer_gstin, taxable_value, total_tax, grand_total}}`. Scorers: json_valid, json_fields. Prompts: `invoice-json-v1` (plain instructions), `invoice-json-v2` (schema + rules for dates/amounts).

Datasets are committed as JSONL under `backend/src/evalstudio/datasets/` and loaded by `evalstudio seed` (idempotent; also auto-seeded on API startup).

## UI (Kyoto dusk palette, Inter)
ink `#0B1634` (text, header bg), navy `#1E3C6E` (primary), slate `#8294A8` (muted), sand `#EBAE7F` (highlight), ember `#E76C28` (accent / regressions / CTA), paper `#F6F3EE` (page bg), line `#E1D8C7` (borders). Pass = navy, fail = ember. Calm, dense, data-first; no gradients.

Pages:
- `/` Runs: KPI strip (runs, models, best pass rate), leaderboard scatter per dataset (pass rate vs p50 latency, SVG, dot = model+prompt), runs table (status chip, model, prompt, dataset, pass rate bar, p50/p95, tok/s, cost/energy, created), checkbox-select two runs → "Compare".
- `/runs/new`: form (dataset → prompts filtered, model (unavailable ones disabled with reason), scorers (defaults from dataset), optional judge model, limit, concurrency, temperature). Submit → redirect to run page.
- `/runs/[id]`: header w/ status + live progress (poll every 1s while running), summary cards (pass rate, per-scorer means, latency p50/p95, tok/s, cost USD, energy Wh/₹, judge agreement), latency histogram (SVG), results table with filter tabs (All / Passed / Failed / Errors) + search, click row → trace drawer (rendered messages, output, expected, per-scorer detail, timings, raw request/response JSON collapsible, judge reasoning).
- `/compare?base=&head=`: delta cards (pass rate, p50, p95, cost) with arrows coloured navy (better)/ember (worse), counts (improved/regressed/…), item list grouped by change with side-by-side outputs.
- `/datasets`: list + preview table of items; prompts for each dataset with template shown.

Frontend reads API base from `NEXT_PUBLIC_API_URL` (default `http://127.0.0.1:8000`). All fetch code lives in `src/lib/api.ts` with typed responses (`src/lib/types.ts`). Pure helpers (`format.ts`: formatMs, formatPct, formatDelta, deltaTone; `stats.ts`: histogram bins) are unit-tested with Vitest.

## Ports
backend `127.0.0.1:8000`, frontend `127.0.0.1:3000`, llama-server `127.0.0.1:8081`.
