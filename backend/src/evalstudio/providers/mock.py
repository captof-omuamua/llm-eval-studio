"""Deterministic mock provider: no network, no GPU."""

from __future__ import annotations

import asyncio
import hashlib
import json
import time

from ..registry import ModelSpec
from .base import Completion, approx_tokens


def _h(*parts: object) -> int:
    return int.from_bytes(hashlib.sha256("|".join(map(str, parts)).encode()).digest()[:8], "big")


def _is_number(s: object) -> bool:
    try:
        float(str(s).replace(",", ""))
        return True
    except ValueError:
        return False


def mock_answer(expected: dict, correct: bool, salt: int) -> str:
    """Render an answer in the shape the scorers expect for this `expected` dict."""
    if "fields" in expected:
        fields = dict(expected["fields"])
        if not correct and fields:
            key = sorted(fields)[salt % len(fields)]
            v = fields[key]
            fields[key] = round(float(v) + 1, 2) if isinstance(v, int | float) else f"{v}X"
        return json.dumps(fields)
    if "label" in expected:
        if correct:
            return str(expected["label"])
        others = [lab for lab in expected.get("labels", []) if lab != expected["label"]]
        return others[salt % len(others)] if others else "unknown"
    ans = str(expected.get("answer", ""))
    if _is_number(ans):
        val = ans if correct else str(int(float(ans.replace(",", ""))) + 1 + salt % 5)
        return f"Working through it step by step.\n#### {val}"
    return ans if correct else f"{ans} (wrong)"


class MockProvider:
    def __init__(self, latency_scale: float = 1.0):
        self.latency_scale = latency_scale

    async def prepare(self, model: ModelSpec, concurrency: int) -> None:
        return None

    async def aclose(self) -> None:
        return None

    async def generate(
        self,
        model: ModelSpec,
        messages: list[dict],
        *,
        temperature: float = 0.0,
        max_tokens: int = 512,
        seed: int | None = None,
        hint: dict | None = None,
    ) -> Completion:
        hint = hint or {}
        t0 = time.perf_counter()
        key = _h(hint.get("item_id", "x"), model.id, hint.get("kind", "gen"))
        wait = (0.02 + (key % 61) / 1000) * self.latency_scale  # 20-80 ms
        await asyncio.sleep(wait)
        if hint.get("kind") == "judge":
            ref = str(hint.get("reference", "")).strip()
            cand = str(hint.get("candidate", ""))
            ok = bool(ref) and ref.replace(",", "") in cand.replace(",", "")
            text = json.dumps(
                {"verdict": "correct" if ok else "incorrect", "reason": "mock judge comparison"}
            )
        else:
            correct = (key % 1000) / 1000 < model.mock_accuracy
            text = mock_answer(hint.get("expected") or {}, correct, key)
        tin = approx_tokens("".join(str(m.get("content", "")) for m in messages))
        tout = approx_tokens(text)
        lat = (time.perf_counter() - t0) * 1000
        return Completion(
            text=text,
            tokens_in=tin,
            tokens_out=tout,
            latency_ms=lat,
            ttft_ms=lat * 0.3,
            request={"model": model.id, "messages": messages, "temperature": temperature},
            response_raw={"text": text, "mock": True},
        )
