# Built-in datasets

| File | Source | License | Built by |
|---|---|---|---|
| `gsm8k-100.jsonl` | first 100 items of the test split of [openai/gsm8k](https://huggingface.co/datasets/openai/gsm8k) | MIT | `build_gsm8k.py` (Hugging Face datasets-server) |
| `banking77-10x8.jsonl` | 8 test examples for each of 10 intents from [PolyAI/banking77](https://huggingface.co/datasets/PolyAI/banking77) | CC-BY-4.0 | `build_banking77.py` |
| `gst-invoice-extract-50.jsonl` | synthetic, seeded generator (fictional companies; GSTINs are format-valid but not real) | none (generated) | `build_invoices.py` (no network) |

`prompts.yaml` holds the 6 prompts. The few-shot examples in `intent-fewshot-v2` come from the Banking77 train split.
Rebuild: `uv run python -m evalstudio.datasets.build_gsm8k` (same for `build_banking77`, `build_invoices`).
