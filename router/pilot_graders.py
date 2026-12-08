"""Pilot grader functions named by tasks/pilot YAML.

These recompute the gold from the snapshot inputs. They do not call the network.
"""

from __future__ import annotations

from typing import Any

from router.graders import GradeResult, extract_number


def grade_weighted_mean(answer: str, gold: dict[str, Any]) -> GradeResult:
    values = [float(value) for value in gold["values"]]
    weights = [float(weight) for weight in gold["weights"]]
    if len(values) != len(weights) or not weights or sum(weights) == 0:
        return GradeResult(passed=False, grader="python", detail="snapshot weights are unusable")
    expected = sum(value * weight for value, weight in zip(values, weights)) / sum(weights)
    if "expected" in gold and abs(float(gold["expected"]) - expected) > 1e-9:
        return GradeResult(
            passed=False,
            grader="python",
            detail="snapshot expected does not match recomputed weighted mean",
        )
    tolerance = float(gold.get("tolerance", 1e-6))
    got = extract_number(answer)
    if got is None:
        return GradeResult(passed=False, grader="python", detail="no number in the answer")
    passed = abs(got - expected) <= tolerance
    return GradeResult(
        passed=passed,
        grader="python",
        detail=f"got {got} expected {expected} tolerance {tolerance}",
    )
