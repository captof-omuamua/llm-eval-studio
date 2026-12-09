from __future__ import annotations

import pytest

from evalstudio.scorers import DETERMINISTIC, SCORER_INFOS, run_deterministic
from evalstudio.scorers.exact import (
    contains,
    exact_match,
    extract_json_object,
    extract_number,
    json_fields,
    json_valid,
    label_match,
    normalize,
    numeric_match,
    parse_number,
    regex,
)


@pytest.mark.parametrize(
    "text,want",
    [
        ("The answer is 42.", 42),
        ("#### 18", 18),
        ("so we get 3 apples, then 5 more. #### 1,234", 1234),
        ("Total is $1,234.50 dollars", 1234.5),
        ("1,23,456.00", 123456.0),
        ("Rs. 12,34,567", 1234567),
        ("-7 degrees", -7),
        ("It is 2-3 days", 3),
        ("\\boxed{72}", 72),
        ("the final is \\boxed{\\$1,200} ok", 1200),
        ("first \\boxed{5} then \\boxed{9}", 9),
        ("step 1: 3+4=7\nstep 2: 7*2=14\n#### 14\nNote: 2 more steps", 14),
        ("#### 5 then #### 6", 6),
        ("12.50", 12.5),
        ("answer: 0.5", 0.5),
        ("18.", 18),
        ("**18**", 18),
        ("50%", 50),
        ("abc 7 def 9 ghi", 9),
        ("x2 and y3", None),
        ("no digits here", None),
        ("", None),
    ],
)
def test_extract_number(text, want):
    got = extract_number(text)
    if want is None:
        assert got is None
    else:
        assert got == pytest.approx(want)


@pytest.mark.parametrize(
    "s,want",
    [
        ("18", 18),
        ("1,000", 1000),
        ("$1,234.50", 1234.5),
        ("₹ 1,23,456.00", 123456.0),
        ("12%", 12),
        ("abc", None),
        ("2026-03-05", None),
    ],
)
def test_parse_number(s, want):
    got = parse_number(s)
    assert (got is None) if want is None else got == pytest.approx(want)


def test_numeric_match_pass_and_fail():
    assert numeric_match("so #### 18", {"answer": "18"}).passed
    assert numeric_match("The answer is 18.0", {"answer": "18"}).passed
    assert numeric_match("1,000", {"answer": "1000"}).passed
    r = numeric_match("#### 17", {"answer": "18"})
    assert not r.passed and r.score == 0 and "expected 18" in r.detail


def test_numeric_match_edge_cases():
    assert "no number" in numeric_match("I don't know", {"answer": "3"}).detail
    assert "not numeric" in numeric_match("3", {"answer": "three"}).detail
    assert numeric_match("0.1001", {"answer": "0.1"}).passed is False
    assert numeric_match("0.1", {"answer": "0.1"}).passed


@pytest.mark.parametrize(
    "out,ans,ok",
    [
        ("  Paris. ", "paris", True),
        ("PARIS!", "Paris", True),
        ("New   York", "new york", True),
        ("Paris, France", "Paris", False),
        ("", "", True),
        ("a\nb", "a b", True),
    ],
)
def test_exact_match(out, ans, ok):
    assert exact_match(out, {"answer": ans}).passed is ok


def test_normalize():
    assert normalize("  Hello   World?! ") == "hello world"


def test_contains_and_regex():
    assert contains("The capital is PARIS.", {"answer": "paris"}).passed
    assert not contains("London", {"answer": "paris"}).passed
    assert not contains("anything", {"answer": ""}).passed
    assert regex("order #A-1234 shipped", {"pattern": r"#A-\d{4}"}).passed
    assert not regex("nothing", {"pattern": r"\d+"}).passed
    assert "bad pattern" in regex("x", {"pattern": "("}).detail
    assert not regex("x", {}).passed


JSON_CASES = [
    ('{"a": 1}', True),
    ('```json\n{"a": 1}\n```', True),
    ('```\n{"a": 1}\n```', True),
    ('Sure! Here it is: {"a": {"b": "}"}} hope that helps', True),
    ('{"a": 1,}', False),
    ("[1, 2, 3]", False),
    ("42", False),
    ("no json", False),
    ('prefix {not json} then {"ok": true}', True),
    ("", False),
]


