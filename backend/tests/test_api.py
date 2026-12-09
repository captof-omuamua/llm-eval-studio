from __future__ import annotations

import asyncio
import time

import pytest
from fastapi.testclient import TestClient

from evalstudio.api import create_app
from evalstudio.providers.base import Completion
from tests.conftest import make_settings, start_run, wait_for_run


def test_health_and_mock_only_flag(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "version": "0.1.0", "mock_only": True}


def test_cors_headers(client):
    r = client.options(
        "/api/health",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
    r = client.get("/api/health", headers={"Origin": "http://127.0.0.1:3000"})
    assert r.headers["access-control-allow-origin"] == "http://127.0.0.1:3000"
    r = client.get("/api/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_models_mock_only(client):
    ms = client.get("/api/models").json()
    assert [m["id"] for m in ms] == ["mock-good", "mock-bad"]
    m = ms[0]
    assert m["kind"] == "mock" and m["available"] is True
    required = {
        "id",
        "provider",
        "display_name",
        "kind",
        "available",
        "price_in_per_mtok",
        "price_out_per_mtok",
    }
    assert required <= set(m)
    assert "reason" not in m


def test_models_full_list_reports_unavailable_with_reason(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    from evalstudio import config

    monkeypatch.setattr(config, "ENV_FILES", ())
    s = make_settings(tmp_path, mock_only=False, models_dir=str(tmp_path / "empty"))
    with TestClient(create_app(s)) as c:
        ms = {m["id"]: m for m in c.get("/api/models").json()}
    assert ms["mock-good"]["available"]
    q = ms["qwen3-4b-q4"]
    assert q["kind"] == "local" and not q["available"] and q["reason"]
    assert q["params_b"] == 4.0 and q["quant"] == "Q4_K_M"
    g = ms["gpt-4.1-mini"]
    assert g["kind"] == "api" and g["price_in_per_mtok"] == 0.4 and g["price_out_per_mtok"] == 1.6


def test_mock_only_blocks_other_models(client):
    r = client.post(
        "/api/runs",
        json={"dataset_id": "gsm8k-100", "prompt_id": "gsm8k-cot-v2", "model_id": "gemma3-1b-q4"},
    )
    assert r.status_code == 404


def test_unavailable_model_is_rejected_with_reason(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    from evalstudio import config

    monkeypatch.setattr(config, "ENV_FILES", ())
    with TestClient(create_app(make_settings(tmp_path, mock_only=False))) as c:
        r = c.post(
            "/api/runs",
            json={
                "dataset_id": "gsm8k-100",
                "prompt_id": "gsm8k-cot-v2",
                "model_id": "gpt-4.1-mini",
            },
        )
    assert r.status_code == 400 and "OPENAI_API_KEY" in r.json()["detail"]


def test_datasets_listing(client):
    by = {d["id"]: d for d in client.get("/api/datasets").json()}
    assert set(by) == {"gsm8k-100", "banking77-10x8", "gst-invoice-extract-50"}
    assert by["gsm8k-100"]["size"] == 100 and by["gsm8k-100"]["default_scorers"] == [
        "numeric_match"
    ]
    assert by["gst-invoice-extract-50"]["default_scorers"] == ["json_valid", "json_fields"]
    assert set(by["banking77-10x8"]) == {
        "id",
        "name",
        "description",
        "task_type",
        "size",
        "default_scorers",
    }


def test_dataset_items_pagination(client):
    r = client.get("/api/datasets/gsm8k-100/items?offset=10&limit=5").json()
    assert r["total"] == 100 and [i["idx"] for i in r["items"]] == [10, 11, 12, 13, 14]
    assert set(r["items"][0]) == {"id", "idx", "input", "expected"}
    assert "question" in r["items"][0]["input"] and "answer" in r["items"][0]["expected"]
    assert (
        client.get("/api/datasets/gsm8k-100/items?offset=95&limit=50").json()["items"][-1]["idx"]
        == 99
    )
    assert client.get("/api/datasets/nope/items").status_code == 404
    assert client.get("/api/datasets/gsm8k-100/items?limit=0").status_code == 422


def test_prompts_filter(client):
    assert len(client.get("/api/prompts").json()) == 6
    p = client.get("/api/prompts?dataset_id=gsm8k-100").json()
    assert [x["id"] for x in p] == ["gsm8k-direct-v1", "gsm8k-cot-v2"]
    assert set(p[0]) == {"id", "dataset_id", "version", "name", "system", "template", "notes"}
    assert "{{question}}" in p[0]["template"]
    assert client.get("/api/prompts?dataset_id=zzz").json() == []


def test_scorers_listing(client):
    sc = client.get("/api/scorers").json()
    assert [s["id"] for s in sc] == [
        "exact_match",
        "numeric_match",
        "contains",
        "regex",
        "json_valid",
        "json_fields",
        "label_match",
        "llm_judge",
    ]
    assert {s["id"]: s["deterministic"] for s in sc}["llm_judge"] is False


def test_create_run_and_poll_to_completion(client):
    run = start_run(client, limit=15)
    assert set(run) >= {
        "id",
        "created_at",
        "finished_at",
        "status",
        "dataset_id",
        "prompt_id",
        "model_id",
        "judge_model_id",
        "scorers",
        "params",
        "error",
        "summary",
        "progress",
        "model_display_name",
    }
    assert run["status"] in ("queued", "running", "done")
    assert run["progress"]["total"] == 15 and run["model_display_name"].startswith("Mock")
    done = wait_for_run(client, run["id"])
    assert done["status"] == "done" and done["progress"] == {"done": 15, "total": 15}
    assert done["summary"]["n"] == 15 and done["finished_at"]
    assert done["scorers"] == ["numeric_match"]
    assert done["params"] == {
        "temperature": 0.0,
        "max_tokens": 512,
        "limit": 15,
        "concurrency": 4,
        "seed": 42,
    }


BASE = {"dataset_id": "gsm8k-100", "prompt_id": "gsm8k-cot-v2", "model_id": "mock-good"}


@pytest.mark.parametrize(
    "patch,status",
    [
        ({"dataset_id": "x"}, 404),
        ({"prompt_id": "x"}, 404),
        ({"model_id": "x"}, 404),
        ({"prompt_id": "intent-zeroshot-v1"}, 400),
        ({"scorers": ["nope"]}, 400),
        ({"scorers": ["llm_judge"]}, 400),
        ({"judge_model_id": "nope"}, 404),
        ({"concurrency": 0}, 422),
        ({"limit": 0}, 422),
        ({"temperature": 9}, 422),
    ],
)
def test_create_run_errors(client, patch, status):
    assert client.post("/api/runs", json={**BASE, **patch}).status_code == status


def test_create_run_missing_fields_422(client):
    assert client.post("/api/runs", json={"dataset_id": "gsm8k-100"}).status_code == 422


def test_run_with_judge_via_api(client):
    run = start_run(client, limit=10, judge_model_id="mock-good", model_id="mock-bad")
    done = wait_for_run(client, run["id"])
    assert (
        done["scorers"] == ["numeric_match", "llm_judge"] and done["judge_model_id"] == "mock-good"
    )
    assert "judge_agreement" in done["summary"]
    res = client.get(f"/api/runs/{run['id']}/results?limit=3").json()["items"]
    tr = client.get(f"/api/results/{res[0]['id']}/trace").json()["trace"]
    assert tr["judge"]["verdict"] in ("correct", "incorrect") and tr["judge"]["messages"]


def test_default_scorers_for_invoices_and_banking(client):
    a = start_run(
        client, dataset_id="gst-invoice-extract-50", prompt_id="invoice-json-v2", limit=10
    )
    b = start_run(client, dataset_id="banking77-10x8", prompt_id="intent-fewshot-v2", limit=10)
    da, db_ = wait_for_run(client, a["id"]), wait_for_run(client, b["id"])
    assert da["scorers"] == ["json_valid", "json_fields"] and da["summary"]["pass_rate"] > 0.3
    assert db_["scorers"] == ["label_match"] and db_["summary"]["pass_rate"] > 0.3


def test_run_list_filters_and_order(client):
    r1 = start_run(client, limit=3)
    wait_for_run(client, r1["id"])
    time.sleep(0.01)
    r2 = start_run(client, model_id="mock-bad", limit=3)
    wait_for_run(client, r2["id"])
    time.sleep(0.01)
    r3 = start_run(client, dataset_id="banking77-10x8", prompt_id="intent-zeroshot-v1", limit=3)
    wait_for_run(client, r3["id"])
    assert [r["id"] for r in client.get("/api/runs").json()] == [r3["id"], r2["id"], r1["id"]]
    assert [r["id"] for r in client.get("/api/runs?dataset_id=gsm8k-100").json()] == [
        r2["id"],
        r1["id"],
    ]
    assert [r["id"] for r in client.get("/api/runs?model_id=mock-bad").json()] == [r2["id"]]
    both = client.get("/api/runs?dataset_id=gsm8k-100&model_id=mock-good").json()
    assert [r["id"] for r in both] == [r1["id"]]


def test_get_unknown_run_404(client):
    for path in ("/api/runs/nope", "/api/runs/nope/results", "/api/results/999999/trace"):
        assert client.get(path).status_code == 404
    assert client.post("/api/runs/nope/cancel").status_code == 404
    assert client.delete("/api/runs/nope").status_code == 404


def test_results_filters_search_and_paging(client):
    run = start_run(client, limit=40, model_id="mock-bad")
    wait_for_run(client, run["id"])
    base = f"/api/runs/{run['id']}/results"
    allr = client.get(base + "?limit=100").json()
    assert allr["total"] == 40 and [i["idx"] for i in allr["items"]] == list(range(40))
    item = allr["items"][0]
    assert set(item) == {
        "id",
        "item_id",
        "idx",
        "input",
        "expected",
        "output",
        "passed",
        "scores",
        "latency_ms",
        "tokens_in",
        "tokens_out",
        "cost_usd",
        "error",
    }
    passed = client.get(base + "?filter=passed&limit=100").json()
    failed = client.get(base + "?filter=failed&limit=100").json()
    assert passed["total"] + failed["total"] == 40 and passed["total"] > 0 and failed["total"] > 0
    assert all(i["passed"] for i in passed["items"]) and not any(
        i["passed"] for i in failed["items"]
    )
    assert client.get(base + "?filter=errors").json()["total"] == 0
    page = client.get(base + "?offset=10&limit=5").json()
    assert page["total"] == 40 and [i["idx"] for i in page["items"]] == [10, 11, 12, 13, 14]
    word = item["input"]["question"].split()[0].lower()
    q = client.get(base + f"?q={word}&limit=100").json()
    assert 1 <= q["total"] <= 40 and any(i["idx"] == 0 for i in q["items"])
    assert client.get(base + "?q=zzzzqqqq").json()["total"] == 0
    assert client.get(base + "?filter=bogus").status_code == 422


def test_trace_shape(client):
    run = start_run(client, limit=3)
    wait_for_run(client, run["id"])
    rid = client.get(f"/api/runs/{run['id']}/results").json()["items"][0]["id"]
    t = client.get(f"/api/results/{rid}/trace").json()
    assert t["result_id"] == rid and t["run_id"] == run["id"]
    tr = t["trace"]
    assert set(tr) == {"messages", "request", "response_raw", "timings", "judge"}
    assert tr["messages"][0]["role"] == "system" and tr["messages"][-1]["role"] == "user"
    assert set(tr["timings"]) == {"started_at", "ended_at", "latency_ms", "ttft_ms"}


def test_delete_run_cascades(client):
    run = start_run(client, limit=3)
    wait_for_run(client, run["id"])
    rid = client.get(f"/api/runs/{run['id']}/results").json()["items"][0]["id"]
    assert client.delete(f"/api/runs/{run['id']}").status_code == 204
    assert client.get(f"/api/runs/{run['id']}").status_code == 404
    assert client.get(f"/api/results/{rid}/trace").status_code == 404
    assert client.get("/api/runs").json() == []


class SlowMock:
    async def prepare(self, m, c): ...
    async def aclose(self): ...

    async def generate(self, model, messages, *, hint=None, **kw):
        await asyncio.sleep(0.2)
        return Completion(text="#### 1", latency_ms=200)


def test_cancel_running_run(tmp_path):
    with TestClient(create_app(make_settings(tmp_path), {"mock": SlowMock()})) as c:
        run = start_run(c, limit=100, concurrency=2)
        time.sleep(0.5)
        r = c.post(f"/api/runs/{run['id']}/cancel")
        assert r.status_code == 200 and r.json()["status"] == "cancelled"
        again = c.get(f"/api/runs/{run['id']}").json()
        assert again["status"] == "cancelled" and again["summary"]["n"] < 100
        # cancelling a finished run is a no-op returning the run
        assert c.post(f"/api/runs/{run['id']}/cancel").json()["status"] == "cancelled"


def test_progress_visible_while_running(tmp_path):
    with TestClient(create_app(make_settings(tmp_path), {"mock": SlowMock()})) as c:
        run = start_run(c, limit=20, concurrency=2)
        time.sleep(0.7)
        cur = c.get(f"/api/runs/{run['id']}").json()
        assert cur["status"] == "running" and cur["progress"]["total"] == 20
        assert 0 < cur["progress"]["done"] < 20
        c.delete(f"/api/runs/{run['id']}")  # deleting an active run cancels it first
        assert c.get(f"/api/runs/{run['id']}").status_code == 404


def test_stale_runs_marked_failed_on_startup(tmp_path):
    s = make_settings(tmp_path)
    with TestClient(create_app(s)) as c:
        run = start_run(c, limit=2)
        wait_for_run(c, run["id"])
        from evalstudio.models import Run

        with c.app.state.session_factory() as db:
            db.get(Run, run["id"]).status = "running"
            db.commit()
    with TestClient(create_app(s)) as c2:
        r = c2.get(f"/api/runs/{run['id']}").json()
        assert r["status"] == "failed" and "restart" in r["error"]


# --- compare / leaderboard ------------------------------------------------------------------


@pytest.fixture
def two_runs(client):
    a = start_run(client, model_id="mock-bad", limit=60)
    b = start_run(client, model_id="mock-good", limit=60)
    return wait_for_run(client, a["id"]), wait_for_run(client, b["id"])


def test_compare_shape_counts_and_ordering(client, two_runs):
    base, head = two_runs
    c = client.get(f"/api/compare?base={base['id']}&head={head['id']}").json()
    assert c["base"]["id"] == base["id"] and c["head"]["id"] == head["id"]
    assert set(c["delta"]) == {
        "pass_rate",
        "latency_p50_ms",
        "latency_p95_ms",
        "cost_usd",
        "tokens_out",
    }
    bs, hs = base["summary"], head["summary"]
    assert c["delta"]["pass_rate"] == pytest.approx(hs["pass_rate"] - bs["pass_rate"], abs=1e-3)
    assert c["delta"]["latency_p50_ms"] == pytest.approx(
        hs["latency_ms"]["p50"] - bs["latency_ms"]["p50"], abs=1e-3
    )
    counts = c["counts"]
    assert set(counts) == {"improved", "regressed", "same_pass", "same_fail"}
    assert sum(counts.values()) == len(c["items"]) == 60
    assert counts["improved"] + counts["same_pass"] == round(hs["pass_rate"] * 60)
    assert counts["regressed"] + counts["same_pass"] == round(bs["pass_rate"] * 60)
    order = {"regressed": 0, "improved": 1, "same_fail": 2, "same_pass": 3}
    keys = [(order[i["change"]], i["idx"]) for i in c["items"]]
    assert keys == sorted(keys)
    it = c["items"][0]
    assert set(it) == {"item_id", "idx", "input", "expected", "base", "head", "change"}
    assert set(it["base"]) == {"output", "passed", "scores", "latency_ms"}
    expect = {
        (True, True): "same_pass",
        (True, False): "regressed",
        (False, True): "improved",
        (False, False): "same_fail",
    }
    for i in c["items"]:
        assert i["change"] == expect[(i["base"]["passed"], i["head"]["passed"])]


def test_compare_swapped_inverts(client, two_runs):
    base, head = two_runs
    fwd = client.get(f"/api/compare?base={base['id']}&head={head['id']}").json()
    rev = client.get(f"/api/compare?base={head['id']}&head={base['id']}").json()
    assert fwd["counts"]["improved"] == rev["counts"]["regressed"]
    assert fwd["delta"]["pass_rate"] == pytest.approx(-rev["delta"]["pass_rate"])


def test_compare_only_overlapping_items(client):
    a = wait_for_run(client, start_run(client, limit=10)["id"])
    b = wait_for_run(client, start_run(client, limit=25)["id"])
    c = client.get(f"/api/compare?base={a['id']}&head={b['id']}").json()
    assert len(c["items"]) == 10


def test_compare_dataset_mismatch_400(client):
    a = wait_for_run(client, start_run(client, limit=3)["id"])
    b = wait_for_run(
        client,
        start_run(client, dataset_id="banking77-10x8", prompt_id="intent-zeroshot-v1", limit=3)[
            "id"
        ],
    )
    r = client.get(f"/api/compare?base={a['id']}&head={b['id']}")
    assert r.status_code == 400 and "different datasets" in r.json()["detail"]


def test_compare_unknown_run_404_and_missing_params_422(client, two_runs):
    base, _ = two_runs
    assert client.get(f"/api/compare?base={base['id']}&head=nope").status_code == 404
    assert client.get("/api/compare?base=x").status_code == 422


def test_leaderboard_best_run_per_model_prompt(client):
    for m in ("mock-good", "mock-bad"):
        for p in ("gsm8k-cot-v2", "gsm8k-direct-v1"):
            wait_for_run(client, start_run(client, model_id=m, prompt_id=p, limit=40)["id"])
    # a second, smaller run of the same combination must not add another entry
    wait_for_run(client, start_run(client, model_id="mock-good", limit=5)["id"])
    other = wait_for_run(
        client,
        start_run(client, dataset_id="banking77-10x8", prompt_id="intent-zeroshot-v1", limit=5)[
            "id"
        ],
    )
    lb = client.get("/api/leaderboard?dataset_id=gsm8k-100").json()
    assert len(lb) == 4
    assert {(e["model_id"], e["prompt_id"]) for e in lb} == {
        (m, p) for m in ("mock-good", "mock-bad") for p in ("gsm8k-cot-v2", "gsm8k-direct-v1")
    }
    rates = [e["pass_rate"] for e in lb]
    assert rates == sorted(rates, reverse=True)
    assert set(lb[0]) >= {
        "model_id",
        "display_name",
        "prompt_id",
        "run_id",
        "pass_rate",
        "p50_ms",
        "p95_ms",
        "tokens_per_s",
        "cost_usd",
        "energy_wh",
        "n",
    }
    assert lb[0]["display_name"].startswith("Mock")
    everything = client.get("/api/leaderboard").json()
    assert len(everything) == 5 and other["id"] in [x["run_id"] for x in everything]
    assert client.get("/api/leaderboard?dataset_id=none").json() == []
