from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from evalstudio.api import create_app
from evalstudio.config import Settings
from evalstudio.db import init_db, make_engine, make_session_factory
from evalstudio.providers.hub import ProviderHub
from evalstudio.registry import load_models
from evalstudio.runner import RunManager
from evalstudio.seed import seed


def make_settings(tmp_path, **kw) -> Settings:
    base = dict(
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        mock_only=True,
        mock_latency_scale=0.0,
        retry_backoff_s=0.0,
        llama_log_file=tmp_path / "llama.log",
    )
    base.update(kw)
    return Settings(_env_file=None, **base)


@pytest.fixture
def settings(tmp_path, monkeypatch):
    for k in ("EVALSTUDIO_MOCK_ONLY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "DATABASE_URL"):
        monkeypatch.delenv(k, raising=False)
    return make_settings(tmp_path)


@pytest.fixture
def env(settings):
    """Seeded DB + RunManager wired to mock models (no HTTP app)."""
    engine = make_engine(settings.database_url)
    init_db(engine)
    factory = make_session_factory(engine)
    with factory() as s:
        seed(s)
    hub = ProviderHub(settings)
    manager = RunManager(factory, lambda: load_models(settings), hub, settings)
    yield settings, factory, manager, hub
    engine.dispose()


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


def wait_for_run(client: TestClient, run_id: str, timeout: float = 20.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = client.get(f"/api/runs/{run_id}").json()
        if r["status"] in ("done", "failed", "cancelled"):
            return r
        time.sleep(0.05)
    raise AssertionError(f"run {run_id} did not finish: {r}")


def start_run(client: TestClient, **body) -> dict:
    payload = {"dataset_id": "gsm8k-100", "prompt_id": "gsm8k-cot-v2", "model_id": "mock-good"}
    payload.update(body)
    r = client.post("/api/runs", json=payload)
    assert r.status_code == 201, r.text
    return r.json()
