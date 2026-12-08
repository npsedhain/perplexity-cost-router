"""Programmatic graders. Gold values come from tasks/gold snapshots, not from the model."""

from __future__ import annotations

import importlib
import json
import math
import re
from typing import Any, Callable, Literal

from pydantic import BaseModel, ConfigDict, model_validator

AnswerShape = Literal["short_text", "number", "json", "generic"]
GraderType = Literal["exact", "normalized_match", "numeric", "regex", "json_fields", "python"]

_NUMBER = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?")
# Longer forms first so 45/7 and 12√5 are one value, not the trailing integer.
_EXPRESSION = re.compile(
    r"""
    (?P<surd>
        (?P<sign>-)?
        (?P<coef>\d+(?:\.\d+)?)?
        \s*(?:\*|x|×)?\s*
        (?:√|sqrt\s*\()\s*
        (?P<rad>\d+(?:\.\d+)?)
        \s*\)?
    )
    | (?P<frac>
        (?P<num>-?\d+(?:\.\d+)?)
        \s*/\s*
        (?P<den>-?\d+(?:\.\d+)?)
      )
    | (?P<plain>-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)
    """,
    re.VERBOSE,
)
_FINAL_ANSWER = re.compile(r"(?im)^[ \t>*-]*final answer\s*[:：]\s*(.+)$")
_ANSWER_LINE = re.compile(r"(?im)^[ \t>*-]*answer\s*[:：]\s*(.+)$")
_BOLD = re.compile(r"\*\*([^*]+)\*\*")
_MONTHS = {
    name: index
    for index, name in enumerate(
        [
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ],
        start=1,
    )
}


class GradeResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    passed: bool
    grader: str
    detail: str


class GraderSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: GraderType
    snapshot: str
    function: str | None = None
    # Format hint for the router. It is not shown to the grader as a gold answer.
    # When omitted, the type implies a shape (python implies generic).
    answer_shape: AnswerShape | None = None

    @model_validator(mode="after")
    def _python_names_a_function(self) -> GraderSpec:
        if self.type == "python" and not self.function:
            raise ValueError("python graders require function: router.<module>.<fn>")
        if self.type != "python" and self.function:
            raise ValueError("function is only valid on python graders")
        return self

    def resolved_shape(self) -> AnswerShape:
        if self.answer_shape:
            return self.answer_shape
        if self.type == "numeric":
            return "number"
        if self.type == "json_fields":
            return "json"
        if self.type in {"exact", "normalized_match", "regex"}:
            return "short_text"
        return "generic"


def normalize(text: str) -> str:
    collapsed = re.sub(r"\s+", " ", (text or "").strip().casefold())
    return collapsed.strip(" \t\n\r.\"'`")


def final_answer_text(text: str) -> str:
    """The value on the last ``Final answer:`` line, or the whole text.

    Suite prompts end with ``Final answer: <value>``. Text graders (exact,
    normalized_match, regex) compare that value so a model that also writes the
    answer above that line, or only writes the line, still grades on the value.
    """

    found = _FINAL_ANSWER.findall(text or "")
    if found:
        return found[-1].strip().strip("*").strip()
    return text or ""


def extract_number(text: str) -> float | None:
    """Pull one number from a model answer.

    Order: a ``Final answer:`` line, then a ``**bold**`` value, then the first
    expression on an ``Answer:`` line, then the last expression in the text.
    An expression may be a plain number, a fraction (``45/7``), or a surd
    (``12√5``, ``sqrt(5)``). Thousands separators are not understood.
    """

    raw = text or ""
    for piece in _FINAL_ANSWER.findall(raw):
        value = _expression_in(piece, first=True)
        if value is not None:
            return value
    bolds = _BOLD.findall(raw)
    for piece in reversed(bolds):
        value = _expression_in(piece, first=False)
        if value is not None:
            return value
    answer_lines = _ANSWER_LINE.findall(raw)
    if answer_lines:
        value = _expression_in(answer_lines[-1], first=True)
        if value is not None:
            return value
    return _expression_in(raw, first=False)


def _expression_in(piece: str, *, first: bool) -> float | None:
    found = list(_EXPRESSION.finditer(piece or ""))
    if not found:
        return None
    match = found[0] if first else found[-1]
    return _value_of_match(match)


def _value_of_match(match: re.Match[str]) -> float | None:
    if match.group("rad") is not None:
        coef = float(match.group("coef") or 1)
        if match.group("sign"):
            coef = -coef
        return coef * math.sqrt(float(match.group("rad")))
    if match.group("frac") is not None:
        den = float(match.group("den"))
        if den == 0:
            return None
        return float(match.group("num")) / den
    try:
        return float(match.group("plain"))
    except (TypeError, ValueError):
        return None


def _month_matches(expected: object, actual: object) -> bool:
    """Month fields may be 3 or \"March\". Other numeric fields stay numeric."""

    if not isinstance(actual, str):
        return False
    name = actual.strip().casefold().rstrip(".")
    if name in _MONTHS:
        return int(float(expected)) == _MONTHS[name]
    if name.isdigit():
        return int(name) == int(float(expected))
    return False


