from __future__ import annotations

import json

import httpx
import pytest

from evalstudio.providers.base import ProviderError, strip_think
from evalstudio.providers.llamacpp import LlamaCppProvider, LlamaServerManager
from evalstudio.providers.mock import MockProvider
from evalstudio.providers.openai_compat import OpenAICompatProvider
from evalstudio.registry import ModelSpec
from tests.conftest import make_settings


def sse(*chunks: dict | str) -> bytes:
    out = b""
    for c in chunks:
        out += b"data: " + (c if isinstance(c, str) else json.dumps(c)).encode() + b"\n\n"
    return out


def delta(text: str) -> dict:
    return {"choices": [{"delta": {"content": text}, "finish_reason": None}]}


FINAL = {
    "choices": [{"delta": {}, "finish_reason": "stop"}],
    "usage": {"prompt_tokens": 12, "completion_tokens": 7},
    "timings": {"predicted_per_second": 99.0},
}

QWEN = ModelSpec(
    id="qwen3-x",
    provider="llamacpp",
    kind="local",
    display_name="q",
    gguf="",
    extra_body={"chat_template_kwargs": {"enable_thinking": False}},
)


# --- strip_think ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw,want",
    [
        ("<think>hmm</think>\n\nThe answer is 4", "The answer is 4"),
        ("<think>\nmulti\nline\n</think>42", "42"),
        ("no think here", "no think here"),
        ("</think>\nstray close", "stray close"),
        ("answer <think>unfinished reasoning", "answer"),
        ("<THINK>x</THINK>ok", "ok"),
        ("<think>a</think>one<think>b</think> two", "one two"),
        ("  padded  ", "padded"),
    ],
)
def test_strip_think(raw, want):
    assert strip_think(raw) == want


# --- llama.cpp ------------------------------------------------------------------------------


class FakeProc:
    def __init__(self, exit_code=None):
        self.returncode = exit_code
        self.terminated = False
        self.killed = False

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminated = True
        self.returncode = 0

    def kill(self):
        self.killed = True
        self.returncode = -9

    def wait(self, timeout=None):
        return self.returncode


@pytest.fixture
def llama_env(tmp_path):
    gguf = tmp_path / "m.gguf"
    gguf.write_bytes(b"x")
    binary = tmp_path / "llama-server.exe"
    binary.write_text("")
    settings = make_settings(tmp_path, mock_only=False, llama_server_bin=str(binary))
    spec = ModelSpec(
        id="m1",
        provider="llamacpp",
        kind="local",
        display_name="m1",
        gguf=str(gguf),
        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
    )
    spec2 = ModelSpec(id="m2", provider="llamacpp", kind="local", display_name="m2", gguf=str(gguf))
    return settings, spec, spec2


def make_manager(settings, handler, procs, health_timeout=2.0):
    spawned = []

    def popen(cmd, **kw):
        p = procs.pop(0) if procs else FakeProc()
        spawned.append((cmd, p))
        return p

    mgr = LlamaServerManager(
        settings,
        popen=popen,
        client_factory=lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        health_timeout_s=health_timeout,
        poll_interval_s=0.01,
    )
    return mgr, spawned


async def test_manager_command_line_and_health_wait(llama_env):
    settings, spec, _ = llama_env
    calls = {"n": 0}

    def handler(req: httpx.Request):
        assert req.url.path == "/health"
        calls["n"] += 1
        return httpx.Response(200 if calls["n"] > 3 else 503)  # first call is the port-free check

    mgr, spawned = make_manager(settings, handler, [])
    await mgr.ensure(spec, 4)
    cmd = spawned[0][0]
    assert cmd[1:3] == ["-m", spec.gguf]
    assert cmd[cmd.index("--host") + 1] == "127.0.0.1"
    assert cmd[cmd.index("--port") + 1] == "8081"
    assert cmd[cmd.index("-ngl") + 1] == "99"
    assert cmd[cmd.index("-c") + 1] == str(4096 * 4)
    assert cmd[cmd.index("--parallel") + 1] == "4"
    assert "--jinja" in cmd
    assert calls["n"] >= 4
    assert mgr.loaded == ("m1", 4)
    assert "start:" in settings.llama_log_file.read_text()
    await mgr.stop()


