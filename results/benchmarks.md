# Benchmarks

Generated 2026-12-07 15:33 UTC by `scripts/run_benchmarks.py` (limit=full dataset, temperature 0, concurrency 4, max_tokens 512).

## Hardware

- GPU: NVIDIA GeForce RTX 3060 Laptop GPU (6144 MiB), driver 596.36, power limit [N/A]
- CPU: AMD Ryzen 7 5800H with Radeon Graphics
- OS: Windows-11-10.0.26300-SP0
- llama.cpp: version: 1.1.1-dev (build 13045, commit 330e9e899)

## gsm8k-100

| Prompt | Model | Pass rate | Errors | p50 ms | p95 ms | tok/s | Energy Wh |
|---|---|---:|---:|---:|---:|---:|---:|
| gsm8k-direct-v1 | qwen2.5-1.5b-q4 | 13.0% | 0 | 242 | 465 | 49.2 | 0.123 |
| gsm8k-cot-v2 | qwen2.5-1.5b-q4 | 47.0% | 0 | 2232 | 6337 | 193.6 | 1.518 |
| gsm8k-direct-v1 | gemma3-1b-q4 | 5.0% | 0 | 364 | 757 | 48.8 | 0.267 |
| gsm8k-cot-v2 | gemma3-1b-q4 | 49.0% | 0 | 3596 | 10234 | 177.3 | 2.526 |
| gsm8k-direct-v1 | llama3.2-3b-q4 | failed | | | | | |
| gsm8k-cot-v2 | llama3.2-3b-q4 | failed | | | | | |
| gsm8k-direct-v1 | qwen3-1.7b-q8 | 77.0% | 0 | 3544 | 8970 | 153.0 | 2.728 |
| gsm8k-cot-v2 | qwen3-1.7b-q8 | 74.0% | 0 | 2885 | 5169 | 152.2 | 2.068 |

## banking77-10x8

| Prompt | Model | Pass rate | Errors | p50 ms | p95 ms | tok/s | Energy Wh |
|---|---|---:|---:|---:|---:|---:|---:|
| intent-zeroshot-v1 | qwen2.5-1.5b-q4 | 82.5% | 0 | 316 | 494 | 46.3 | 0.142 |
| intent-fewshot-v2 | qwen2.5-1.5b-q4 | 92.5% | 0 | 338 | 494 | 51.4 | 0.147 |
| intent-zeroshot-v1 | gemma3-1b-q4 | 50.0% | 0 | 549 | 858 | 42.6 | 0.277 |
| intent-fewshot-v2 | gemma3-1b-q4 | 68.8% | 0 | 630 | 1083 | 33.9 | 0.330 |
| intent-zeroshot-v1 | llama3.2-3b-q4 | failed | | | | | |
| intent-fewshot-v2 | llama3.2-3b-q4 | failed | | | | | |
| intent-zeroshot-v1 | qwen3-1.7b-q8 | 83.8% | 0 | 288 | 422 | 54.6 | 0.151 |
| intent-fewshot-v2 | qwen3-1.7b-q8 | 92.5% | 0 | 334 | 476 | 49.7 | 0.166 |

## gst-invoice-extract-50

| Prompt | Model | Pass rate | Errors | p50 ms | p95 ms | tok/s | Energy Wh |
|---|---|---:|---:|---:|---:|---:|---:|
| invoice-json-v1 | qwen2.5-1.5b-q4 | 2.0% | 0 | 3440 | 4126 | 143.1 | 0.994 |
| invoice-json-v2 | qwen2.5-1.5b-q4 | 88.0% | 0 | 3098 | 3626 | 155.1 | 0.933 |
| invoice-json-v1 | gemma3-1b-q4 | 2.0% | 0 | 3216 | 3532 | 166.7 | 1.045 |
| invoice-json-v2 | gemma3-1b-q4 | 4.0% | 0 | 3667 | 4286 | 143.5 | 1.186 |
| invoice-json-v1 | llama3.2-3b-q4 | failed | | | | | |
| invoice-json-v2 | llama3.2-3b-q4 | failed | | | | | |
| invoice-json-v1 | qwen3-1.7b-q8 | 0.0% | 0 | 3715 | 4386 | 131.2 | 1.288 |
| invoice-json-v2 | qwen3-1.7b-q8 | 50.0% | 0 | 3701 | 4102 | 128.7 | 1.226 |

## LLM judge vs numeric_match (gsm8k, judge re-runs)

| Prompt | Model | Judge | Judge pass rate | numeric_match pass rate | Agreement | Cohen's kappa |
|---|---|---|---:|---:|---:|---:|
| gsm8k-cot-v2 | qwen2.5-1.5b-q4 | qwen3-4b-q4 | 48.0% | 46.0% | 98.0% | 0.96 |
| gsm8k-cot-v2 | gemma3-1b-q4 | qwen3-4b-q4 | failed | | | |
| gsm8k-cot-v2 | llama3.2-3b-q4 | qwen3-4b-q4 | 78.0% | 77.0% | 99.0% | 0.97 |
| gsm8k-cot-v2 | qwen3-1.7b-q8 | qwen3-4b-q4 | 72.0% | 70.0% | 98.0% | 0.95 |

## Notes

- Latency is per request with 4 concurrent requests on one llama-server (`--parallel 4`), so it includes queueing inside the server. tok/s is aggregate output tokens over generation wall time.
- Energy is NVML board power of the whole GPU (sampled every 200 ms) integrated over generation (+ judge) time, excluding model load. It includes any other process using the GPU at the time.
- Judge re-runs repeat the generation, so their latency/energy are not additional data points.
