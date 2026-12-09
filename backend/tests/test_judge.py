from __future__ import annotations

import json

import pytest

from evalstudio.scorers.judge import (
    build_judge_messages,
    parse_verdict,
    reference_text,
    verdict_to_score,
)


@pytest.mark.parametrize(
    "text,verdict",
    [
        ('{"verdict": "correct", "reason": "same number"}', "correct"),
        ('{"verdict": "incorrect", "reason": "off by one"}', "incorrect"),
        ('```json\n{"verdict": "Correct", "reason": "ok"}\n```', "correct"),
        ('Here you go: {"verdict": "incorrect", "reason": "nope"} thanks', "incorrect"),
        ("verdict: correct", "correct"),
        ("{'verdict': 'incorrect', 'reason': 'x'}", "incorrect"),
        ('{"verdict": "correct", "reason": "unterminated', "correct"),
        ("The candidate is incorrect.", "incorrect"),
        ("I'd say it's correct", "correct"),
        ("no idea", None),
        ("", None),
    ],
)
def test_parse_verdict(text, verdict):
    assert parse_verdict(text)[0] == verdict


def test_parse_verdict_reason():
    assert parse_verdict('{"verdict": "correct", "reason": "matches"}') == ("correct", "matches")
    v, r = parse_verdict('verdict: "incorrect", "reason": "wrong sum"')
    assert v == "incorrect" and r == "wrong sum"


def test_verdict_to_score():
    assert verdict_to_score("correct", "r").passed
    s = verdict_to_score("incorrect", "r")
    assert s.score == 0 and not s.passed
    u = verdict_to_score(None, "garbled")
    assert not u.passed and "unparsable" in u.detail


def test_build_messages_contains_all_parts():
    msgs = build_judge_messages({"question": "2+2?"}, {"answer": "4"}, "It is 4")
    assert msgs[0]["role"] == "system" and msgs[1]["role"] == "user"
    body = msgs[1]["content"]
    assert "2+2?" in body and "Reference answer:\n4" in body and "It is 4" in body


def test_reference_text_variants():
    assert reference_text({"answer": "7"}) == "7"
    assert reference_text({"label": "x", "labels": []}) == "x"
    assert json.loads(reference_text({"fields": {"a": 1}})) == {"a": 1}
