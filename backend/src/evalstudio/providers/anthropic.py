"""Anthropic Messages API via the official SDK."""

from __future__ import annotations

import time

import anthropic

from ..config import Settings, env_lookup
from ..registry import ModelSpec
from .base import Completion, ProviderError


class AnthropicProvider:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._client: anthropic.AsyncAnthropic | None = None

    async def prepare(self, model: ModelSpec, concurrency: int) -> None:
        return None

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.close()
            self._client = None

    def _get_client(self, model: ModelSpec) -> anthropic.AsyncAnthropic:
        if self._client is None:
            key = env_lookup(model.api_key_env or "ANTHROPIC_API_KEY", self.settings)
            if not key:
                raise ProviderError("ANTHROPIC_API_KEY is not set")
            self._client = anthropic.AsyncAnthropic(api_key=key, max_retries=0)
        return self._client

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
        client = self._get_client(model)
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        convo = [m for m in messages if m["role"] != "system"]
        request: dict = {
            "model": model.api_model or model.id,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": convo,
        }
        if system:
            request["system"] = system
        t0 = time.perf_counter()
        ttft: float | None = None
        try:
            async with client.messages.stream(**request) as stream:
                async for text in stream.text_stream:
                    if text and ttft is None:
                        ttft = (time.perf_counter() - t0) * 1000
                final = await stream.get_final_message()
        except (anthropic.APIConnectionError, anthropic.APITimeoutError) as e:
            raise ProviderError(f"{type(e).__name__}: {e}", transient=True) from e
        except anthropic.APIStatusError as e:
            raise ProviderError(
                f"HTTP {e.status_code}: {e.message}",
                transient=e.status_code in (408, 409, 429) or e.status_code >= 500,
            ) from e
        latency = (time.perf_counter() - t0) * 1000
        text = "".join(b.text for b in final.content if getattr(b, "type", "") == "text")
        return Completion(
            text=text.strip(),
            tokens_in=final.usage.input_tokens,
            tokens_out=final.usage.output_tokens,
            latency_ms=latency,
            ttft_ms=ttft,
            request=request,
            response_raw={
                "id": final.id,
                "stop_reason": final.stop_reason,
                "usage": final.usage.model_dump(),
                "text": text,
            },
        )
