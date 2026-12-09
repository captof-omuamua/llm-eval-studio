from __future__ import annotations

import pytest

from evalstudio.summary import ResultRow, cohens_kappa, compute_summary, percentile


def test_percentile_linear_interpolation():
    xs = [10, 20, 30, 40]
    assert percentile(xs, 50) == 25
    assert percentile(xs, 0) == 10
    assert percentile(xs, 100) == 40
    assert percentile(xs, 95) == pytest.approx(38.5)
    assert percentile([5], 95) == 5
    assert percentile([], 50) == 0.0


def test_percentile_unsorted_and_100_values():
    xs = list(range(100, 0, -1))
    assert percentile(xs, 50) == pytest.approx(50.5)
    assert percentile(xs, 95) == pytest.approx(95.05)


def test_kappa_perfect_none_and_known_value():
    assert cohens_kappa([True, False, True], [True, False, True]) == 1.0
    assert cohens_kappa([True, False, True, False], [False, True, False, True]) == -1.0
    # po = 0.8, pa = 0.5, pb = 0.5 -> pe = 0.5, kappa = 0.6
    a = [True] * 5 + [False] * 5
    b = [True] * 4 + [False] + [False] * 4 + [True]
    assert cohens_kappa(a, b) == pytest.approx(0.6)
    # degenerate: everything True on both sides
    assert cohens_kappa([True] * 4, [True] * 4) == 1.0
    assert cohens_kappa([True] * 4, [False] * 4) == 0.0
    assert cohens_kappa([], []) == 0.0


def row(passed=True, lat=100.0, err=None, scores=None, tin=10, tout=20, cost=0.0):
    return ResultRow(err, passed, lat, tin, tout, cost, scores or {})


def sc(passed):
    return {"score": 1.0 if passed else 0.0, "passed": passed, "detail": ""}


def test_compute_summary_basic():
    rows = [
        row(True, 100, scores={"numeric_match": sc(True)}, cost=0.001),
        row(False, 200, scores={"numeric_match": sc(False)}, cost=0.002),
        row(True, 300, scores={"numeric_match": sc(True)}, cost=0.003),
        row(False, 0, err="boom", cost=0.0, tin=0, tout=0),
    ]
    s = compute_summary(
        rows,
        scorers=["numeric_match"],
        deterministic=["numeric_match"],
        wall_s=2.0,
        energy_wh=0.5,
        energy_price_inr_per_kwh=8,
    )
    assert s["n"] == 4 and s["n_errors"] == 1
    assert s["pass_rate"] == 0.5
    assert s["scores"]["numeric_match"] == {"mean": 0.5, "pass_rate": 0.5}
    assert s["latency_ms"] == {"mean": 200.0, "p50": 200.0, "p95": 290.0}
    assert s["tokens_in"] == 30 and s["tokens_out"] == 60
    assert s["tokens_per_s"] == 30.0
    assert s["cost_usd"] == pytest.approx(0.006)
    assert s["energy_wh"] == 0.5 and s["energy_cost_inr"] == pytest.approx(0.004)
    assert s["wall_s"] == 2.0
    assert "judge_agreement" not in s


def test_compute_summary_no_energy_is_null():
    s = compute_summary([row(scores={"x": sc(True)})], scorers=["x"], deterministic=["x"], wall_s=1)
    assert s["energy_wh"] is None and s["energy_cost_inr"] is None


def test_compute_summary_empty():
    s = compute_summary([], scorers=["x"], deterministic=["x"], wall_s=0)
    assert s["n"] == 0 and s["pass_rate"] == 0.0 and s["tokens_per_s"] == 0.0


def test_judge_agreement_matches_manual_kappa():
    det = [True, True, True, False, False, False, True, False]
    jud = [True, True, False, False, False, True, True, False]
    rows = [
        row(d, scores={"numeric_match": sc(d), "llm_judge": sc(j)})
        for d, j in zip(det, jud, strict=True)
    ]
    s = compute_summary(
        rows, scorers=["numeric_match", "llm_judge"], deterministic=["numeric_match"], wall_s=1
    )
    ja = s["judge_agreement"]
    assert ja["vs"] == "numeric_match" and ja["n"] == 8
    assert ja["agree"] == pytest.approx(0.75)
    assert ja["kappa"] == pytest.approx(0.5)
    assert s["scores"]["llm_judge"]["pass_rate"] == pytest.approx(0.5)


def test_judge_agreement_only_with_deterministic_scorer():
    rows = [row(True, scores={"llm_judge": sc(True)})]
    s = compute_summary(rows, scorers=["llm_judge"], deterministic=["numeric_match"], wall_s=1)
    assert "judge_agreement" not in s


def test_summary_gen_wall_used_for_throughput():
    rows = [row(tout=100, scores={"x": sc(True)})]
    s = compute_summary(rows, scorers=["x"], deterministic=["x"], wall_s=10, gen_wall_s=2)
    assert s["tokens_per_s"] == 50.0 and s["wall_s"] == 10
