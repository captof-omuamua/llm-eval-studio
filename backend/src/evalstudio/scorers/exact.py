"""Deterministic scorers. Each takes (output, expected) and returns a ScoreResult."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass


@dataclass
class ScoreResult:
    score: float
    passed: bool
    detail: str = ""

    def to_dict(self) -> dict:
        return {"score": self.score, "passed": self.passed, "detail": self.detail}


_WS = re.compile(r"\s+")
_TRAIL_PUNCT = ".,;:!?"


def normalize(s: object) -> str:
    s = _WS.sub(" ", str(s)).strip().casefold()
    return s.rstrip(_TRAIL_PUNCT + " ")


# --- numbers -----------------------------------------------------------------------------

# 1,234 | 1,23,456.50 (Indian grouping) | 12.5 | -3 ; a lone '-' counts only when not glued to a word
_NUM = re.compile(r"(?<![\w.])-?\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|(?<![\w.])-?\d+(?:\.\d+)?")
_BOXED = re.compile(r"\\boxed\s*\{")


def _to_float(token: str) -> float:
    return float(token.replace(",", "").replace(" ", ""))


def parse_number(text: object) -> float | None:
    """Parse a whole string that is a number: '1,23,456.00', '$1,234', '12%', '₹ 5,000'."""
    s = str(text).strip()
    s = re.sub(r"^[^\d\-.]+", "", s)  # leading currency symbols / words
    m = _NUM.match(s)
    if not m or m.start() != 0:
        return None
    rest = s[m.end() :].strip(" %/-.")
    if rest and not re.fullmatch(r"[A-Za-z₹$€£.]*", rest):
        return None
    try:
        return _to_float(m.group(0))
    except ValueError:
        return None


def _last_boxed(text: str) -> str | None:
    last = None
    for m in _BOXED.finditer(text):
        depth, i = 1, m.end()
        while i < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        if depth == 0:
            last = text[m.end() : i - 1]
    return last


def extract_number(text: str) -> float | None:
    """Final-answer number: \\boxed{} > text after last '####' > last number in the text."""
    boxed = _last_boxed(text)
    if boxed is not None:
        nums = _NUM.findall(boxed)
        if nums:
            return _to_float(nums[-1])
    if "####" in text:
        tail = text.rsplit("####", 1)[1]
        nums = _NUM.findall(tail)
        if nums:
            return _to_float(nums[0])
    nums = _NUM.findall(text)
    if not nums:
        return None
    try:
        return _to_float(nums[-1])
    except ValueError:
        return None


# --- scorers -----------------------------------------------------------------------------


def exact_match(output: str, expected: dict) -> ScoreResult:
    want = normalize(expected.get("answer", ""))
    got = normalize(output)
    ok = got == want
    return ScoreResult(1.0 if ok else 0.0, ok, "" if ok else f"expected {want!r}, got {got!r}")


def numeric_match(output: str, expected: dict) -> ScoreResult:
    want = parse_number(expected.get("answer"))
    if want is None:
        return ScoreResult(0.0, False, f"expected answer {expected.get('answer')!r} is not numeric")
    got = extract_number(output)
    if got is None:
        return ScoreResult(0.0, False, "no number found in output")
    ok = math.isclose(got, want, abs_tol=1e-6, rel_tol=0)
    return ScoreResult(1.0 if ok else 0.0, ok, "" if ok else f"expected {want:g}, got {got:g}")


def contains(output: str, expected: dict) -> ScoreResult:
    want = str(expected.get("answer", "")).casefold()
    ok = bool(want) and want in output.casefold()
    return ScoreResult(1.0 if ok else 0.0, ok, "" if ok else f"{want!r} not found in output")


def regex(output: str, expected: dict) -> ScoreResult:
    pat = expected.get("pattern")
    if not pat:
        return ScoreResult(0.0, False, "no expected.pattern")
    try:
        ok = re.search(pat, output, re.IGNORECASE | re.DOTALL) is not None
    except re.error as e:
        return ScoreResult(0.0, False, f"bad pattern: {e}")
    return ScoreResult(1.0 if ok else 0.0, ok, "" if ok else f"pattern {pat!r} did not match")


# --- JSON --------------------------------------------------------------------------------

_FENCE = re.compile(r"```(?:json|JSON)?\s*\n?(.*?)```", re.DOTALL)


def _balanced_objects(text: str):
    """Yield every top-level-from-some-'{' balanced {...} span, string-aware."""
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            c = text[i]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
            elif c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    yield text[start : i + 1]
                    break
        start = text.find("{", start + 1)


def extract_json_object(text: str) -> dict | None:
    """Whole output, else first fenced block, else first balanced {...} span. Objects only."""
    candidates = [text.strip()]
    candidates += [m.group(1).strip() for m in _FENCE.finditer(text)]
    candidates += list(_balanced_objects(text))
    for c in candidates:
        try:
            obj = json.loads(c)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(obj, dict):
            return obj
    return None


def json_valid(output: str, expected: dict) -> ScoreResult:
    ok = extract_json_object(output) is not None
    return ScoreResult(1.0 if ok else 0.0, ok, "" if ok else "no valid JSON object in output")


def _field_ok(want: object, got: object) -> bool:
    if isinstance(want, bool):
        return got == want
    if isinstance(want, int | float):
        if isinstance(got, bool):
            return False
        g = float(got) if isinstance(got, int | float) else parse_number(got)
        return g is not None and abs(g - float(want)) <= 0.01
    if got is None or isinstance(got, dict | list):
        return False
    return normalize(got) == normalize(want)


def json_fields(output: str, expected: dict) -> ScoreResult:
    fields = expected.get("fields") or {}
    obj = extract_json_object(output)
    if obj is None:
        return ScoreResult(0.0, False, "no valid JSON object in output")
    if not fields:
        return ScoreResult(0.0, False, "no expected.fields")
    wrong = [k for k, want in fields.items() if k not in obj or not _field_ok(want, obj[k])]
    score = (len(fields) - len(wrong)) / len(fields)
    if wrong:
        detail = "wrong: " + ", ".join(
            f"{k} (expected {fields[k]!r}, got {obj.get(k, '<missing>')!r})" for k in wrong
        )
    else:
        detail = ""
    return ScoreResult(score, not wrong, detail)


# --- labels ------------------------------------------------------------------------------


def _label_norm(s: object) -> str:
    s = str(s).strip().casefold().strip("`'\"*_ ")
    s = re.sub(r"[\s\-]+", "_", s)
    return s.strip(".,;:!?()[]{}_")


def label_match(output: str, expected: dict) -> ScoreResult:
    label = _label_norm(expected.get("label", ""))
    labels = [_label_norm(x) for x in (expected.get("labels") or [expected.get("label", "")])]
    got = _label_norm(output)
    if got == label:
        return ScoreResult(1.0, True, "")
    # the allowed labels that appear in the output (ignore ones nested inside a longer match)
    hay = re.sub(r"[\s\-]+", "_", output.casefold())
    found = [
        lab
        for lab in labels
        if lab and re.search(rf"(?<![a-z0-9]){re.escape(lab)}(?![a-z0-9])", hay)
    ]
    found = [a for a in found if not any(a != b and a in b for b in found)]
    if found == [label]:
        return ScoreResult(1.0, True, "")
    if not found:
        return ScoreResult(0.0, False, f"expected {label!r}; no allowed label found in output")
    return ScoreResult(0.0, False, f"expected {label!r}, output mentions {sorted(set(found))}")
