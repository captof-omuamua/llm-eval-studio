from __future__ import annotations

import asyncio
import json

import pytest
from sqlalchemy import select

from evalstudio.models import Result, Run
from evalstudio.providers.base import Completion, ProviderError
from evalstudio.providers.hub import ProviderHub
from evalstudio.providers.mock import MockProvider
from evalstudio.registry import load_models
from evalstudio.runner import compute_passed
from evalstudio.services import RunRequest, RunRequestError, create_run


def new_run(factory, settings, **kw):
    req = RunRequest(
        **{"dataset_id": "gsm8k-100", "prompt_id": "gsm8k-cot-v2", "model_id": "mock-good", **kw}
    )
    with factory() as s:
        return create_run(s, load_models(settings), req).id


def get_run(factory, run_id) -> Run:
    with factory() as s:
        return s.get(Run, run_id)


def get_results(factory, run_id):
    with factory() as s:
        return list(s.scalars(select(Result).where(Result.run_id == run_id).order_by(Result.id)))


async def test_end_to_end_mock_run(env):
    settings, factory, manager, _ = env
    rid = new_run(factory, settings, limit=30)
    await manager.start(rid)
    run = get_run(factory, rid)
    assert run.status == "done" and run.error is None and run.finished_at is not None
    assert (run.progress_done, run.progress_total) == (30, 30)
    s = run.summary
    assert s["n"] == 30 and s["n_errors"] == 0
    assert 0.5 < s["pass_rate"] <= 1.0
    assert set(s["scores"]) == {"numeric_match"}
    assert s["latency_ms"]["p95"] >= s["latency_ms"]["p50"] >= 0
    assert s["energy_wh"] is None
    rs = get_results(factory, rid)
    assert len(rs) == 30
    r = rs[0]
    assert (
        r.trace["messages"][-1]["role"] == "user" and "####" in r.trace["messages"][-1]["content"]
    )
    assert r.trace["timings"]["latency_ms"] == r.latency_ms
    assert r.trace["judge"] is None
    assert r.scores["numeric_match"]["passed"] == r.passed


async def test_mock_models_have_distinct_accuracy(env):
    settings, factory, manager, _ = env
    a = new_run(factory, settings, model_id="mock-good")
    b = new_run(factory, settings, model_id="mock-bad")
    await asyncio.gather(manager.start(a), manager.start(b))
    pa, pb = get_run(factory, a).summary["pass_rate"], get_run(factory, b).summary["pass_rate"]
    assert pa > pb


async def test_limit_and_concurrency_params_persisted(env):
    settings, factory, manager, _ = env
    rid = new_run(factory, settings, limit=7, concurrency=2, temperature=0.3, max_tokens=99)
    await manager.start(rid)
    run = get_run(factory, rid)
    assert run.params == {
        "temperature": 0.3,
        "max_tokens": 99,
        "limit": 7,
        "concurrency": 2,
        "seed": 42,
    }
    assert run.summary["n"] == 7


