"""The experiment grid: task × model × code mode × repeat, with illegal cells removed."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from router.config import ModelCatalog, StudyConfig
from router.pricing import planning_cost
from router.tasks import Task


@dataclass(frozen=True)
class Cell:
    task_id: str
    category: str
    needs_search: bool
    endpoint: str
    model: str
    code_mode: bool
    repeat: int
    estimate_usd: float

    @property
    def key(self) -> tuple[str, str, str, bool, int]:
        return (self.task_id, self.model, self.endpoint, self.code_mode, self.repeat)


def build_grid(
    tasks: list[Task],
    catalog: ModelCatalog,
    study: StudyConfig,
    *,
    repeats: int,
    endpoint: str,
    today: date,
) -> list[Cell]:
    """Cheapest-first within the config order, which is already price order.

    Code Mode is only crossed with Agent API search tasks. The Orchestrator
    has no tools, so it only receives needs_search=false tasks, with code_mode
    false. No-search Agent calls also stay code_mode false: turning Code Mode
    on requires a tool whose allowed_callers include programmatic.
    """

    if endpoint not in {"all", "agent", "orchestrator"}:
        raise ValueError("endpoint must be all, agent, or orchestrator")
    cells: list[Cell] = []
    for task in tasks:
        for model in _models_for(task, catalog, endpoint):
            modes = _modes_for(task, model.endpoint)
            for code_mode in modes:
                estimate = planning_cost(
                    model,
                    needs_search=task.needs_search,
                    code_mode=code_mode,
                    search_calls=task.search_calls or 0,
                    assumptions=study.planning_estimate,
                    today=today,
                )
                for repeat in range(1, repeats + 1):
                    cells.append(
                        Cell(
                            task_id=task.id,
                            category=task.category,
                            needs_search=task.needs_search,
                            endpoint=model.endpoint,
                            model=model.id,
                            code_mode=code_mode,
                            repeat=repeat,
                            estimate_usd=estimate,
                        )
                    )
    # Lowest planning estimate first so a cap pays for cheaper calls before
    # expensive ones. Ties follow task id, then endpoint, model, code mode.
    cells.sort(key=lambda cell: (cell.estimate_usd, cell.task_id, cell.endpoint, cell.model, cell.code_mode, cell.repeat))
    return cells


def _models_for(task: Task, catalog: ModelCatalog, endpoint: str):
    models = []
    if endpoint in {"all", "agent"}:
        models.extend(catalog.agent_models)
    if endpoint in {"all", "orchestrator"} and not task.needs_search:
        models.extend(catalog.orchestrator_models)
    return models


def _modes_for(task: Task, endpoint: str) -> list[bool]:
    if endpoint == "agent" and task.needs_search:
        return [False, True]
    return [False]
