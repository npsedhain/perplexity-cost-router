"""Append-only JSONL of runs. One line per attempt. Resume skips keys already present."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

_append_lock = threading.Lock()


class RunRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    schema_version: int = 1
    task: str
    category: str
    needs_search: bool
    model: str
    endpoint: Literal["agent", "orchestrator"]
    code_mode: bool
    repeat: int = Field(ge=1)
    raw_answer: str | None = None
    passed: bool | None = None
    grader: str | None = None
    grade_detail: str | None = None
    # Previous grade, kept when `router regrade` applies the current graders.
    grade_v1: dict[str, Any] | None = None
    cost_usd: float | None = None
    cost_source: str | None = None
    currency: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    latency_ms: float | None = None
    tool_calls: dict[str, Any] | None = None
    error: str | None = None
    response_id: str | None = None
    response_status: str | None = None
    http_status: int | None = None
    attempts: int = 1
    # Failed tries before the final response. Each entry has attempt, reason,
    # status_code, and whatever usage/cost that error body actually carried.
    retries: list[dict[str, Any]] = Field(default_factory=list)
    estimate_usd: float | None = None
    started_at: str


def run_key(row: dict[str, Any]) -> tuple[str, str, str, bool, int]:
    return (
        str(row["task"]),
        str(row["model"]),
        str(row["endpoint"]),
        bool(row["code_mode"]),
        int(row["repeat"]),
    )


def load_runs(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{lineno}: invalid JSON") from exc
            rows.append(RunRecord.model_validate(payload).model_dump(mode="json"))
    return rows


def append_run(path: Path, record: RunRecord) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record.model_dump(mode="json"), ensure_ascii=False) + "\n"
    with _append_lock:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line)
            handle.flush()


def latest_by_key(rows: list[dict[str, Any]]) -> dict[tuple, dict[str, Any]]:
    latest: dict[tuple, dict[str, Any]] = {}
    for row in rows:
        latest[run_key(row)] = row
    return latest


def total_recorded_spend(rows: list[dict[str, Any]]) -> float:
    """Sum every attempt. A retry that was billed counts, even if a later row exists."""

    total = 0.0
    for row in rows:
        cost = row.get("cost_usd")
        if cost is not None:
            total += float(cost)
    return total


def collapse_attempts(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per cell. Cost is the sum of attempts. Pass/fail is the latest row."""

    grouped: dict[tuple, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(run_key(row), []).append(row)
    collapsed: list[dict[str, Any]] = []
    for key_rows in grouped.values():
        last = dict(key_rows[-1])
        costs = [float(row["cost_usd"]) for row in key_rows if row.get("cost_usd") is not None]
        last["cost_usd"] = sum(costs) if costs else None
        last["attempts_recorded"] = len(key_rows)
        collapsed.append(last)
    return collapsed


def should_skip(latest: dict[str, Any] | None, *, retry_errors: bool) -> bool:
    if latest is None:
        return False
    if retry_errors and latest.get("error"):
        return False
    return True
