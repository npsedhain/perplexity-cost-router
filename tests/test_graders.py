from router.graders import GraderSpec, grade
from router.pilot_graders import grade_weighted_mean


def test_exact_and_normalized():
    exact = GraderSpec(type="exact", snapshot="s")
    assert grade(exact, "FR", {"value": "FR"}).passed
    assert not grade(exact, "fr", {"value": "FR"}).passed
    normalized = GraderSpec(type="normalized_match", snapshot="s")
    assert grade(normalized, "  fr. ", {"value": "FR"}).passed
    assert not grade(normalized, "France", {"value": "FR"}).passed


def test_numeric_reads_fractions_surds_and_bold_answers():
    spec = GraderSpec(type="numeric", snapshot="s")
    assert grade(spec, "45/7", {"value": 45 / 7, "tolerance": 1e-9}).passed
    assert grade(spec, "**45/7**", {"value": 45 / 7, "tolerance": 1e-9}).passed
    assert grade(spec, "12√5", {"value": 12 * (5 ** 0.5), "tolerance": 1e-9}).passed
    assert grade(spec, "12√5 (≈ 26.83)", {"value": 26.832815729997478, "tolerance": 0.01}).passed
    age = (
        "**32**\n\nWhen Alice was 32 (16 years ago), Bob was 16, "
        "and Alice is now three times 16 = 48.\n\n48 = 3(2B − 48) → 6B = 192 → **B = 32**"
    )
    assert grade(spec, age, {"value": 32, "tolerance": 0}).passed
    assert grade(spec, "Final answer: 6.428571", {"value": 45 / 7, "tolerance": 1e-5}).passed
    assert grade(spec, "scratch\nAnswer: 45/7 is about 6", {"value": 45 / 7, "tolerance": 1e-9}).passed
    assert grade(spec, "145", {"value": 144.88188976377953, "tolerance": 0.01, "also_accept": [145]}).passed
    assert grade(spec, "144.88", {"value": 144.88188976377953, "tolerance": 0.01, "also_accept": [145]}).passed


def test_password_lists_or_counts_and_month_names():
    passwords = GraderSpec(type="json_fields", snapshot="code-passwords")
    gold = {
        "fields": {"checked": 6, "valid": 2, "invalid": 4},
        "list_or_count": {
            "checked": ["Abcdefg1", "abcdefg1", "Abcdefgh", "Abc def1", "Short1A", "GoodPass1"],
            "valid": ["Abcdefg1", "GoodPass1"],
            "invalid": ["abcdefg1", "Abcdefgh", "Abc def1", "Short1A"],
        },
        "numeric_tolerance": 0,
    }
    as_lists = (
        '{"checked": ["Abcdefg1", "abcdefg1", "Abcdefgh", "Abc def1", "Short1A", "GoodPass1"],'
        ' "valid": ["GoodPass1", "Abcdefg1"],'
        ' "invalid": ["abcdefg1", "Abcdefgh", "Abc def1", "Short1A"]}'
    )
    as_counts = '{"checked": 6, "valid": ["Abcdefg1", "GoodPass1"], "invalid": 4}'
    assert grade(passwords, as_lists, gold).passed
    assert grade(passwords, as_counts, gold).passed
    assert not grade(passwords, '{"checked": 6, "valid": ["Abcdefg1"], "invalid": 4}', gold).passed
    weekday = GraderSpec(type="json_fields", snapshot="code-weekday")
    week_gold = {
        "fields": {"year": 2024, "month": 3, "weekday": "Friday", "is_leap": True},
        "numeric_tolerance": 0,
    }
    assert grade(
        weekday,
        '{"year": 2024, "month": "March", "weekday": "Friday", "is_leap": true}',
        week_gold,
    ).passed
    assert grade(
        weekday,
        '{"year": 2024, "month": 3, "weekday": "Friday", "is_leap": true}',
        week_gold,
    ).passed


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


def test_text_graders_read_the_final_answer_line():
    from router.graders import GraderSpec, grade

    regex = GraderSpec(type="regex", snapshot="s")
    gold = {"pattern": r"(?i)\A\s*yes\s*\.?\s*\Z"}
    assert grade(regex, "Final answer: yes", gold).passed
    assert grade(regex, "Yes.\n\nFinal answer: yes", gold).passed
    assert not grade(regex, "Final answer: no", gold).passed

    norm = GraderSpec(type="normalized_match", snapshot="s")
    assert grade(norm, "Final answer: B", {"value": "B"}).passed
    assert not grade(norm, "Final answer: A", {"value": "B"}).passed

    exact = GraderSpec(type="exact", snapshot="s")
    assert grade(exact, "312211\n\nFinal answer: 312211", {"value": "312211"}).passed


def test_json_object_followed_by_a_repeated_final_answer_object():
    from router.graders import extract_json_object

    text = '{"n": 5, "mean": 22}\n\nFinal answer: {"n": 5, "mean": 22}'
    assert extract_json_object(text) == {"n": 5, "mean": 22}
    assert extract_json_object('```json\n{"a": 1}\n```\nFinal answer: 1') == {"a": 1}
    assert extract_json_object("no object here") is None
