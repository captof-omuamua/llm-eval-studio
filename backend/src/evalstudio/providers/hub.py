from __future__ import annotations

from ..config import Settings
from ..registry import ModelSpec
from .anthropic import AnthropicProvider
from .base import Provider, ProviderError
from .llamacpp import LlamaCppProvider
from .mock import MockProvider
from .openai_compat import OpenAICompatProvider


class ProviderHub:
    """Lazily creates provider instances; `override` lets tests inject fakes."""

    def __init__(self, settings: Settings, override: dict[str, Provider] | None = None):
        self.settings = settings
        self._providers: dict[str, Provider] = dict(override or {})

    def get(self, model: ModelSpec) -> Provider:
        name = model.provider
        if name not in self._providers:
            if name == "mock":
                self._providers[name] = MockProvider(self.settings.mock_latency_scale)
            elif name == "llamacpp":
                self._providers[name] = LlamaCppProvider(self.settings)
            elif name == "openai":
                self._providers[name] = OpenAICompatProvider(self.settings)
            elif name == "anthropic":
                self._providers[name] = AnthropicProvider(self.settings)
            else:
                raise ProviderError(f"unknown provider {name!r}")
        return self._providers[name]

    async def aclose(self) -> None:
        for p in self._providers.values():
            await p.aclose()
        self._providers.clear()
