"""Model registry loaded from models.yaml."""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .config import Settings, env_lookup


@dataclass
class ModelSpec:
    id: str
    provider: str  # mock | llamacpp | openai | anthropic
    kind: str  # mock | local | api
    display_name: str
    gguf: str | None = None
    size_mb: float | None = None
    api_model: str | None = None
    base_url: str | None = None
    api_key_env: str | None = None
    price_in_per_mtok: float = 0.0
    price_out_per_mtok: float = 0.0
    params_b: float | None = None
    quant: str | None = None
    ctx: int | None = None
    extra_body: dict = field(default_factory=dict)
    mock_accuracy: float = 0.7
    available: bool = True
    reason: str | None = None

    def cost(self, tokens_in: int, tokens_out: int) -> float:
        return tokens_in / 1e6 * self.price_in_per_mtok + tokens_out / 1e6 * self.price_out_per_mtok

    def to_api(self) -> dict:
        d = {
            "id": self.id,
            "provider": self.provider,
            "display_name": self.display_name,
            "kind": self.kind,
            "available": self.available,
            "price_in_per_mtok": self.price_in_per_mtok,
            "price_out_per_mtok": self.price_out_per_mtok,
        }
        if self.reason:
            d["reason"] = self.reason
        if self.params_b is not None:
            d["params_b"] = self.params_b
        if self.quant:
            d["quant"] = self.quant
        return d


_VAR = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _expand(s: str, settings: Settings) -> str:
    def sub(m: re.Match) -> str:
        name = m.group(1)
        if name == "EVALSTUDIO_MODELS_DIR" and settings.models_dir:
            return settings.models_dir
        return env_lookup(name, settings) or m.group(0)

    return _VAR.sub(sub, s)


def find_llama_server(settings: Settings) -> str | None:
    p = settings.llama_server_bin
    if Path(p).is_file():
        return str(Path(p))
    return shutil.which(p)


def load_models(settings: Settings) -> list[ModelSpec]:
    raw = yaml.safe_load(Path(settings.models_file).read_text(encoding="utf-8")) or {}
    llama_bin = find_llama_server(settings)
    specs: list[ModelSpec] = []
    for entry in raw.get("models", []):
        e = dict(entry)
        spec = ModelSpec(
            id=e["id"],
            provider=e["provider"],
            kind=e.get("kind", "api"),
            display_name=e.get("display_name", e["id"]),
            gguf=_expand(e["gguf"], settings) if e.get("gguf") else None,
            size_mb=e.get("size_mb"),
            api_model=e.get("api_model"),
            base_url=e.get("base_url"),
            api_key_env=e.get("api_key_env"),
            price_in_per_mtok=float(e.get("price_in_per_mtok", 0.0)),
            price_out_per_mtok=float(e.get("price_out_per_mtok", 0.0)),
            params_b=e.get("params_b"),
            quant=e.get("quant"),
            ctx=e.get("ctx"),
            extra_body=e.get("extra_body") or {},
            mock_accuracy=float(e.get("mock_accuracy", 0.7)),
        )
        _check_available(spec, settings, llama_bin)
        if settings.mock_only and spec.kind != "mock":
            spec.available = False
            spec.reason = "disabled (EVALSTUDIO_MOCK_ONLY=1)"
        specs.append(spec)
    if settings.mock_only:
        specs = [s for s in specs if s.kind == "mock"]
    return specs


def _check_available(spec: ModelSpec, settings: Settings, llama_bin: str | None) -> None:
    if spec.kind == "mock":
        return
    if spec.kind == "local":
        if not spec.gguf or "${" in spec.gguf:
            spec.available, spec.reason = False, "EVALSTUDIO_MODELS_DIR is not set"
        elif not os.path.isfile(spec.gguf):
            spec.available, spec.reason = False, f"model file not found: {spec.gguf}"
        elif spec.size_mb and os.path.getsize(spec.gguf) < spec.size_mb * 1e6 * 0.95:
            spec.available, spec.reason = False, "model file incomplete (still downloading?)"
        elif not llama_bin:
            spec.available, spec.reason = False, "llama-server binary not found (LLAMA_SERVER_BIN)"
        return
    if spec.api_key_env and not env_lookup(spec.api_key_env, settings):
        spec.available, spec.reason = False, f"{spec.api_key_env} is not set"


def get_model(models: list[ModelSpec], model_id: str) -> ModelSpec | None:
    return next((m for m in models if m.id == model_id), None)
