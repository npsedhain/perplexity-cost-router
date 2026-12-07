from router.graders import GraderSpec, grade
from router.pilot_graders import grade_weighted_mean


def test_exact_and_normalized():
    exact = GraderSpec(type="exact", snapshot="s")
    assert grade(exact, "FR", {"value": "FR"}).passed
    assert not grade(exact, "fr", {"value": "FR"}).passed
    normalized = GraderSpec(type="normalized_match", snapshot="s")
    assert grade(normalized, "  fr. ", {"value": "FR"}).passed
    assert not grade(normalized, "France", {"value": "FR"}).passed


def test_numeric_uses_the_last_number_and_tolerance():
    spec = GraderSpec(type="numeric", snapshot="s")
    assert grade(spec, "The atomic number is 79.", {"value": 79, "tolerance": 0}).passed
    assert not grade(spec, "about 80", {"value": 79, "tolerance": 0}).passed
    assert grade(spec, "22.49", {"value": 22.5, "tolerance": 0.02}).passed
    assert not grade(spec, "no digits here", {"value": 1, "tolerance": 0}).passed


def test_regex_and_json_fields():
    regex = GraderSpec(type="regex", snapshot="s")
    gold = {"pattern": r"(?i)\A\s*yes\s*\.?\s*\Z"}
    assert grade(regex, "Yes.", gold).passed
    assert not grade(regex, "yes, because 18 is divisible by 3", gold).passed
    spec = GraderSpec(type="json_fields", snapshot="s")
    fields = {"fields": {"sku": "PEN-1", "qty": 3, "unit_price": 4.5, "line_total": 13.5}, "numeric_tolerance": 0.001}
    fenced = '```json\n{"sku": "PEN-1", "qty": 3, "unit_price": 4.5, "line_total": 13.5}\n```'
    assert grade(spec, fenced, fields).passed
    assert not grade(spec, '{"sku": "PEN-1", "qty": 3, "unit_price": 4.5, "line_total": 12}', fields).passed
    assert not grade(spec, "not json", fields).passed


def test_python_weighted_mean_recomputes_from_the_snapshot():
    gold = {"values": [10, 20, 30], "weights": [1, 1, 2], "tolerance": 0.001, "expected": 22.5}
    assert grade_weighted_mean("22.5", gold).passed
    assert not grade_weighted_mean("10", gold).passed
    spec = GraderSpec(type="python", snapshot="s", function="router.pilot_graders.grade_weighted_mean")
    assert grade(spec, "the mean is 22.5", gold).passed
    inconsistent = dict(gold, expected=99)
    assert not grade_weighted_mean("22.5", inconsistent).passed


def test_python_function_path_is_restricted():
    import pytest

    from router.graders import resolve_python_grader

    with pytest.raises(ValueError):
        resolve_python_grader("os.system")
    with pytest.raises(ValueError):
        resolve_python_grader("router.pilot_graders.missing")