def extract_json_object(text: str) -> dict[str, Any] | None:
    """First JSON object in the answer.

    A fenced block wins. Otherwise each ``{`` is tried in order with a JSON
    decoder, so an object followed by ``Final answer: {...}`` (the same object
    repeated) still parses instead of failing on the span between them.
    """

    raw = text or ""
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, flags=re.DOTALL)
    if fenced:
        try:
            value = json.loads(fenced.group(1))
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            pass
    decoder = json.JSONDecoder()
    index = raw.find("{")
    while index >= 0:
        try:
            value, _end = decoder.raw_decode(raw, index)
        except json.JSONDecodeError:
            index = raw.find("{", index + 1)
            continue
        if isinstance(value, dict):
            return value
        index = raw.find("{", index + 1)
    return None


def resolve_python_grader(dotted: str) -> Callable[[str, dict[str, Any]], GradeResult]:
    """Import ``router...fn``. Task files are trusted repo content, not model output."""

    if not dotted.startswith("router.") or ".." in dotted or dotted.count(".") < 2:
        raise ValueError(f"grader function must be router.<module>.<fn>, got {dotted!r}")
    module_name, _, func_name = dotted.rpartition(".")
    if not func_name.isidentifier():
        raise ValueError(f"invalid grader function name {func_name!r}")
    module = importlib.import_module(module_name)
    fn = getattr(module, func_name, None)
    if not callable(fn):
        raise ValueError(f"{dotted} is not callable")
    return fn


def grade(spec: GraderSpec, answer: str | None, gold: dict[str, Any]) -> GradeResult:
    text = answer or ""
    if spec.type == "exact":
        expected = str(gold["value"])
        passed = text == expected or final_answer_text(text) == expected
        return GradeResult(passed=passed, grader="exact", detail=f"exact match against snapshot {spec.snapshot}")
    if spec.type == "normalized_match":
        expected = normalize(str(gold["value"]))
        candidate = final_answer_text(text)
        passed = normalize(text) == expected or normalize(candidate) == expected
        return GradeResult(
            passed=passed,
            grader="normalized_match",
            detail=f"normalized {normalize(candidate)!r} vs {expected!r}",
        )
    if spec.type == "numeric":
        expected = float(gold["value"])
        tolerance = float(gold.get("tolerance", 0))
        got = extract_number(text)
        if got is None:
            return GradeResult(passed=False, grader="numeric", detail="no number in the answer")
        targets = [(expected, tolerance)]
        for extra in gold.get("also_accept") or []:
            if isinstance(extra, dict):
                targets.append((float(extra["value"]), float(extra.get("tolerance", 0))))
            else:
                targets.append((float(extra), 0.0))
        passed = any(abs(got - value) <= tol for value, tol in targets)
        return GradeResult(
            passed=passed,
            grader="numeric",
            detail=f"got {got} expected {expected} tolerance {tolerance}",
        )
    if spec.type == "regex":
        pattern = str(gold["pattern"])
        passed = re.search(pattern, text) is not None or re.search(pattern, final_answer_text(text)) is not None
        return GradeResult(passed=passed, grader="regex", detail=f"pattern {pattern}")
    if spec.type == "json_fields":
        return _grade_json_fields(text, gold)
    if spec.type == "python":
        assert spec.function is not None
        fn = resolve_python_grader(spec.function)
        result = fn(text, gold)
        if not isinstance(result, GradeResult):
            raise TypeError(f"{spec.function} returned {type(result).__name__}, expected GradeResult")
        return result
    raise ValueError(f"unknown grader type {spec.type}")


def _grade_json_fields(text: str, gold: dict[str, Any]) -> GradeResult:
    obj = extract_json_object(text)
    if obj is None:
        return GradeResult(passed=False, grader="json_fields", detail="no JSON object in the answer")
    fields = gold["fields"]
    tolerance = float(gold.get("numeric_tolerance", 1e-6))
    problems: list[str] = []
    for key, expected in fields.items():
        if key not in obj:
            problems.append(f"missing {key}")
            continue
        actual = obj[key]
        if isinstance(expected, bool):
            if actual is not expected:
                problems.append(f"{key}={actual!r}")
        elif isinstance(actual, list) and key in (gold.get("list_or_count") or {}):
            expected_items = gold["list_or_count"][key]
            if {str(item) for item in actual} != {str(item) for item in expected_items}:
                problems.append(f"{key}={actual!r}")
        elif isinstance(expected, (int, float)) and not isinstance(expected, bool):
            if isinstance(actual, list):
                problems.append(f"{key}={actual!r}")
                continue
            if key == "month" and _month_matches(expected, actual):
                continue
            try:
                if abs(float(actual) - float(expected)) > tolerance:
                    problems.append(f"{key}={actual!r}")
            except (TypeError, ValueError):
                problems.append(f"{key}={actual!r}")
        else:
            if normalize(str(actual)) != normalize(str(expected)):
                problems.append(f"{key}={actual!r}")
    if problems:
        return GradeResult(passed=False, grader="json_fields", detail="; ".join(problems))
    return GradeResult(passed=True, grader="json_fields", detail="fields matched the snapshot")
