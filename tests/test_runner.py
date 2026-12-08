import json
from datetime import date

import httpx
import pytest

from router.config import ConfidenceConfig, ModelCatalog, ModelSpec, PlanningEstimate, RouterConfig, StudyConfig
from router.graders import GraderSpec
from router.runner import execute
from router.tasks import Task

TODAY = date(2026, 12, 7)


def _study(**overrides) -> StudyConfig:
    base = dict(
        usage_tier=0,
        budget_cap_usd=25,
        repeats=1,
        concurrency=1,
        timeout_s=5,
        max_retries=1,
        retry_backoff_s=0.01,
        max_output_tokens=64,
        max_steps_direct=3,
        max_steps_code_mode=5,
        max_steps_no_tools=1,
        tasks_dir="unused",
        gold_path="unused",
        results_path="unused",
        charts_dir="unused",
        analysis_dir="unused",
        planning_estimate=PlanningEstimate(
            no_search_input_tokens=1000,
            no_search_output_tokens=0,
            search_input_tokens_per_call=1000,
            search_output_tokens=0,
            web_search_usd_per_call=0.01,
        ),
        router=RouterConfig(holdout_task_ids=["calc"], confidence=ConfidenceConfig()),
    )
    base.update(overrides)
    return StudyConfig.model_validate(base)


def _catalog() -> ModelCatalog:
    return ModelCatalog(
        agent_models=[
            ModelSpec(
                id="perplexity/glm-5.3-flash",
                endpoint="agent",
                input_usd_per_1m=1,
                output_usd_per_1m=1,
                cache_read_usd_per_1m=0,
            )
        ],
        orchestrator_models=[
            ModelSpec(
                id="perplexity/glm-5.3-flash",
                endpoint="orchestrator",
                input_usd_per_1m=2,
                output_usd_per_1m=4,
                cache_read_usd_per_1m=0,
            )
        ],
    )


def _tasks() -> tuple[list[Task], dict]:
    tasks = [
        Task(
            id="iso",
            category="web-lookup",
            needs_search=True,
            prompt="What is the ISO code for France?",
            grader=GraderSpec(type="normalized_match", snapshot="iso"),
        ),
        Task(
            id="calc",
            category="multi-step-calc",
            needs_search=False,
            prompt="What is the weighted mean?",
            grader=GraderSpec(type="numeric", snapshot="calc"),
        ),
    ]
    gold = {"iso": {"value": "FR"}, "calc": {"value": 22.5, "tolerance": 0.001}}
    return tasks, gold


def _agent_body(text: str, *, total_cost: float = 0.02, with_tools: bool = True) -> dict:
    usage = {
        "input_tokens": 100,
        "output_tokens": 4,
        "total_tokens": 104,
        "cost": {"currency": "USD", "input_cost": 0.0001, "output_cost": 0.0001, "total_cost": total_cost},
    }
    if with_tools:
        usage["tool_calls_details"] = {"search_web": {"invocation": 1, "cost_usd": 0.0025}}
    return {
        "id": "resp_test",
        "object": "response",
        "created_at": 1790000000,
        "status": "completed",
        "model": "perplexity/glm-5.3-flash",
        "output": [
            {
                "type": "message",
                "id": "msg_1",
                "role": "assistant",
                "status": "completed",
                "content": [{"type": "output_text", "text": text}],
            }
        ],
        "usage": usage,
    }


def _orch_body() -> dict:
    return {
        "id": "chatcmpl_test",
        "object": "chat.completion",
        "model": "perplexity/glm-5.3-flash",
        "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "22.5"}}],
        "usage": {"prompt_tokens": 1000, "completion_tokens": 1000, "total_tokens": 2000},
    }


def test_dry_run_prints_the_grid_and_does_not_open_http(monkeypatch, tmp_path):
    def boom(*_args, **_kwargs):
        raise AssertionError("httpx.Client was constructed")

    monkeypatch.setattr(httpx, "Client", boom)
    tasks, gold = _tasks()
    report = execute(
        tasks=tasks,
        gold=gold,
        catalog=_catalog(),
        study=_study(),
        results_path=tmp_path / "runs.jsonl",
        max_spend_usd=25,
        repeats=1,
        endpoint="all",
        dry_run=True,
        retry_errors=False,
        today=TODAY,
        api_key=None,
    )
    assert "Planning estimate, not a measurement." in report
    assert "iso" in report
    assert "perplexity/glm-5.3-flash" in report
    assert "planned_to_run=4" in report
    assert not (tmp_path / "runs.jsonl").exists()