async def test_judge_phase_with_fake_judge(env):
    settings, factory, manager, hub = env

    class FakeJudge:
        calls = 0

        async def prepare(self, model, c):
            self.prepared = model.id

        async def aclose(self):
            pass

        async def generate(self, model, messages, **kw):
            FakeJudge.calls += 1
            idx = kw["hint"]["item_id"]
            text = json.dumps(
                {"verdict": "correct" if idx % 2 else "incorrect", "reason": f"r{idx}"}
            )
            return Completion(
                text=text, tokens_in=10, tokens_out=5, latency_ms=1, response_raw={"x": 1}
            )

    fake = FakeJudge()
    mock = MockProvider(0.0)
    manager.hub = ProviderHub(settings, {"mock": mock})
    # mock-bad plays the judge; route its calls to the fake by swapping its provider
    orig_get = manager.hub.get
    manager.hub.get = lambda m: fake if m.id == "mock-bad" else orig_get(m)
    rid = new_run(factory, settings, limit=12, judge_model_id="mock-bad")
    await manager.start(rid)
    run = get_run(factory, rid)
    assert run.status == "done" and run.scorers == ["numeric_match", "llm_judge"]
    assert FakeJudge.calls == 12
    s = run.summary
    assert "llm_judge" in s["scores"]
    ja = s["judge_agreement"]
    assert ja["vs"] == "numeric_match" and ja["n"] == 12 and -1 <= ja["kappa"] <= 1
    for r in get_results(factory, rid):
        j = r.trace["judge"]
        assert j["verdict"] in ("correct", "incorrect") and j["reasoning"].startswith("r")
        assert j["messages"][0]["role"] == "system"
        assert r.scores["llm_judge"]["passed"] == (j["verdict"] == "correct")
        # pass rule: deterministic scorer decides, the judge does not override it
        assert r.passed == r.scores["numeric_match"]["passed"]
    assert get_run(factory, rid).progress_done == 12


async def test_judge_only_decides_when_no_deterministic_scorer(env):
    settings, factory, manager, _ = env
    rid = new_run(factory, settings, limit=20, scorers=["llm_judge"], judge_model_id="mock-good")
    await manager.start(rid)
    rs = get_results(factory, rid)
    assert all(r.passed == r.scores["llm_judge"]["passed"] for r in rs)
    assert "judge_agreement" not in get_run(factory, rid).summary


async def test_judge_unparsable_and_error_are_failures_not_crashes(env):
    settings, factory, manager, _ = env
    n = {"i": 0}

    class Weird:
        async def prepare(self, m, c): ...
        async def aclose(self): ...

        async def generate(self, model, messages, **kw):
            n["i"] += 1
            if n["i"] % 2:
                return Completion(text="hmm hard to say", tokens_out=3)
            raise ProviderError("judge down")

    manager.hub.get = lambda m: Weird() if m.id == "mock-bad" else MockProvider(0.0)
    rid = new_run(factory, settings, limit=4, scorers=["llm_judge"], judge_model_id="mock-bad")
    await manager.start(rid)
    run = get_run(factory, rid)
    assert run.status == "done"
    details = [r.scores["llm_judge"]["detail"] for r in get_results(factory, rid)]
    assert any("unparsable" in d for d in details) and any("judge error" in d for d in details)
    assert run.summary["pass_rate"] == 0.0


class Flaky:
    """Fails transiently `fail_times` per item, or permanently for chosen items."""

    def __init__(self, fail_times=2, permanent=()):
        self.fail_times, self.permanent, self.attempts = fail_times, set(permanent), {}

    async def prepare(self, m, c): ...
    async def aclose(self): ...

    async def generate(self, model, messages, *, hint=None, **kw):
        k = hint["item_id"]
        self.attempts[k] = self.attempts.get(k, 0) + 1
        if k in self.permanent:
            raise ProviderError("bad request", transient=False)
        if self.attempts[k] <= self.fail_times:
            raise ProviderError("503 busy", transient=True)
        return Completion(
            text="#### " + hint["expected"]["answer"], tokens_in=3, tokens_out=2, latency_ms=5
        )


async def test_transient_errors_retried_twice_then_succeed(env):
    settings, factory, manager, _ = env
    flaky = Flaky(fail_times=2)
    manager.hub.get = lambda m: flaky
    rid = new_run(factory, settings, limit=5)
    await manager.start(rid)
    run = get_run(factory, rid)
    assert run.summary["n_errors"] == 0 and run.summary["pass_rate"] == 1.0
    assert set(flaky.attempts.values()) == {3}


