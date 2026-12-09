"""llama.cpp provider: spawns and manages a single `llama-server` process."""

from __future__ import annotations

import asyncio
import atexit
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import httpx

from ..config import Settings
from ..registry import ModelSpec, find_llama_server
from .base import Completion, ProviderError
from .openai_compat import build_payload, stream_chat

DEFAULT_CTX_PER_SLOT = 4096


class LlamaServerManager:
    """Keeps at most one llama-server alive; restarts it when model or parallelism changes."""

    def __init__(
        self,
        settings: Settings,
        popen: Callable[..., subprocess.Popen] | None = None,
        client_factory: Callable[[], httpx.AsyncClient] | None = None,
        health_timeout_s: float = 120.0,
        poll_interval_s: float = 0.5,
    ):
        self.settings = settings
        self._popen = popen or subprocess.Popen
        self._client_factory = client_factory or (lambda: httpx.AsyncClient(timeout=5.0))
        self.health_timeout_s = health_timeout_s
        self.poll_interval_s = poll_interval_s
        self.proc: subprocess.Popen | None = None
        self.loaded: tuple[str, int] | None = None  # (model id, parallel)
        self._lock = asyncio.Lock()
        self._log = None
        atexit.register(self._kill_sync)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.settings.llama_port}"

    def build_command(self, model: ModelSpec, parallel: int) -> list[str]:
        binary = find_llama_server(self.settings)
        if not binary:
            raise ProviderError("llama-server binary not found (set LLAMA_SERVER_BIN)")
        if not model.gguf or not Path(model.gguf).is_file():
            raise ProviderError(f"model file not found: {model.gguf}")
        ctx = (model.ctx or DEFAULT_CTX_PER_SLOT) * parallel
        return [
            binary,
            "-m",
            model.gguf,
            "--host",
            "127.0.0.1",
            "--port",
            str(self.settings.llama_port),
            "-ngl",
            "99",
            "-c",
            str(ctx),
            "--parallel",
            str(parallel),
            "--jinja",
        ]

    async def _healthy(self, client: httpx.AsyncClient) -> bool:
        try:
            r = await client.get(f"{self.base_url}/health")
            return r.status_code == 200
        except httpx.HTTPError:
            return False

    async def ensure(self, model: ModelSpec, parallel: int) -> None:
        parallel = max(1, parallel)
        async with self._lock:
            if (
                self.proc is not None
                and self.proc.poll() is None
                and self.loaded == (model.id, parallel)
            ):
                return
            await self._stop_locked()
            cmd = self.build_command(model, parallel)
            async with self._client_factory() as client:
                if await self._healthy(client):
                    raise ProviderError(
                        f"port {self.settings.llama_port} is already serving something else"
                    )
                self.settings.llama_log_file.parent.mkdir(parents=True, exist_ok=True)
                self._log = open(self.settings.llama_log_file, "ab")  # noqa: SIM115
                self._log.write(f"\n=== {time.strftime('%F %T')} start: {' '.join(cmd)}\n".encode())
                self._log.flush()
                self.proc = self._popen(cmd, stdout=self._log, stderr=subprocess.STDOUT)
                deadline = time.monotonic() + self.health_timeout_s
                while True:
                    if self.proc.poll() is not None:
                        code = self.proc.returncode
                        await self._stop_locked()
                        raise ProviderError(
                            f"llama-server exited with code {code} while loading {model.id}; "
                            f"see {self.settings.llama_log_file}"
                        )
                    if await self._healthy(client):
                        break
                    if time.monotonic() > deadline:
                        await self._stop_locked()
                        raise ProviderError(
                            f"llama-server did not become healthy within {self.health_timeout_s:.0f}s"
                        )
                    await asyncio.sleep(self.poll_interval_s)
            self.loaded = (model.id, parallel)

    async def _stop_locked(self) -> None:
        proc, self.proc, self.loaded = self.proc, None, None
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                await asyncio.to_thread(proc.wait, 15)
            except subprocess.TimeoutExpired:
                proc.kill()
                await asyncio.to_thread(proc.wait, 10)
        if self._log is not None:
            self._log.close()
            self._log = None

    async def stop(self) -> None:
        async with self._lock:
            await self._stop_locked()

    def _kill_sync(self) -> None:  # pragma: no cover - interpreter exit
        if self.proc is not None and self.proc.poll() is None:
            self.proc.kill()


class LlamaCppProvider:
    def __init__(
        self,
        settings: Settings,
        manager: LlamaServerManager | None = None,
        client_factory: Callable[[], httpx.AsyncClient] | None = None,
    ):
        self.settings = settings
        self.manager = manager or LlamaServerManager(settings)
        self._client_factory = client_factory or (
            lambda: httpx.AsyncClient(timeout=httpx.Timeout(300.0, connect=10.0))
        )
        self._client: httpx.AsyncClient | None = None
        self._parallel = 1

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = self._client_factory()
        return self._client

    async def prepare(self, model: ModelSpec, concurrency: int) -> None:
        self._parallel = max(1, concurrency)
        await self.manager.ensure(model, self._parallel)

    async def aclose(self) -> None:
        await self.manager.stop()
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
        await self.manager.ensure(model, self._parallel)
        payload = build_payload(model.id, messages, temperature, max_tokens, seed, model.extra_body)
        return await stream_chat(
            self.client, f"{self.manager.base_url}/v1/chat/completions", payload
        )
