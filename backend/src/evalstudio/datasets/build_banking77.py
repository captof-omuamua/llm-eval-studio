"""Build banking77-10x8.jsonl: 8 test examples for each of 10 chosen intents (80 items).

Source: https://huggingface.co/datasets/PolyAI/banking77 (CC-BY-4.0). Also prints one
training-split example per chosen intent, used as few-shot examples in prompts.yaml.
Run once:  uv run python -m evalstudio.datasets.build_banking77
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from . import _hf

OUT = Path(__file__).with_name("banking77-10x8.jsonl")
INTENTS = [
    "card_arrival",
    "card_not_working",
    "lost_or_stolen_card",
    "change_pin",
    "declined_card_payment",
    "exchange_rate",
    "failed_transfer",
    "pending_transfer",
    "top_up_failed",
    "cash_withdrawal_charge",
]
PER_INTENT = 8


def label_names() -> list[str]:
    data = _hf.get_json(
        "rows",
        {
            "dataset": "PolyAI/banking77",
            "config": "default",
            "split": "test",
            "offset": 0,
            "length": 1,
        },
    )
    return next(f["type"]["names"] for f in data["features"] if f["name"] == "label")


def filter_rows(split: str, label_id: int, length: int) -> list[dict]:
    data = _hf.get_json(
        "filter",
        {
            "dataset": "PolyAI/banking77",
            "config": "default",
            "split": split,
            "where": f'"label"={label_id}',
            "offset": 0,
            "length": length,
        },
    )
    return [r["row"] for r in data["rows"]]


def main() -> None:
    names = label_names()
    items = []
    shots = {}
    for intent in INTENTS:
        lid = names.index(intent)
        rows = filter_rows("test", lid, PER_INTENT)
        assert len(rows) == PER_INTENT, (intent, len(rows))
        for r in rows:
            items.append((intent, r["text"]))
        shots[intent] = filter_rows("train", lid, 1)[0]["text"]
    random.Random(0).shuffle(items)  # so `limit=N` still covers several intents
    with OUT.open("w", encoding="utf-8", newline="\n") as f:
        for i, (intent, text) in enumerate(items):
            item = {
                "idx": i,
                "input": {"text": text, "labels": INTENTS},
                "expected": {"label": intent, "labels": INTENTS},
                "meta": {"source": "PolyAI/banking77 test"},
            }
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    print(f"wrote {OUT} ({len(items)} items)")
    print("few-shot examples (train split):")
    for intent, text in shots.items():
        print(f"  {text} -> {intent}")


if __name__ == "__main__":
    main()
