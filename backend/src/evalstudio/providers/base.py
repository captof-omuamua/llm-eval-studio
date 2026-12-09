from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Protocol

from ..registry import ModelSpec


class ProviderError(Exception):
    """Raised by providers. `transient=True` errors are retried by the runner."""

    def __init__(self, message: str, transient: bool = False):
        super().__init__(message)
        self.transient = transient


@dataclass
class Completion:
    text: str
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: float = 0.0
    ttft_ms: float | None = None
    request: dict[str, Any] = field(default_factory=dict)
    response_raw: dict[str, Any] = field(default_factory=dict)


class Provider(Protocol):
    async def prepare(self, model: ModelSpec, concurrency: int) -> None: ...

    async def generate(
        self,
        model: ModelSpec,
        messages: list[dict],
        *,
        temperature: float = 0.0,
        max_tokens: int = 512,
        seed: int | None = None,
        hint: dict | None = None,
    ) -> Completion: ...

    async def aclose(self) -> None: ...


_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def strip_think(text: str) -> str:
    """Remove <think>...</think> blocks (and a dangling leading </think>, or an unclosed <think>)."""
    out = _THINK_BLOCK.sub("", text)
    if "</think>" in out.lower():  # template put <think> in the prompt
        out = re.split(r"</think>", out, flags=re.IGNORECASE)[-1]
    low = out.lower()
    if "<think>" in low:  # unterminated (ran out of tokens while thinking)
        out = out[: low.index("<think>")]
    return out.strip()


def approx_tokens(text: str) -> int:
    return len(text) // 4
