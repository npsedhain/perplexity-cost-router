"""A transport that never returns must not stall the grid."""

import json
import threading
import time

import httpx

from router.config import PlanningEstimate
from router.runner import execute
from tests.test_runner import TODAY, _catalog, _study, _tasks


class _Hang(httpx.BaseTransport):
    def __init__(self) -> None:
        self.calls = 0
        self._lock = threading.Lock()

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        with self._lock:
            self.calls += 1
            call = self.calls
        if call == 1:
            threading.Event().wait()
        return httpx.Response(200, json={"choices": [{"message": {"content": "22.5"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})


def test_hung_transport_is_recorded_and_the_next_cell_runs(tmp_path):
    tasks, gold = _tasks()
    quiet = tasks[1]
    tasks = [quiet, quiet.model_copy(update={"id": "calc-b"})]
    study = _study(
        cell_deadline_s=0.4,
        max_retries=1,
        timeout_s=30,
        concurrency=1,
        planning_estimate=PlanningEstimate(
            no_search_input_tokens=10,
            no_search_output_tokens=0,
            search_input_tokens_per_call=10,
            search_output_tokens=0,
            web_search_usd_per_call=0.0,
        ),
    )
    transport = _Hang()
    started = time.monotonic()
    report = execute(
        tasks=tasks,
        gold=gold,
        catalog=_catalog(),
        study=study,
        results_path=tmp_path / "runs.jsonl",
        max_spend_usd=25,
        repeats=1,
        endpoint="orchestrator",
        dry_run=False,
        retry_errors=False,
        today=TODAY,
        api_key="test-key",
        http=httpx.Client(transport=transport, timeout=None),
    )
    elapsed = time.monotonic() - started
    assert elapsed < 3.0, elapsed
    rows = [json.loads(line) for line in (tmp_path / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 2
    assert any("deadline" in (row.get("error") or "") for row in rows)
    assert "errors=" in report