async def test_manager_reuses_same_model_and_switches_cleanly(llama_env):
    settings, spec, spec2 = llama_env
    first = FakeProc()
    holder = {}

    def handler(req):  # healthy exactly when our fake process is alive
        mgr = holder["mgr"]
        return httpx.Response(200 if mgr.proc is not None and mgr.proc.poll() is None else 503)

    mgr, spawned = make_manager(settings, handler, [first])
    holder["mgr"] = mgr
    await mgr.ensure(spec, 2)
    await mgr.ensure(spec, 2)  # reused
    assert len(spawned) == 1
    await mgr.ensure(spec2, 2)  # switch: previous process terminated first
    assert first.terminated
    assert len(spawned) == 2 and mgr.loaded == ("m2", 2)
    await mgr.ensure(spec2, 3)  # different parallelism restarts
    assert len(spawned) == 3
    await mgr.stop()
    assert mgr.proc is None and mgr.loaded is None


async def test_manager_fails_when_process_dies(llama_env):
    settings, spec, _ = llama_env
    mgr, _ = make_manager(settings, lambda r: httpx.Response(503), [FakeProc(exit_code=1)])
    with pytest.raises(ProviderError, match="exited with code 1"):
        await mgr.ensure(spec, 1)
    assert mgr.proc is None


async def test_manager_health_timeout(llama_env):
    settings, spec, _ = llama_env
    p = FakeProc()
    mgr, _ = make_manager(settings, lambda r: httpx.Response(503), [p], health_timeout=0.1)
    with pytest.raises(ProviderError, match="did not become healthy"):
        await mgr.ensure(spec, 1)
    assert p.terminated


async def test_manager_refuses_when_port_is_taken(llama_env):
    settings, spec, _ = llama_env
    mgr, spawned = make_manager(settings, lambda r: httpx.Response(200), [])
    with pytest.raises(ProviderError, match="already serving"):
        await mgr.ensure(spec, 1)
    assert not spawned


async def test_manager_missing_binary_or_model(llama_env, tmp_path):
    settings, spec, _ = llama_env
    bad = make_settings(tmp_path, mock_only=False, llama_server_bin=str(tmp_path / "nope.exe"))
    mgr, _ = make_manager(bad, lambda r: httpx.Response(503), [])
    with pytest.raises(ProviderError, match="binary not found"):
        await mgr.ensure(spec, 1)
    mgr2, _ = make_manager(settings, lambda r: httpx.Response(503), [])
    ghost = ModelSpec(
        id="g", provider="llamacpp", kind="local", display_name="g", gguf=str(tmp_path / "ghost")
    )
    with pytest.raises(ProviderError, match="model file not found"):
        await mgr2.ensure(ghost, 1)


async def test_llamacpp_generate_streams_and_reports_usage(llama_env):
    settings, spec, _ = llama_env
    seen = {}

    def handler(req: httpx.Request):
        if req.url.path == "/v1/chat/completions":
            seen["body"] = json.loads(req.content)
            return httpx.Response(
                200, content=sse(delta("<think>x</think>Hel"), delta("lo"), FINAL, "[DONE]")
            )
        return httpx.Response(200)

    class StubManager:
        base_url = "http://127.0.0.1:8081"

        async def ensure(self, model, parallel):
            seen["ensure"] = (model.id, parallel)

        async def stop(self):
            seen["stopped"] = True

    prov = LlamaCppProvider(
        settings,
        manager=StubManager(),
        client_factory=lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    await prov.prepare(spec, 4)
    comp = await prov.generate(
        spec, [{"role": "user", "content": "hi"}], temperature=0.0, max_tokens=64, seed=7
    )
    assert comp.text == "Hello"
    assert (comp.tokens_in, comp.tokens_out) == (12, 7)
    assert comp.ttft_ms is not None and comp.latency_ms >= comp.ttft_ms
    assert comp.response_raw["timings"]["predicted_per_second"] == 99.0
    assert comp.response_raw["text"].startswith("<think>")
    b = seen["body"]
    assert b["stream"] is True and b["stream_options"] == {"include_usage": True}
    assert b["seed"] == 7 and b["max_tokens"] == 64 and b["temperature"] == 0.0
    assert b["chat_template_kwargs"] == {"enable_thinking": False}
    assert seen["ensure"] == ("m1", 4)
    await prov.aclose()
    assert seen["stopped"]


async def test_llamacpp_http_errors_are_classified(llama_env):
    settings, spec, _ = llama_env

    class StubManager:
        base_url = "http://x"

        async def ensure(self, m, p):
            pass

        async def stop(self):
            pass

    def make(handler):
        return LlamaCppProvider(
            settings,
            manager=StubManager(),
            client_factory=lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        )

    with pytest.raises(ProviderError) as ei:
        await make(lambda r: httpx.Response(503, text="loading")).generate(spec, [])
    assert ei.value.transient
    with pytest.raises(ProviderError) as ei:
        await make(lambda r: httpx.Response(400, text="bad")).generate(spec, [])
    assert not ei.value.transient

    def boom(req):
        raise httpx.ConnectError("refused")

    with pytest.raises(ProviderError) as ei:
        await make(boom).generate(spec, [])
    assert ei.value.transient


async def test_llamacpp_falls_back_to_timings_and_estimates(llama_env):
    settings, spec, _ = llama_env

    class StubManager:
        base_url = "http://x"

        async def ensure(self, m, p):
            pass

        async def stop(self):
            pass

    chunk = {
        "choices": [{"delta": {}, "finish_reason": "stop"}],
        "timings": {"prompt_n": 5, "predicted_n": 3},
    }
    prov = LlamaCppProvider(
        settings,
        manager=StubManager(),
        client_factory=lambda: httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda r: httpx.Response(200, content=sse(delta("abcdefgh"), chunk))
            )
        ),
    )
    c = await prov.generate(spec, [])
    assert (c.tokens_in, c.tokens_out) == (5, 3)
    prov2 = LlamaCppProvider(
        settings,
        manager=StubManager(),
        client_factory=lambda: httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda r: httpx.Response(200, content=sse(delta("abcdefgh")))
            )
        ),
    )
    assert (await prov2.generate(spec, [])).tokens_out == 2  # len//4


