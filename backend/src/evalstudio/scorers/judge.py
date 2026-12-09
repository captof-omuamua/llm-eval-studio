"""LLM-as-judge scorer: prompt building and robust verdict parsing."""

from __future__ import annotations

import json
import re

from .exact import ScoreResult, extract_json_object

JUDGE_SYSTEM = (
    "You are a strict grader. Compare a candidate answer with the reference answer. "
    "Reply with a single JSON object and nothing else: "
    '{"verdict": "correct" | "incorrect", "reason": "<one short sentence>"}'
)


def reference_text(expected: dict) -> str:
    if "answer" in expected:
        return str(expected["answer"])
    if "label" in expected:
        return str(expected["label"])
    if "fields" in expected:
        return json.dumps(expected["fields"], ensure_ascii=False)
    return json.dumps(expected, ensure_ascii=False)


def question_text(item_input: dict) -> str:
    for key in ("question", "text", "document"):
        if key in item_input:
            return str(item_input[key])
    return json.dumps(item_input, ensure_ascii=False)


def build_judge_messages(item_input: dict, expected: dict, output: str) -> list[dict]:
    user = (
        f"Question:\n{question_text(item_input)}\n\n"
        f"Reference answer:\n{reference_text(expected)}\n\n"
        f"Candidate output:\n{output}\n\n"
        "Does the candidate reach the same final answer as the reference? "
        'Reply only with JSON: {"verdict": "correct" or "incorrect", "reason": "..."}'
    )
    return [{"role": "system", "content": JUDGE_SYSTEM}, {"role": "user", "content": user}]


_VERDICT_RE = re.compile(r"verdict\W{0,4}(incorrect|correct)", re.IGNORECASE)
_REASON_RE = re.compile(r'"?reason"?\s*[:=]\s*"([^"]*)', re.IGNORECASE)


def parse_verdict(text: str) -> tuple[str | None, str]:
    """Return (verdict | None, reasoning). Tolerates fences, prose, and broken JSON."""
    obj = extract_json_object(text)
    if obj is not None:
        v = str(obj.get("verdict", "")).strip().casefold()
        if v in ("correct", "incorrect"):
            return v, str(obj.get("reason", ""))
    m = _VERDICT_RE.search(text)
    if m:
        r = _REASON_RE.search(text)
        return m.group(1).casefold(), r.group(1) if r else ""
    words = re.findall(r"\b(incorrect|correct)\b", text, re.IGNORECASE)
    if words:
        return words[-1].casefold(), text.strip()[:300]
    return None, text.strip()[:300]


def verdict_to_score(verdict: str | None, reasoning: str) -> ScoreResult:
    if verdict is None:
        return ScoreResult(0.0, False, f"unparsable judge reply: {reasoning[:120]}")
    ok = verdict == "correct"
    return ScoreResult(1.0 if ok else 0.0, ok, reasoning)
