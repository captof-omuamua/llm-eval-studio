from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from . import exact
from .exact import ScoreResult


@dataclass(frozen=True)
class ScorerInfo:
    id: str
    name: str
    description: str
    deterministic: bool


SCORER_INFOS: list[ScorerInfo] = [
    ScorerInfo(
        "exact_match", "Exact match", "Normalised string equality with expected.answer.", True
    ),
    ScorerInfo(
        "numeric_match",
        "Numeric match",
        "Final number in the output (handles 1,234, $, ####, \\boxed{}) equals expected.answer.",
        True,
    ),
    ScorerInfo(
        "contains", "Contains", "expected.answer appears in the output (case-insensitive).", True
    ),
    ScorerInfo("regex", "Regex", "expected.pattern matches the output.", True),
    ScorerInfo(
        "json_valid",
        "JSON valid",
        "Output (or a fenced/embedded block) parses as a JSON object.",
        True,
    ),
    ScorerInfo(
        "json_fields",
        "JSON fields",
        "Per-field match against expected.fields; score = fraction of fields correct.",
        True,
    ),
    ScorerInfo(
        "label_match",
        "Label match",
        "Output equals expected.label, or it is the only allowed label mentioned.",
        True,
    ),
    ScorerInfo(
        "llm_judge",
        "LLM judge",
        "A judge model compares the output with the reference and returns a verdict.",
        False,
    ),
]

DETERMINISTIC: dict[str, Callable[[str, dict], ScoreResult]] = {
    "exact_match": exact.exact_match,
    "numeric_match": exact.numeric_match,
    "contains": exact.contains,
    "regex": exact.regex,
    "json_valid": exact.json_valid,
    "json_fields": exact.json_fields,
    "label_match": exact.label_match,
}

SCORER_IDS = [s.id for s in SCORER_INFOS]


def run_deterministic(scorer_ids: list[str], output: str, expected: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for sid in scorer_ids:
        fn = DETERMINISTIC.get(sid)
        if fn is None:
            continue
        try:
            out[sid] = fn(output, expected).to_dict()
        except Exception as e:  # a scorer must never crash a run
            out[sid] = ScoreResult(0.0, False, f"scorer error: {e}").to_dict()
    return out