async def test_transient_errors_give_up_after_two_retries(env):
    settings, factory, manager, _ = env
    flaky = Flaky(fail_times=99)
    manager.hub.get = lambda m: flaky
    rid = new_run(factory, settings, limit=3)
    await manager.start(rid)
    run = get_run(factory, rid)
    assert run.status == "done"  # per-item errors never fail the run
    assert run.summary["n_errors"] == 3 and run.summary["pass_rate"] == 0.0
    assert set(flaky.attempts.values()) == {3}
    r = get_results(factory, rid)[0]
    assert r.error and "ProviderError" in r.error and r.passed is False and r.scores == {}


async def test_permanent_error_not_retried_and_other_items_continue(env):
    settings, factory, manager, _ = env
    with factory() as s:
        from evalstudio.models import DatasetItem

        first_id = s.scalars(
            select(DatasetItem.id)
            .where(DatasetItem.dataset_id == "gsm8k-100")
            .order_by(DatasetItem.idx)
        ).first()
    flaky = Flaky(fail_times=0, permanent={first_id})
    manager.hub.get = lambda m: flaky
    rid = new_run(factory, settings, limit=5)
    await manager.start(rid)
    run = get_run(factory, rid)
    assert flaky.attempts[first_id] == 1
    assert run.summary["n_errors"] == 1 and run.summary["pass_rate"] == pytest.approx(0.8)


async def test_template_error_recorded_per_item(env):
    settings, factory, manager, _ = env
    with factory() as s:
        from evalstudio.models import Prompt

        s.get(Prompt, "gsm8k-cot-v2").template = "Solve {{nonexistent}}"
        s.commit()
    rid = new_run(factory, settings, limit=2)
    await manager.start(rid)
    run = get_run(factory, rid)
    assert run.status == "done" and run.summary["n_errors"] == 2
    assert "nonexistent" in get_results(factory, rid)[0].error


async def test_cancellation_marks_run_cancelled_and_keeps_partial_results(env):
    settings, factory, manager, _ = env

    class Slow:
        async def prepare(self, m, c): ...
        async def aclose(self): ...

        async def generate(self, model, messages, *, hint=None, **kw):
            await asyncio.sleep(0.05 if hint["item_id"] % 2 else 30)
            return Completion(text="#### 1", latency_ms=1)

    manager.hub.get = lambda m: Slow()
    rid = new_run(factory, settings, limit=10, concurrency=10)
    manager.start(rid)
    await asyncio.sleep(0.4)
    assert manager.is_active(rid)
    await manager.cancel(rid)
    run = get_run(factory, rid)
    assert run.status == "cancelled" and run.finished_at is not None
    assert 0 < len(get_results(factory, rid)) < 10
    assert run.summary["n"] == len(get_results(factory, rid))
    assert not manager.is_active(rid)


async def test_progress_is_persisted_while_running(env):
    settings, factory, manager, _ = env
    gate = asyncio.Event()

    class Gated:
        async def prepare(self, m, c): ...
        async def aclose(self): ...

        async def generate(self, model, messages, *, hint=None, **kw):
            if hint["item_id"] % 3 == 0:
                await gate.wait()
            return Completion(text="#### 1", latency_ms=1)

    manager.hub.get = lambda m: Gated()
    rid = new_run(factory, settings, limit=9, concurrency=9)
    task = manager.start(rid)
    await asyncio.sleep(0.3)
    run = get_run(factory, rid)
    assert run.status == "running" and run.progress_total == 9 and 0 < run.progress_done < 9
    gate.set()
    await task
    assert get_run(factory, rid).progress_done == 9


async def test_bounded_concurrency(env):
    settings, factory, manager, _ = env
    cur = {"n": 0, "max": 0}

    class Counter:
        async def prepare(self, m, c): ...
        async def aclose(self): ...

        async def generate(self, model, messages, **kw):
            cur["n"] += 1
            cur["max"] = max(cur["max"], cur["n"])
            await asyncio.sleep(0.01)
            cur["n"] -= 1
            return Completion(text="#### 1", latency_ms=1)

    manager.hub.get = lambda m: Counter()
    rid = new_run(factory, settings, limit=20, concurrency=3)
    await manager.start(rid)
    assert cur["max"] == 3


