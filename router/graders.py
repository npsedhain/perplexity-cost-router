"""Programmatic graders. Gold values come from tasks/gold snapshots, not from the model."""

from __future__ import annotations

import importlib
import json
import re
from typing import Any, Callable, Literal

from pydantic import BaseModel, ConfigDict, model_validator

AnswerShape = Literal["short_text", "number", "json", "generic"]
GraderType = Literal["exact", "normalized_match", "numeric", "regex", "json_fields", "python"]

_NUMBER = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?")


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


def extract_number(text: str) -> float | None:
    """Last plain number in ``text``.

    Thousands separators are not understood: ``1,000`` yields ``1`` and then
    ``000``. Prompts in this study ask for a bare number. The last match is
    used so a sentence like ``the answer is 79`` still grades.
    """

    matches = _NUMBER.findall(text or "")
    if not matches:
        return None
    try:
        return float(matches[-1])
    except ValueError:
        return None


def extract_json_object(text: str) -> dict[str, Any] | None:
    raw = text or ""
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", raw, flags=re.DOTALL)
    if fenced:
        raw = fenced.group(1)
    start = raw.find("{")
    end = raw.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(value, dict):
        return None
    return value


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
        passed = text == expected
        return GradeResult(passed=passed, grader="exact", detail=f"exact match against snapshot {spec.snapshot}")
    if spec.type == "normalized_match":
        expected = normalize(str(gold["value"]))
        passed = normalize(text) == expected
        return GradeResult(
            passed=passed,
            grader="normalized_match",
            detail=f"normalized {normalize(text)!r} vs {expected!r}",
        )
    if spec.type == "numeric":
        expected = float(gold["value"])
        tolerance = float(gold.get("tolerance", 0))
        got = extract_number(text)
        if got is None:
            return GradeResult(passed=False, grader="numeric", detail="no number in the answer")
        passed = abs(got - expected) <= tolerance
        return GradeResult(
            passed=passed,
            grader="numeric",
            detail=f"got {got} expected {expected} tolerance {tolerance}",
        )
    if spec.type == "regex":
        pattern = str(gold["pattern"])
        passed = re.search(pattern, text) is not None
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
        elif isinstance(expected, (int, float)):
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
