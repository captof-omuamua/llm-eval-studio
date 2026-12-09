"""Tiny helper for the Hugging Face datasets-server rows API (build scripts only)."""

from __future__ import annotations

import time

import httpx

BASE = "https://datasets-server.huggingface.co"


def get_json(path: str, params: dict) -> dict:
    last: Exception | None = None
    for attempt in range(5):
        try:
            r = httpx.get(f"{BASE}/{path}", params=params, timeout=60, follow_redirects=True)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as e:
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"datasets-server request failed: {last}")


def rows(dataset: str, config: str, split: str, offset: int, length: int) -> list[dict]:
    data = get_json(
        "rows",
        {"dataset": dataset, "config": config, "split": split, "offset": offset, "length": length},
    )
    return [r["row"] for r in data["rows"]]
