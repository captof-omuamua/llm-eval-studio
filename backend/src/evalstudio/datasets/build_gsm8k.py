"""Build gsm8k-100.jsonl: the first 100 items of the GSM8K test split (MIT license).

Source: https://huggingface.co/datasets/openai/gsm8k (config "main", split "test").
Run once:  uv run python -m evalstudio.datasets.build_gsm8k
"""

from __future__ import annotations

import json
from pathlib import Path

from . import _hf

OUT = Path(__file__).with_name("gsm8k-100.jsonl")
N = 100


def final_answer(solution: str) -> str:
    return solution.rsplit("####", 1)[1].strip().replace(",", "")


def main() -> None:
    rows = _hf.rows("openai/gsm8k", "main", "test", 0, N)
    assert len(rows) == N, len(rows)
    with OUT.open("w", encoding="utf-8", newline="\n") as f:
        for i, r in enumerate(rows):
            item = {
                "idx": i,
                "input": {"question": r["question"]},
                "expected": {"answer": final_answer(r["answer"])},
                "meta": {"source": "openai/gsm8k test", "source_idx": i, "solution": r["answer"]},
            }
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    print(f"wrote {OUT} ({N} items)")


if __name__ == "__main__":
    main()