def test_mocked_grid_records_total_cost_and_builds_both_request_shapes(tmp_path):
    seen: list[tuple[str, dict, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode())
        seen.append((request.url.path, payload, request.headers["authorization"]))
        if request.url.path.endswith("/chat/completions"):
            return httpx.Response(200, json=_orch_body())
        text = "FR" if "ISO" in payload["input"] else "22.5"
        return httpx.Response(200, json=_agent_body(text, with_tools="tools" in payload))

    tasks, gold = _tasks()
    path = tmp_path / "runs.jsonl"
    report = execute(
        tasks=tasks,
        gold=gold,
        catalog=_catalog(),
        study=_study(),
        results_path=path,
        max_spend_usd=25,
        repeats=1,
        endpoint="all",
        dry_run=False,
        retry_errors=False,
        today=TODAY,
        api_key="test-key",
        http=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    assert "started=4" in report
    assert "errors=0" in report
    assert "test-key" not in path.read_text(encoding="utf-8")
    assert {auth for _path, _body, auth in seen} == {"Bearer test-key"}
    agent_bodies = [body for path, body, _auth in seen if path == "/v1/agent"]
    coded = [body for body in agent_bodies if "tools" in body and body["tools"][0]["type"] == "programmatic_tool_calling"]
    direct = [body for body in agent_bodies if body.get("tools") == [{"type": "web_search"}]]
    quiet = [body for body in agent_bodies if "tools" not in body]
    assert len(coded) == 1 and len(direct) == 1 and len(quiet) == 1
    assert all("code_mode" not in body for body in agent_bodies)
    orch = [body for path, body, _auth in seen if path.endswith("/chat/completions")]
    assert len(orch) == 1 and "tools" not in orch[0]
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 4
    assert all(row["passed"] for row in rows)
    agent_rows = [row for row in rows if row["endpoint"] == "agent"]
    assert {row["cost_usd"] for row in agent_rows} == {0.02}
    assert {row["cost_source"] for row in agent_rows} == {"usage.cost.total_cost"}
    search_row = next(row for row in agent_rows if row["needs_search"])
    assert search_row["tool_calls"]["tool_calls_details"]["search_web"]["invocation"] == 1
    orch_row = next(row for row in rows if row["endpoint"] == "orchestrator")
    assert orch_row["cost_source"] == "estimated_from_published_rates"
    # 1000 prompt tokens at $2 / 1M and 1000 completion tokens at $4 / 1M.
    assert orch_row["cost_usd"] == pytest.approx(0.006)
    assert orch_row["input_tokens"] == 1000
    assert orch_row["output_tokens"] == 1000


def test_budget_guard_stops_before_a_call_that_would_exceed_the_cap(tmp_path):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        payload = json.loads(request.content.decode())
        text = "FR" if "ISO" in payload.get("input", "") else "22.5"
        return httpx.Response(200, json=_agent_body(text, total_cost=0.04, with_tools="tools" in payload))

    tasks, gold = _tasks()
    # Token estimate is $0.001. Search fees are zero here so every cell reserves
    # the same small amount, and the actual $0.04 responses are what hit the cap.
    tight = _study(
        planning_estimate=PlanningEstimate(
            no_search_input_tokens=1000,
            no_search_output_tokens=0,
            search_input_tokens_per_call=1000,
            search_output_tokens=0,
            web_search_usd_per_call=0,
        )
    )
    report = execute(
        tasks=tasks,
        gold=gold,
        catalog=_catalog(),
        study=tight,
        results_path=tmp_path / "runs.jsonl",
        max_spend_usd=0.05,
        repeats=1,
        endpoint="agent",
        dry_run=False,
        retry_errors=False,
        today=TODAY,
        api_key="test-key",
        http=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    assert calls["n"] == 2
    assert "blocked=1" in report
    assert "exceed" in report


def test_retries_500_then_records_the_successful_attempt(tmp_path, monkeypatch):
    monkeypatch.setattr("router.client.random.uniform", lambda _low, _high: 0.0)
    calls = {"n": 0}
    sleeps: list[float] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(500, json={"error": {"message": "boom", "type": "api_error"}})
        return httpx.Response(200, json=_agent_body("22.5", with_tools=False))

    tasks, gold = _tasks()
    path = tmp_path / "runs.jsonl"
    execute(
        tasks=[tasks[1]],
        gold=gold,
        catalog=_catalog(),
        study=_study(max_retries=2),
        results_path=path,
        max_spend_usd=5,
        repeats=1,
        endpoint="agent",
        dry_run=False,
        retry_errors=False,
        today=TODAY,
        api_key="test-key",
        http=httpx.Client(transport=httpx.MockTransport(handler)),
        sleep=sleeps.append,
    )
    assert calls["n"] == 2
    assert sleeps == [0.01]
    row = json.loads(path.read_text(encoding="utf-8"))
    assert row["attempts"] == 2
    assert row["passed"] is True
    assert row["error"] is None
    assert row["retries"][0]["status_code"] == 500
    assert "boom" in row["retries"][0]["reason"]
    assert row["retries"][0]["cost_usd"] is None


def test_400_is_not_retried_and_resume_skips_the_row(tmp_path):
    calls = {"n": 0}

    def handler(_request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(400, json={"error": {"message": "bad request", "type": "invalid_request"}})

    tasks, gold = _tasks()
    path = tmp_path / "runs.jsonl"
    common = dict(
        tasks=[tasks[1]],
        gold=gold,
        catalog=_catalog(),
        study=_study(max_retries=3),
        results_path=path,
        max_spend_usd=5,
        repeats=1,
        endpoint="agent",
        dry_run=False,
        today=TODAY,
        api_key="test-key",
    )
    execute(**common, retry_errors=False, http=httpx.Client(transport=httpx.MockTransport(handler)))
    assert calls["n"] == 1
    row = json.loads(path.read_text(encoding="utf-8"))
    assert row["passed"] is False
    assert "bad request" in row["error"]
    execute(**common, retry_errors=False, http=httpx.Client(transport=httpx.MockTransport(handler)))
    assert calls["n"] == 1
    assert path.read_text(encoding="utf-8").count("\n") == 1
    execute(**common, retry_errors=True, http=httpx.Client(transport=httpx.MockTransport(handler)))
    assert calls["n"] == 2


def test_failed_attempt_cost_is_added_and_logged(tmp_path):
    calls = {"n": 0}

    def handler(_request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(
                500,
                json={
                    "error": {"message": "overloaded", "type": "api_error"},
                    "usage": {
                        "input_tokens": 10,
                        "output_tokens": 0,
                        "total_tokens": 10,
                        "cost": {"currency": "USD", "total_cost": 0.001},
                    },
                },
            )
        return httpx.Response(200, json=_agent_body("22.5", total_cost=0.02, with_tools=False))

    tasks, gold = _tasks()
    path = tmp_path / "runs.jsonl"
    execute(
        tasks=[tasks[1]],
        gold=gold,
        catalog=_catalog(),
        study=_study(max_retries=1),
        results_path=path,
        max_spend_usd=5,
        repeats=1,
        endpoint="agent",
        dry_run=False,
        retry_errors=False,
        today=TODAY,
        api_key="test-key",
        http=httpx.Client(transport=httpx.MockTransport(handler)),
        sleep=lambda _seconds: None,
    )
    row = json.loads(path.read_text(encoding="utf-8"))
    assert row["retries"][0]["reason"].startswith("HTTP 500")
    assert row["retries"][0]["cost_usd"] == 0.001
    assert row["retries"][0]["input_tokens"] == 10
    assert row["cost_usd"] == pytest.approx(0.021)
    assert row["cost_source"] == "usage.cost.total_cost+failed_attempts"


def test_observed_mean_lets_a_cell_run_when_the_config_estimate_would_block(tmp_path):
    prior = {
        "schema_version": 1,
        "task": "already-ran",
        "category": "web-lookup",
        "needs_search": True,
        "model": "perplexity/glm-5.3-flash",
        "endpoint": "agent",
        "code_mode": False,
        "repeat": 1,
        "raw_answer": "FR",
        "passed": True,
        "cost_usd": 0.01,
        "cost_source": "usage.cost.total_cost",
        "started_at": "2026-12-07T00:00:00+00:00",
    }
    path = tmp_path / "runs.jsonl"
    path.write_text(json.dumps(prior) + "\n", encoding="utf-8")
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        payload = json.loads(request.content.decode())
        assert "programmatic_tool_calling" not in json.dumps(payload.get("tools", []))
        return httpx.Response(200, json=_agent_body("FR", total_cost=0.02))

    tasks, gold = _tasks()
    study = _study(
        planning_estimate=PlanningEstimate(
            no_search_input_tokens=0,
            no_search_output_tokens=0,
            search_input_tokens_per_call=0,
            search_output_tokens=0,
            web_search_usd_per_call=1.0,
        )
    )
    report = execute(
        tasks=[tasks[0]],
        gold=gold,
        catalog=_catalog(),
        study=study,
        results_path=path,
        max_spend_usd=0.05,
        repeats=1,
        endpoint="agent",
        dry_run=False,
        retry_errors=False,
        today=TODAY,
        api_key="test-key",
        http=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    assert calls["n"] == 1
    assert "blocked=1" in report


def test_real_run_without_a_key_raises(tmp_path):
    tasks, gold = _tasks()
    with pytest.raises(RuntimeError, match="PERPLEXITY_API_KEY"):
        execute(
            tasks=tasks,
            gold=gold,
            catalog=_catalog(),
            study=_study(),
            results_path=tmp_path / "runs.jsonl",
            max_spend_usd=1,
            repeats=1,
            endpoint="all",
            dry_run=False,
            retry_errors=False,
            today=TODAY,
            api_key=None,
        )