@pytest.mark.parametrize("text,ok", JSON_CASES)
def test_json_valid(text, ok):
    assert json_valid(text, {}).passed is ok


def test_extract_json_object_nested_and_fence_preference():
    obj = extract_json_object('text ```json\n{"x": [1, {"y": 2}]}\n``` tail')
    assert obj == {"x": [1, {"y": 2}]}


FIELDS = {
    "invoice_number": "INV/2025-26/00123",
    "invoice_date": "2026-03-05",
    "seller_gstin": "27AAAAA0000A1Z5",
    "taxable_value": 123456.0,
    "grand_total": 145678.08,
}


def test_json_fields_all_correct_with_indian_numbers_and_case():
    out = (
        '```json\n{"invoice_number": "inv/2025-26/00123", "invoice_date": "2026-03-05", '
        '"seller_gstin": "27aaaaa0000a1z5", "taxable_value": "1,23,456.00", '
        '"grand_total": "₹1,45,678.08"}\n```'
    )
    r = json_fields(out, {"fields": FIELDS})
    assert r.passed and r.score == 1.0


def test_json_fields_partial_credit_and_detail():
    out = '{"invoice_number": "X", "invoice_date": "2026-03-05", "seller_gstin": "27AAAAA0000A1Z5", "taxable_value": 123456.004}'
    r = json_fields(out, {"fields": FIELDS})
    assert not r.passed
    assert r.score == pytest.approx(3 / 5)
    assert "invoice_number" in r.detail and "grand_total" in r.detail and "<missing>" in r.detail


def test_json_fields_tolerance_boundary():
    assert json_fields('{"v": 10.01}', {"fields": {"v": 10.0}}).passed
    assert not json_fields('{"v": 10.02}', {"fields": {"v": 10.0}}).passed


def test_json_fields_invalid_json_and_missing_expected():
    assert not json_fields("nope", {"fields": FIELDS}).passed
    assert not json_fields("{}", {}).passed
    assert not json_fields('{"a": [1]}', {"fields": {"a": "1"}}).passed


LABELS = ["card_arrival", "card_not_working", "lost_or_stolen_card", "lost_card", "change_pin"]


@pytest.mark.parametrize(
    "out,ok",
    [
        ("card_arrival", True),
        ("Card_Arrival.", True),
        ("`card_arrival`", True),
        ("card arrival", True),
        ("card-arrival", True),
        ("Intent: card_arrival", True),
        ("The intent is **card_arrival**.", True),
        ("card_not_working", False),
        ("either card_arrival or change_pin", False),
        ("I have no idea", False),
        ("", False),
    ],
)
def test_label_match(out, ok):
    assert label_match(out, {"label": "card_arrival", "labels": LABELS}).passed is ok


def test_label_match_nested_label_names():
    exp = {"label": "lost_card", "labels": ["lost_card", "lost_or_stolen_card"]}
    assert label_match("lost_card", exp).passed
    assert label_match("it is lost_card", exp).passed
    # "lost_card" is not a substring of lost_or_stolen_card here, but nesting must not double count
    exp2 = {"label": "card", "labels": ["card", "card_arrival"]}
    assert not label_match("card_arrival", exp2).passed
    assert label_match("card", exp2).passed


def test_label_match_without_labels_list():
    assert label_match("change_pin", {"label": "change_pin"}).passed
    assert label_match("I think change pin", {"label": "change_pin"}).passed


def test_registry_of_scorers_consistent():
    ids = {s.id for s in SCORER_INFOS}
    assert set(DETERMINISTIC) | {"llm_judge"} == ids
    assert [s for s in SCORER_INFOS if not s.deterministic][0].id == "llm_judge"


def test_run_deterministic_swallows_scorer_errors(monkeypatch):
    def boom(o, e):
        raise ValueError("kaboom")

    monkeypatch.setitem(DETERMINISTIC, "exact_match", boom)
    out = run_deterministic(["exact_match", "contains"], "x", {"answer": "x"})
    assert out["exact_match"]["passed"] is False and "kaboom" in out["exact_match"]["detail"]
    assert out["contains"]["passed"] is True
