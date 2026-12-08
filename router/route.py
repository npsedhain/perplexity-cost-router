"""Pick an arm from the runs log and score it with leave-one-task-out.

An arm is an endpoint, a model, and a code-mode flag. For a task, the router
looks at the other tasks in the same category and keeps arms whose pass rate
is at least ``min_pass_rate``. Among those it picks the lowest cost per
success (total cost divided by successes). If none clear the threshold, it
falls back to the highest pass rate, then the lowest mean cost, and says so.

Prompt length is recorded on the decision and is not used to split the pool.
Splitting further would leave too few cells for a rate.

The oracle, for each task and repeat, is the cheapest arm that passed that
repeat. Fixed arms are scored on the cells they actually have. Comparisons
use the latest row per (task, arm, repeat).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from router.results import latest_by_key


@dataclass(frozen=True)
class Arm:
    endpoint: str
    model: str
    code_mode: bool

    def label(self) -> str:
        mode = "on" if self.code_mode else "off"
        return f"{self.endpoint} {self.model} code_mode={mode}"

    def can_serve(self, needs_search: bool) -> bool:
        if self.endpoint == "orchestrator" and (needs_search or self.code_mode):
            return False
        if self.code_mode and not needs_search:
            return False
        return True


@dataclass(frozen=True)
class TaskView:
    id: str
    category: str
    needs_search: bool
    prompt_length: int = 0


@dataclass
class ArmStat:
    arm: Arm
    trials: int
    successes: int
    pass_rate: float
    mean_cost: float | None
    total_cost: float
    cost_per_success: float | None


@dataclass
class Decision:
    task_id: str
    arm: Arm | None
    fallback: bool
    reason: str
    prompt_length: int
    category: str


@dataclass
class Score:
    name: str
    trials: int
    successes: int
    missing: int
    total_cost: float | None
    pass_rate: float | None
    cost_per_success: float | None


@dataclass
class CrossValidation:
    decisions: list[Decision]
    scores: list[Score] = field(default_factory=list)
    min_pass_rate: float = 0.9


def latest_cells(rows: list[dict]) -> list[dict]:
    """Latest row for each task, arm, and repeat. Earlier retries are not summed."""

    return list(latest_by_key(rows).values())


def arm_of(row: dict) -> Arm:
    return Arm(str(row["endpoint"]), str(row["model"]), bool(row["code_mode"]))


def views_from_rows(rows: list[dict]) -> list[TaskView]:
    found: dict[str, TaskView] = {}
    for row in rows:
        found[str(row["task"])] = TaskView(
            str(row["task"]),
            str(row.get("category") or ""),
            bool(row.get("needs_search")),
        )
    return [found[key] for key in sorted(found)]


def _stats(cells: list[dict]) -> dict[Arm, ArmStat]:
    grouped: dict[Arm, list[dict]] = {}
    for cell in cells:
        grouped.setdefault(arm_of(cell), []).append(cell)
    out: dict[Arm, ArmStat] = {}
    for arm, group in grouped.items():
        successes = sum(1 for cell in group if cell.get("passed") is True)
        costs = [float(cell["cost_usd"]) for cell in group if cell.get("cost_usd") is not None]
        total = sum(costs)
        mean = total / len(costs) if costs else None
        rate = successes / len(group) if group else 0.0
        per = total / successes if successes and costs else None
        out[arm] = ArmStat(arm, len(group), successes, rate, mean, total, per)
    return out


def _pool(task: TaskView, cells: list[dict]) -> list[dict]:
    others = [cell for cell in cells if cell["task"] != task.id]
    same_category = [cell for cell in others if cell.get("category") == task.category]
    if same_category:
        return same_category
    return [cell for cell in others if bool(cell.get("needs_search")) == task.needs_search]


def choose_arm(task: TaskView, train_cells: list[dict], min_pass_rate: float) -> Decision:
    stats = _stats(_pool(task, train_cells))
    eligible = [
        stat
        for stat in stats.values()
        if stat.arm.can_serve(task.needs_search) and stat.pass_rate + 1e-12 >= min_pass_rate and stat.cost_per_success is not None
    ]
    if eligible:
        eligible.sort(key=lambda stat: (stat.cost_per_success, stat.mean_cost or 0.0, stat.arm.label()))
        chosen = eligible[0]
        return Decision(
            task.id,
            chosen.arm,
            False,
            f"pass_rate {chosen.pass_rate:.3f} cost_per_success {chosen.cost_per_success:.6f}",
            task.prompt_length,
            task.category,
        )
    fallback = [
        stat
        for stat in stats.values()
        if stat.arm.can_serve(task.needs_search) and stat.mean_cost is not None
    ]
    if not fallback:
        return Decision(task.id, None, True, "no arm in the training pool can serve this task", task.prompt_length, task.category)
    fallback.sort(key=lambda stat: (-stat.pass_rate, stat.mean_cost or 0.0, stat.arm.label()))
    chosen = fallback[0]
    return Decision(
        task.id,
        chosen.arm,
        True,
        f"no arm reached {min_pass_rate:.2f}; fallback pass_rate {chosen.pass_rate:.3f}",
        task.prompt_length,
        task.category,
    )


def _index(cells: list[dict]) -> dict[tuple, dict]:
    return {
        (cell["task"], cell["endpoint"], cell["model"], bool(cell["code_mode"]), int(cell["repeat"])): cell
        for cell in cells
    }


def _summarize(name: str, trials: list[tuple[bool | None, float | None]]) -> Score:
    """Each trial is (passed or None if missing, cost or None)."""

    scored = [trial for trial in trials if trial[0] is not None]
    missing = len(trials) - len(scored)
    successes = sum(1 for passed, _cost in scored if passed)
    costs = [cost for _passed, cost in scored if cost is not None]
    total = sum(costs) if costs and len(costs) == len(scored) else (sum(costs) if costs else None)
    # If some scored trials lack a cost, still sum the known costs and blank the ratio.
    known = [cost for _passed, cost in scored if cost is not None]
    total_known = sum(known) if known else None
    unpriced = any(cost is None for _passed, cost in scored)
    rate = successes / len(scored) if scored else None
    per = (total_known / successes) if successes and total_known is not None and not unpriced else None
    return Score(name, len(scored), successes, missing, None if unpriced else total_known, rate, per)


def leave_one_task_out(
    tasks: list[TaskView],
    rows: list[dict],
    *,
    min_pass_rate: float = 0.9,
) -> CrossValidation:
    cells = latest_cells(rows)
    by_task = {task.id: task for task in tasks}
    # Tasks that appear only in the log still get a view.
    for view in views_from_rows(rows):
        by_task.setdefault(view.id, view)
    ordered = [by_task[key] for key in sorted(by_task)]
    decisions = [choose_arm(task, cells, min_pass_rate) for task in ordered]
    index = _index(cells)
    arms = sorted({arm_of(cell) for cell in cells}, key=lambda arm: arm.label())

    def repeats_for(task_id: str) -> list[int]:
        return sorted({int(cell["repeat"]) for cell in cells if cell["task"] == task_id})

    router_trials: list[tuple[bool | None, float | None]] = []
    for decision in decisions:
        task = by_task[decision.task_id]
        for repeat in repeats_for(task.id):
            if decision.arm is None:
                router_trials.append((None, None))
                continue
            cell = index.get((task.id, decision.arm.endpoint, decision.arm.model, decision.arm.code_mode, repeat))
            if cell is None:
                router_trials.append((None, None))
            else:
                cost = cell.get("cost_usd")
                router_trials.append((bool(cell.get("passed")), None if cost is None else float(cost)))

    scores = [_summarize("router", router_trials), _summarize("oracle", _oracle_trials(cells))]
    for arm in arms:
        trials = []
        for task in ordered:
            if not arm.can_serve(task.needs_search):
                continue
            for repeat in repeats_for(task.id):
                cell = index.get((task.id, arm.endpoint, arm.model, arm.code_mode, repeat))
                if cell is None:
                    trials.append((None, None))
                else:
                    cost = cell.get("cost_usd")
                    trials.append((bool(cell.get("passed")), None if cost is None else float(cost)))
        scores.append(_summarize(arm.label(), trials))
    return CrossValidation(decisions, scores, min_pass_rate)


def _oracle_trials(cells: list[dict]) -> list[tuple[bool | None, float | None]]:
    groups: dict[tuple, list[dict]] = {}
    for cell in cells:
        groups.setdefault((cell["task"], int(cell["repeat"])), []).append(cell)
    trials: list[tuple[bool | None, float | None]] = []
    for group in groups.values():
        passed = [cell for cell in group if cell.get("passed") is True and cell.get("cost_usd") is not None]
        if passed:
            chosen = min(passed, key=lambda cell: (float(cell["cost_usd"]), arm_of(cell).label()))
            trials.append((True, float(chosen["cost_usd"])))
            continue
        costs = [float(cell["cost_usd"]) for cell in group if cell.get("cost_usd") is not None]
        trials.append((False, min(costs) if costs else None))
    return trials


def render_validation(result: CrossValidation) -> str:
    lines = [
        "# Router leave-one-task-out",
        "",
        f"Minimum pass rate: {result.min_pass_rate:.2f}.",
        "Training cells are the other tasks in the same category.",
        "cost_per_success is total cost divided by successes. Blank when the cost is missing or there are no successes.",
        "",
        "| policy | trials | successes | missing | pass_rate | total_cost_usd | cost_per_success_usd |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for score in result.scores:
        lines.append(
            "| "
            + " | ".join(
                [
                    score.name,
                    str(score.trials),
                    str(score.successes),
                    str(score.missing) if score.missing else "0",
                    "" if score.pass_rate is None else f"{score.pass_rate:.4f}",
                    "" if score.total_cost is None else f"{score.total_cost:.6f}",
                    "" if score.cost_per_success is None else f"{score.cost_per_success:.6f}",
                ]
            )
            + " |"
        )
    lines.append("")
    lines.append("## Chosen arms")
    lines.append("")
    lines.append("| task | category | prompt_length | arm | fallback | reason |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for decision in result.decisions:
        lines.append(
            f"| {decision.task_id} | {decision.category} | {decision.prompt_length} | "
            f"{decision.arm.label() if decision.arm else ''} | {str(decision.fallback).lower()} | {decision.reason} |"
        )
    lines.append("")
    return "\n".join(lines)
