import json

import pytest

from router.results import (
    RunRecord,
    append_run,
    collapse_attempts,
    load_runs,
    run_key,
    should_skip,
    total_recorded_spend,
)


def _record(**overrides) -> RunRecord:
    base = dict(
        task="web-iso-france",
        category="web-lookup",
        needs_search=True,
        model="perplexity/glm-5.3-flash",
        endpoint="agent",
        code_mode=False,
        repeat=1,
        raw_answer="FR",
        passed=True,
        grader="normalized_match",
        grade_detail="ok",
        cost_usd=0.00252,
        cost_source="usage.cost.total_cost",
        currency="USD",
        input_tokens=100,
        output_tokens=2,
        total_tokens=102,
        latency_ms=1200.0,
        tool_calls={"tool_calls_details": {"search_web": {"invocation": 1}}},
        error=None,
        response_id="resp_test",
        response_status="completed",
        http_status=200,
        attempts=1,
        estimate_usd=0.003,
        started_at="2026-12-07T00:00:00+00:00",
    )
    base.update(overrides)
    return RunRecord.model_validate(base)


def test_append_and_load_round_trip(tmp_path):
    path = tmp_path / "runs.jsonl"
    append_run(path, _record())
    append_run(path, _record(repeat=2, passed=False, cost_usd=0.01, error="timeout: ReadTimeout"))
    rows = load_runs(path)
    assert len(rows) == 2
    assert rows[0]["cost_source"] == "usage.cost.total_cost"
    assert rows[0]["tool_calls"]["tool_calls_details"]["search_web"]["invocation"] == 1
    assert run_key(rows[1]) == ("web-iso-france", "perplexity/glm-5.3-flash", "agent", False, 2)
    assert total_recorded_spend(rows) == pytest.approx(0.01252)


def test_invalid_json_raises(tmp_path):
    path = tmp_path / "runs.jsonl"
    path.write_text("{not json}\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_runs(path)


def test_collapse_sums_attempt_costs_and_keeps_the_latest_grade():
    rows = [
        _record(cost_usd=0.01, passed=False, error="HTTP 500").model_dump(mode="json"),
        _record(cost_usd=0.02, passed=True, error=None).model_dump(mode="json"),
    ]
    collapsed = collapse_attempts(rows)
    assert len(collapsed) == 1
    assert collapsed[0]["cost_usd"] == pytest.approx(0.03)
    assert collapsed[0]["passed"] is True
    assert collapsed[0]["attempts_recorded"] == 2


def test_skip_rules():
    failed = _record(error="HTTP 500", passed=False).model_dump(mode="json")
    graded = _record(error=None, passed=False).model_dump(mode="json")
    assert should_skip(failed, retry_errors=False)
    assert not should_skip(failed, retry_errors=True)
    assert should_skip(graded, retry_errors=True)
    assert not should_skip(None, retry_errors=False)


def test_lines_are_one_json_object_each(tmp_path):
    path = tmp_path / "runs.jsonl"
    append_run(path, _record(raw_answer="line\nbreak"))
    text = path.read_text(encoding="utf-8")
    assert text.count("\n") == 1
    json.loads(text)
