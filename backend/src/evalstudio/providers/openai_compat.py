"""OpenAI-compatible chat completions (OpenAI, Groq, OpenRouter, vLLM, llama-server...)."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

import httpx

from ..config import Settings, env_lookup
from ..registry import ModelSpec
from .base import Completion, ProviderError, approx_tokens, strip_think

TRANSIENT_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}


async def stream_chat(
    client: httpx.AsyncClient,
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
) -> Completion:
    """POST a streaming chat completion; measure TTFT; collect usage/timings from the final chunk."""
    t0 = time.perf_counter()
    ttft: float | None = None
    parts: list[str] = []
    usage: dict = {}
    timings: dict = {}
    finish: str | None = None
    try:
        async with client.stream("POST", url, json=payload, headers=headers) as resp:
            if resp.status_code != 200:
                body = (await resp.aread()).decode("utf-8", "replace")[:500]
                raise ProviderError(
                    f"HTTP {resp.status_code}: {body}",
                    transient=resp.status_code in TRANSIENT_STATUS,
                )
            async for line in resp.aiter_lines():
                line = line.strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError:
                    continue
                if chunk.get("usage"):
                    usage = chunk["usage"]
                if chunk.get("timings"):
                    timings = chunk["timings"]
                for choice in chunk.get("choices") or []:
                    delta = choice.get("delta") or {}
                    piece = delta.get("content")
                    if piece:
                        if ttft is None:
                            ttft = (time.perf_counter() - t0) * 1000
                        parts.append(piece)
                    if choice.get("finish_reason"):
                        finish = choice["finish_reason"]
    except httpx.TransportError as e:
        raise ProviderError(f"{type(e).__name__}: {e}", transient=True) from e
    latency = (time.perf_counter() - t0) * 1000
    raw_text = "".join(parts)
    text = strip_think(raw_text)
    tin = int(usage.get("prompt_tokens") or timings.get("prompt_n") or 0)
    tout = int(usage.get("completion_tokens") or timings.get("predicted_n") or 0)
    if not tout:
        tout = approx_tokens(raw_text)
    return Completion(
        text=text,
        tokens_in=tin,
        tokens_out=tout,
        latency_ms=latency,
        ttft_ms=ttft,
        request={k: v for k, v in payload.items()},
        response_raw={
            "text": raw_text,
            "finish_reason": finish,
            "usage": usage,
            "timings": timings,
        },
    )


def build_payload(
    model_name: str,
    messages: list[dict],
    temperature: float,
    max_tokens: int,
    seed: int | None,
    extra_body: dict | None,
) -> dict:
    payload: dict[str, Any] = {
        "model": model_name,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if seed is not None:
        payload["seed"] = seed
    if extra_body:
        payload.update(extra_body)
    return payload


class OpenAICompatProvider:
    def __init__(
        self,
        settings: Settings,
        client_factory: Callable[[], httpx.AsyncClient] | None = None,
    ):
        self.settings = settings
        self._client_factory = client_factory or (
            lambda: httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0))
        )
        self._client: httpx.AsyncClient | None = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = self._client_factory()
        return self._client

    async def prepare(self, model: ModelSpec, concurrency: int) -> None:
        return None

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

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
        key = env_lookup(model.api_key_env or "", self.settings)
        if not key:
            raise ProviderError(f"{model.api_key_env} is not set")
        base = (model.base_url or "https://api.openai.com/v1").rstrip("/")
        payload = build_payload(
            model.api_model or model.id, messages, temperature, max_tokens, seed, model.extra_body
        )
        comp = await stream_chat(
            self.client, f"{base}/chat/completions", payload, {"Authorization": f"Bearer {key}"}
        )
        comp.request = {**comp.request}  # never contains the key
        return comp
