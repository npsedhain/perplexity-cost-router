"""Load pilot tasks and join them to frozen gold snapshots."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from router.graders import GraderSpec, resolve_python_grader


class Task(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    category: str
    needs_search: bool
    prompt: str = Field(min_length=1)
    grader: GraderSpec
    # How many separate lookups the prompt asks for. Omitted on a search task
    # means 1, which is what every pilot search run actually did. No-search
    # tasks stay at 0. The planner multiplies per-call input tokens and the
    # web_search fee by this count. Code mode does not change it: the pilot
    # logged one search_web invocation with code mode on and off.
    search_calls: int | None = None

    @model_validator(mode="after")
    def _normalize_search_calls(self) -> Task:
        if self.needs_search:
            if self.search_calls is None:
                self.search_calls = 1
            elif self.search_calls < 1:
                raise ValueError(f"{self.id}: search_calls must be >= 1 when needs_search is true")
        else:
            if self.search_calls not in (None, 0):
                raise ValueError(f"{self.id}: search_calls must be 0 when needs_search is false")
            self.search_calls = 0
        return self


def load_gold(path: Path) -> dict[str, dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must be a JSON object keyed by snapshot id")
    gold: dict[str, dict[str, Any]] = {}
    for key, value in payload.items():
        if not isinstance(value, dict):
            raise ValueError(f"{path}: snapshot {key} must be an object")
        gold[str(key)] = value
    return gold


def load_tasks(tasks_dir: Path, gold_path: Path) -> list[Task]:
    gold = load_gold(gold_path)
    paths = sorted(tasks_dir.glob("*.yaml")) + sorted(tasks_dir.glob("*.yml"))
    jsonl_paths = sorted(tasks_dir.glob("*.jsonl"))
    if not paths and not jsonl_paths:
        raise ValueError(f"no tasks in {tasks_dir}")
    tasks: list[Task] = []
    seen: set[str] = set()
    for path in paths:
        with path.open(encoding="utf-8") as handle:
            raw = yaml.safe_load(handle)
        tasks.append(_validate_task(raw, path.name, gold, seen))
    for path in jsonl_paths:
        with path.open(encoding="utf-8") as handle:
            for lineno, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                raw = json.loads(line)
                tasks.append(_validate_task(raw, f"{path.name}:{lineno}", gold, seen))
    return tasks


def _validate_task(raw: Any, label: str, gold: dict[str, dict[str, Any]], seen: set[str]) -> Task:
    if not isinstance(raw, dict):
        raise ValueError(f"{label} is not a task object")
    task = Task.model_validate(raw)
    if task.id in seen:
        raise ValueError(f"duplicate task id {task.id}")
    seen.add(task.id)
    if task.grader.snapshot not in gold:
        raise ValueError(f"{task.id} references missing snapshot {task.grader.snapshot}")
    if task.grader.function:
        resolve_python_grader(task.grader.function)
    return task