# --- openai-compatible ---------------------------------------------------------------------


async def test_openai_compat_uses_key_and_base_url(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_KEY", "sk-abc")
    seen = {}

    def handler(req: httpx.Request):
        seen["auth"] = req.headers["authorization"]
        seen["url"] = str(req.url)
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, content=sse(delta("ok"), FINAL, "[DONE]"))

    spec = ModelSpec(
        id="m",
        provider="openai",
        kind="api",
        display_name="m",
        api_model="gpt-x",
        base_url="https://api.example.com/v1/",
        api_key_env="TEST_KEY",
    )
    prov = OpenAICompatProvider(
        make_settings(tmp_path, mock_only=False),
        client_factory=lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    c = await prov.generate(spec, [{"role": "user", "content": "x"}])
    assert c.text == "ok"
    assert seen["auth"] == "Bearer sk-abc"
    assert seen["url"] == "https://api.example.com/v1/chat/completions"
    assert seen["body"]["model"] == "gpt-x"
    assert "sk-abc" not in json.dumps(c.request)
    await prov.aclose()


async def test_openai_compat_missing_key(tmp_path, monkeypatch):
    monkeypatch.delenv("TEST_KEY2", raising=False)
    spec = ModelSpec(
        id="m", provider="openai", kind="api", display_name="m", api_key_env="TEST_KEY2"
    )
    with pytest.raises(ProviderError, match="TEST_KEY2"):
        await OpenAICompatProvider(make_settings(tmp_path)).generate(spec, [])


# --- mock -----------------------------------------------------------------------------------


def mock_spec(acc):
    return ModelSpec(
        id=f"mock{acc}", provider="mock", kind="mock", display_name="m", mock_accuracy=acc
    )


async def test_mock_is_deterministic_and_accuracy_scales():
    p = MockProvider(0.0)
    good, bad = mock_spec(0.8), mock_spec(0.5)
    hits = {0.8: 0, 0.5: 0}
    for i in range(400):
        hint = {"item_id": i, "expected": {"answer": "42"}, "kind": "gen"}
        a = await p.generate(good, [], hint=hint)
        b = await p.generate(good, [], hint=hint)
        assert a.text == b.text
        hits[0.8] += a.text.endswith("#### 42")
        hits[0.5] += (await p.generate(bad, [], hint=hint)).text.endswith("#### 42")
    assert 0.72 < hits[0.8] / 400 < 0.88
    assert 0.42 < hits[0.5] / 400 < 0.58


async def test_mock_answer_shapes():
    p = MockProvider(0.0)
    hot = mock_spec(1.0)
    cold = mock_spec(0.0)
    fields = {"a": "x", "n": 5.0}
    j = json.loads(
        (await p.generate(hot, [], hint={"item_id": 1, "expected": {"fields": fields}})).text
    )
    assert j == fields
    j2 = json.loads(
        (await p.generate(cold, [], hint={"item_id": 1, "expected": {"fields": fields}})).text
    )
    assert j2 != fields
    lab = {"label": "a", "labels": ["a", "b", "c"]}
    assert (await p.generate(hot, [], hint={"item_id": 1, "expected": lab})).text == "a"
    assert (await p.generate(cold, [], hint={"item_id": 1, "expected": lab})).text in ("b", "c")
    assert (
        await p.generate(hot, [], hint={"item_id": 1, "expected": {"answer": "Paris"}})
    ).text == "Paris"
