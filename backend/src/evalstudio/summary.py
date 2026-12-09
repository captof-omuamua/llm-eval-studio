"""Run summary maths (see DESIGN.md)."""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass


def percentile(values: Sequence[float], q: float) -> float:
    """Linear-interpolation percentile (same as numpy's default). q in [0, 100]."""
    if not values:
        return 0.0
    xs = sorted(values)
    if len(xs) == 1:
        return float(xs[0])
    pos = (len(xs) - 1) * q / 100.0
    lo = math.floor(pos)
    hi = math.ceil(pos)
    return float(xs[lo] + (xs[hi] - xs[lo]) * (pos - lo))


def cohens_kappa(a: Sequence[bool], b: Sequence[bool]) -> float:
    n = len(a)
    if n == 0:
        return 0.0
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    if math.isclose(pe, 1.0):
        return 1.0 if math.isclose(po, 1.0) else 0.0
    return (po - pe) / (1 - pe)


@dataclass
class ResultRow:
    """The subset of a result row the summary needs."""

    error: str | None
    passed: bool
    latency_ms: float
    tokens_in: int
    tokens_out: int
    cost_usd: float
    scores: dict


def compute_summary(
    rows: Iterable[ResultRow],
    *,
    scorers: Sequence[str],
    deterministic: Sequence[str],
    wall_s: float,
    gen_wall_s: float | None = None,
    energy_wh: float | None = None,
    energy_price_inr_per_kwh: float = 8.0,
    judge_cost_usd: float | None = None,
) -> dict:
    rows = list(rows)
    n = len(rows)
    ok_rows = [r for r in rows if not r.error]
    lat = [r.latency_ms for r in ok_rows]
    tokens_out = sum(r.tokens_out for r in rows)
    gen_wall = gen_wall_s if gen_wall_s is not None else wall_s

    per_scorer: dict[str, dict] = {}
    for sid in scorers:
        scored = [r.scores[sid] for r in rows if sid in r.scores]
        if not scored and not rows:
            continue
        # items without a score (errors) count as 0 / failed so numbers line up with pass_rate
        per_scorer[sid] = {
            "mean": round(sum(s["score"] for s in scored) / n, 4) if n else 0.0,
            "pass_rate": round(sum(1 for s in scored if s["passed"]) / n, 4) if n else 0.0,
        }

    summary: dict = {
        "n": n,
        "n_errors": n - len(ok_rows),
        "pass_rate": round(sum(1 for r in rows if r.passed) / n, 4) if n else 0.0,
        "scores": per_scorer,
        "latency_ms": {
            "mean": round(sum(lat) / len(lat), 1) if lat else 0.0,
            "p50": round(percentile(lat, 50), 1),
            "p95": round(percentile(lat, 95), 1),
        },
        "tokens_in": sum(r.tokens_in for r in rows),
        "tokens_out": tokens_out,
        "tokens_per_s": round(tokens_out / gen_wall, 1) if gen_wall > 0 else 0.0,
        "cost_usd": round(sum(r.cost_usd for r in rows), 6),
        "energy_wh": round(energy_wh, 5) if energy_wh is not None else None,
        "energy_cost_inr": (
            round(energy_wh / 1000 * energy_price_inr_per_kwh, 6) if energy_wh is not None else None
        ),
        "wall_s": round(wall_s, 2),
    }
    if judge_cost_usd is not None:
        summary["judge_cost_usd"] = round(judge_cost_usd, 6)

    det = next((s for s in scorers if s in deterministic), None)
    if "llm_judge" in scorers and det is not None:
        both = [r for r in ok_rows if "llm_judge" in r.scores and det in r.scores]
        if both:
            ja = [r.scores["llm_judge"]["passed"] for r in both]
            da = [r.scores[det]["passed"] for r in both]
            summary["judge_agreement"] = {
                "vs": det,
                "agree": round(sum(x == y for x, y in zip(ja, da, strict=True)) / len(both), 4),
                "kappa": round(cohens_kappa(ja, da), 4),
                "n": len(both),
            }
    return summary