async def test_provider_prepare_failure_fails_the_run(env):
    settings, factory, manager, _ = env

    class Broken:
        async def prepare(self, m, c):
            raise ProviderError("llama-server exited with code 1")

        async def aclose(self): ...

    manager.hub.get = lambda m: Broken()
    rid = new_run(factory, settings, limit=2)
    await manager.start(rid)
    run = get_run(factory, rid)
    assert run.status == "failed" and "llama-server exited" in run.error


async def test_mark_stale_runs(env):
    settings, factory, manager, _ = env
    rid = new_run(factory, settings)
    with factory() as s:
        s.get(Run, rid).status = "running"
        s.commit()
    assert manager.mark_stale() == 1
    run = get_run(factory, rid)
    assert run.status == "failed" and "restart" in run.error


async def test_local_runs_use_energy_sampler(env, monkeypatch):
    settings, factory, manager, _ = env
    from evalstudio import runner
    from evalstudio.registry import ModelSpec

    class FakeNvml:
        def nvmlInit(self): ...
        def nvmlShutdown(self): ...
        def nvmlDeviceGetHandleByIndex(self, i):
            return 1

        def nvmlDeviceGetPowerUsage(self, h):
            return 100_000  # 100 W

    real = runner.EnergySampler
    monkeypatch.setattr(runner, "EnergySampler", lambda: real(interval_s=0.01, nvml=FakeNvml()))
    local = ModelSpec(
        id="fake-local", provider="mock", kind="local", display_name="fl", mock_accuracy=1.0
    )
    manager.models_loader = lambda: [*load_models(settings), local]
    with factory() as s:
        req = RunRequest(
            dataset_id="gsm8k-100", prompt_id="gsm8k-cot-v2", model_id="fake-local", limit=5
        )
        rid = create_run(s, manager.models_loader(), req).id
    hub = ProviderHub(settings, {"mock": MockProvider(0.02)})
    manager.hub = hub
    await manager.start(rid)
    s = get_run(factory, rid).summary
    assert s["energy_wh"] is not None and s["energy_wh"] > 0
    assert s["energy_wh"] == pytest.approx(100 * s["wall_s"] / 3600, rel=0.5)
    assert s["energy_cost_inr"] == pytest.approx(s["energy_wh"] / 1000 * 8, rel=0.05)


def test_compute_passed_rule():
    sc = lambda p: {"passed": p}  # noqa: E731
    assert compute_passed(["numeric_match"], {"numeric_match": sc(True)})
    assert not compute_passed(
        ["numeric_match", "llm_judge"], {"numeric_match": sc(False), "llm_judge": sc(True)}
    )
    assert compute_passed(
        ["json_valid", "json_fields"], {"json_valid": sc(True), "json_fields": sc(True)}
    )
    assert not compute_passed(
        ["json_valid", "json_fields"], {"json_valid": sc(True), "json_fields": sc(False)}
    )
    assert compute_passed(["llm_judge"], {"llm_judge": sc(True)})
    assert not compute_passed(["llm_judge"], {})
    assert not compute_passed(["numeric_match"], {})


def test_create_run_validation(env):
    settings, factory, _, _ = env
    ms = load_models(settings)

    def bad(status, **kw):
        base = dict(dataset_id="gsm8k-100", prompt_id="gsm8k-cot-v2", model_id="mock-good")
        with factory() as s, pytest.raises(RunRequestError) as ei:
            create_run(s, ms, RunRequest(**{**base, **kw}))
        assert ei.value.status == status, ei.value.message

    bad(404, dataset_id="nope")
    bad(404, prompt_id="nope")
    bad(404, model_id="nope")
    bad(400, prompt_id="intent-zeroshot-v1")
    bad(400, scorers=["bogus"])
    bad(400, scorers=["llm_judge"])
    bad(404, judge_model_id="nope")
    bad(400, concurrency=0)
    bad(400, limit=0)
