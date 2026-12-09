from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from evalstudio.cli import app
from evalstudio.energy import EnergySampler, energy_wh_from_samples


def test_integration_constant_power():
    samples = [(0.0, 100.0), (1.0, 100.0), (2.0, 100.0)]
    assert energy_wh_from_samples(samples, [(0.0, 2.0)]) == pytest.approx(200 / 3600)


def test_integration_linear_ramp_and_clipping():
    samples = [(0.0, 0.0), (10.0, 100.0)]
    # mean power over the window [0, 10] is 50 W
    assert energy_wh_from_samples(samples, [(0.0, 10.0)]) == pytest.approx(500 / 3600)
    # window [5, 10]: power 50 -> 100, mean 75 W for 5 s
    assert energy_wh_from_samples(samples, [(5.0, 10.0)]) == pytest.approx(375 / 3600)


def test_integration_multiple_windows_skip_gaps_and_extend_edges():
    samples = [(1.0, 60.0), (2.0, 60.0), (3.0, 60.0)]
    # two windows 1 s each, a gap between them is not counted
    assert energy_wh_from_samples(samples, [(1.0, 2.0), (2.5, 3.0)]) == pytest.approx(90 / 3600)
    # window starting before the first sample extends the first value backwards
    assert energy_wh_from_samples(samples, [(0.0, 1.0)]) == pytest.approx(60 / 3600)
    assert energy_wh_from_samples(samples, [(2.0, 2.0)]) == 0.0


def test_sampler_unavailable_returns_none():
    class Broken:
        def nvmlInit(self):
            raise RuntimeError("no NVIDIA driver")

    s = EnergySampler(nvml=Broken())
    assert s.start() is False and s.available is False
    assert s.energy_wh([(0, 1)]) is None
    s.stop()


def test_sampler_collects_samples_in_thread():
    class Fake:
        n = 0

        def nvmlInit(self): ...
        def nvmlShutdown(self): ...
        def nvmlDeviceGetHandleByIndex(self, i):
            return 0

        def nvmlDeviceGetPowerUsage(self, h):
            return 50_000

    import time

    s = EnergySampler(interval_s=0.01, nvml=Fake())
    assert s.start()
    t0 = time.monotonic()
    time.sleep(0.15)
    s.stop()
    t1 = time.monotonic()
    assert len(s.samples) >= 5
    wh = s.energy_wh([(t0, t1)])
    assert wh == pytest.approx(50 * (t1 - t0) / 3600, rel=0.2)


@pytest.fixture
def cli_env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'cli.db').as_posix()}")
    monkeypatch.setenv("EVALSTUDIO_MOCK_ONLY", "1")
    monkeypatch.setenv("EVALSTUDIO_MOCK_LATENCY_SCALE", "0")
    return tmp_path


def test_cli_seed_run_list_compare(cli_env):
    r = CliRunner()
    res = r.invoke(app, ["seed"])
    assert res.exit_code == 0 and json.loads(res.stdout)["datasets"] == 3
    out = cli_env / "run.json"
    res = r.invoke(
        app,
        [
            "run",
            "--dataset",
            "gsm8k-100",
            "--prompt",
            "gsm8k-cot-v2",
            "--model",
            "mock-good",
            "--limit",
            "10",
            "--json-out",
            str(out),
        ],
    )
    assert res.exit_code == 0, res.output
    first = json.loads(out.read_text())
    assert first["status"] == "done" and first["summary"]["n"] == 10
    res = r.invoke(
        app,
        [
            "run",
            "--dataset",
            "gsm8k-100",
            "--prompt",
            "gsm8k-cot-v2",
            "--model",
            "mock-bad",
            "--limit",
            "10",
            "--judge",
            "mock-good",
        ],
    )
    assert res.exit_code == 0
    assert "judge_agreement" in res.stdout
    lst = r.invoke(app, ["list"])
    assert lst.exit_code == 0 and first["id"] in lst.stdout and "mock-bad" in lst.stdout
    new_id = [x for x in lst.stdout.split() if len(x) == 8 and x != first["id"] and x.isalnum()][0]
    cmp = r.invoke(app, ["compare", first["id"], new_id])
    assert cmp.exit_code == 0 and "counts:" in cmp.stdout


def test_cli_run_rejects_bad_input(cli_env):
    res = CliRunner().invoke(
        app, ["run", "--dataset", "nope", "--prompt", "x", "--model", "mock-good"]
    )
    assert res.exit_code == 2 and "not found" in res.output
