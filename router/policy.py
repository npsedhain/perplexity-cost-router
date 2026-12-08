"""Router stub and the offline comparison against always-best and always-cheapest.

The cascade tries cheaper arms first and escalates when a grader-free check
rejects the answer. The check looks at emptiness, refusal phrasing, and the
answer shape declared by the task (number, JSON, short text). It does not read
the gold snapshot.

The classifier picks one arm from task features: a search task goes to the
cheapest Agent model with Code Mode on; a no-search task goes to the cheapest
Orchestrator model. That Code Mode choice is a hypothesis to measure, not a
finding.

``evaluate`` replays recorded runs. It does not call the API. Held-out task ids
come from config. Baselines are chosen on the other tasks only.

success_per_dollar is successes / total cost. It is blank when the total is
missing or zero. cost_per_success is total cost / successes, blank when there
are no successes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from router.config import ConfidenceConfig, ModelCatalog, RouterConfig
from router.graders import extract_json_object, extract_number
from router.pricing import effective_rates, rates_untrusted
from router.results import collapse_attempts
from router.tasks import Task


@dataclass(frozen=True)
class Arm:
    endpoint: str
    model: str
    code_mode: bool

    def label(self) -> str:
        mode = "on" if self.code_mode else "off"
        return f"{self.endpoint} {self.model} code_mode={mode}"

    def can_serve(self, task: Task) -> bool:
        if self.endpoint == "orchestrator" and (task.needs_search or self.code_mode):
            return False
        if self.code_mode and not task.needs_search:
            return False
        return True


@dataclass
class Trial:
    policy: str
    task: str
    repeat: int
    status: str
    passed: bool | None
    cost_usd: float | None
    detail: str


def ladder_for(task: Task, catalog: ModelCatalog, today: date) -> list[Arm]:
    """Cheapest published input rate, then output rate, then config order.

    Code Mode off is ordered before on at the same token price because the
    planning estimate assumes fewer search calls. Search tasks omit the
    Orchestrator. No-search tasks omit Code Mode.
    """

    ranked: list[tuple[float, float, int, int, bool, Arm]] = []
    orchestrator_models = _routable(catalog.orchestrator_models, today)
    agent_models = _routable(catalog.agent_models, today)
    if not task.needs_search:
        for index, model in enumerate(orchestrator_models):
            rates, _notes = effective_rates(model, today)
            arm = Arm("orchestrator", model.id, False)
            ranked.append((rates.input_usd_per_1m, rates.output_usd_per_1m, 0, index, False, arm))
    for index, model in enumerate(agent_models):
        modes = [False, True] if task.needs_search else [False]
        for mode in modes:
            rates, _notes = effective_rates(model, today)
            arm = Arm("agent", model.id, mode)
            ranked.append((rates.input_usd_per_1m, rates.output_usd_per_1m, 1, index, mode, arm))
    ranked.sort(key=lambda item: (item[0], item[1], item[2], item[3], item[4]))
    return [item[-1] for item in ranked]


def _routable(models: list, today: date) -> list:
    trusted = [model for model in models if not rates_untrusted(model, today)]
    return trusted or list(models)


class CascadeRouter:
    def __init__(self, catalog: ModelCatalog, confidence: ConfidenceConfig, today: date):
        self.catalog = catalog
        self.confidence = confidence
        self.today = today

    def ladder(self, task: Task) -> list[Arm]:
        return ladder_for(task, self.catalog, self.today)

    def accept(self, task: Task, answer: str | None) -> tuple[bool, str]:
        return accepts(task, answer, self.confidence)


class FeatureClassifier:
    """One arm from task features. No cascade."""

    def __init__(self, catalog: ModelCatalog, today: date):
        self.catalog = catalog
        self.today = today

    def choose(self, task: Task) -> Arm:
        ladder = ladder_for(task, self.catalog, self.today)
        if task.needs_search:
            cheapest = next(arm.model for arm in ladder if arm.endpoint == "agent")
            for arm in ladder:
                if arm.endpoint == "agent" and arm.model == cheapest and arm.code_mode:
                    return arm
            raise RuntimeError("search ladder has no code-mode arm")
        return ladder[0]


def accepts(task: Task, answer: str | None, confidence: ConfidenceConfig) -> tuple[bool, str]:
    text = (answer or "").strip()
    if not text:
        return False, "empty"
    folded = text.casefold()
    for marker in confidence.refusal_substrings:
        if marker.casefold() in folded:
            return False, f"refusal:{marker}"
    shape = task.grader.resolved_shape()
    if shape == "json" and extract_json_object(text) is None:
        return False, "json-parse-failed"
    if shape == "number" and extract_number(text) is None:
        return False, "no-number"
    if shape == "short_text" and len(text) > confidence.max_chars_short_answer:
        return False, "longer-than-short-answer"
    return True, "accepted"


def evaluate_policies(
    tasks: list[Task],
    catalog: ModelCatalog,
    router: RouterConfig,
    rows: list[dict],
    *,
    today: date,
) -> str:
    known = {task.id for task in tasks}
    missing_ids = [task_id for task_id in router.holdout_task_ids if task_id not in known]
    if missing_ids:
        raise ValueError(f"holdout task ids are not in the task set: {', '.join(missing_ids)}")
    holdout_ids = set(router.holdout_task_ids)
    train = [task for task in tasks if task.id not in holdout_ids]
    holdout = [task for task in tasks if task.id in holdout_ids]
    cells = collapse_attempts(rows)
    train_cells = [cell for cell in cells if cell["task"] not in holdout_ids]
    index = {
        (cell["task"], cell["model"], cell["endpoint"], bool(cell["code_mode"]), int(cell["repeat"])): cell
        for cell in cells
    }
    cascade = CascadeRouter(catalog, router.confidence, today)
    classifier = FeatureClassifier(catalog, today)
    best = _select_arm(train_cells, prefer="best")
    cheapest = _select_arm(train_cells, prefer="cheapest")
    policies = {
        "cascade": lambda task, repeat: _simulate_cascade(task, repeat, cascade, index),
        "classifier": lambda task, repeat: _simulate_single("classifier", classifier.choose(task), task, repeat, index),
        "always_best": lambda task, repeat: _simulate_baseline("always_best", best, task, repeat, index),
        "always_cheapest": lambda task, repeat: _simulate_baseline("always_cheapest", cheapest, task, repeat, index),
    }
    trials: list[Trial] = []
    for task in holdout:
        for repeat in _repeats_for(task.id, cells):
            for name, simulate in policies.items():
                trials.append(simulate(task, repeat))
    return _render(trials, holdout, train, best, cheapest, n_rows=len(rows))


def _repeats_for(task_id: str, cells: list[dict]) -> list[int]:
    found = sorted({int(cell["repeat"]) for cell in cells if cell["task"] == task_id})
    return found or [1]


def _select_arm(cells: list[dict], *, prefer: str) -> Arm | None:
    grouped: dict[Arm, list[dict]] = {}
    for cell in cells:
        arm = Arm(str(cell["endpoint"]), str(cell["model"]), bool(cell["code_mode"]))
        grouped.setdefault(arm, []).append(cell)
    ranked: list[tuple[tuple, Arm]] = []
    for arm, group in grouped.items():
        successes = sum(1 for cell in group if cell.get("passed") is True)
        rate = successes / len(group)
        priced = [float(cell["cost_usd"]) for cell in group if cell.get("cost_usd") is not None]
        mean = sum(priced) / len(priced) if priced else None
        if prefer == "cheapest" and mean is None:
            continue
        # None mean sorts last for "best" (unknown cost loses a tie) and is excluded above for cheapest.
        mean_key = mean if mean is not None else float("inf")
        if prefer == "best":
            key = (-rate, mean_key, arm.endpoint, arm.model, arm.code_mode)
        else:
            key = (mean_key, -rate, arm.endpoint, arm.model, arm.code_mode)
        ranked.append((key, arm))
    if not ranked:
        return None
    ranked.sort(key=lambda item: item[0])
    return ranked[0][1]


def _lookup(index: dict, task: Task, arm: Arm, repeat: int) -> dict | None:
    return index.get((task.id, arm.model, arm.endpoint, arm.code_mode, repeat))


def _simulate_single(policy: str, arm: Arm, task: Task, repeat: int, index: dict) -> Trial:
    if not arm.can_serve(task):
        return Trial(policy, task.id, repeat, "inapplicable", False, 0.0, f"{arm.label()} cannot serve this task")
    cell = _lookup(index, task, arm, repeat)
    if cell is None:
        return Trial(policy, task.id, repeat, "missing", None, None, f"no recorded run for {arm.label()}")
    cost = cell.get("cost_usd")
    return Trial(
        policy,
        task.id,
        repeat,
        "scored",
        bool(cell.get("passed")),
        None if cost is None else float(cost),
        arm.label(),
    )


def _simulate_baseline(policy: str, arm: Arm | None, task: Task, repeat: int, index: dict) -> Trial:
    if arm is None:
        return Trial(policy, task.id, repeat, "missing", None, None, "baseline was not selected; training runs have no usable cost")
    return _simulate_single(policy, arm, task, repeat, index)


def _simulate_cascade(task: Task, repeat: int, router: CascadeRouter, index: dict) -> Trial:
    cost = 0.0
    unpriced = False
    used = 0
    last_passed = False
    last_reason = "cascade exhausted"
    for arm in router.ladder(task):
        cell = _lookup(index, task, arm, repeat)
        if cell is None:
            return Trial(
                "cascade",
                task.id,
                repeat,
                "missing",
                None,
                None,
                f"no recorded run for {arm.label()} after {used} attempts",
            )
        used += 1
        if cell.get("cost_usd") is None:
            unpriced = True
        else:
            cost += float(cell["cost_usd"])
        last_passed = bool(cell.get("passed"))
        accept, reason = router.accept(task, cell.get("raw_answer"))
        last_reason = reason
        if accept:
            return Trial(
                "cascade",
                task.id,
                repeat,
                "scored",
                last_passed,
                None if unpriced else cost,
                f"accepted {arm.label()} ({reason})",
            )
    if used == 0:
        return Trial("cascade", task.id, repeat, "missing", None, None, "empty ladder")
    return Trial(
        "cascade",
        task.id,
        repeat,
        "scored",
        last_passed,
        None if unpriced else cost,
        last_reason,
    )


def _render(
    trials: list[Trial],
    holdout: list[Task],
    train: list[Task],
    best: Arm | None,
    cheapest: Arm | None,
    *,
    n_rows: int,
) -> str:
    lines = [
        "# Router evaluation",
        "",
        "Offline replay of recorded runs. Not a new API call.",
        f"Recorded attempts in the file: {n_rows}.",
        f"Train tasks: {', '.join(task.id for task in train) or '(none)'}.",
        f"Holdout tasks: {', '.join(task.id for task in holdout) or '(none)'}.",
        f"always_best arm: {best.label() if best else ''}",
        f"always_cheapest arm: {cheapest.label() if cheapest else ''}",
        "",
        "success_per_dollar = successes / total_cost_usd. Blank when the cost is missing or zero.",
        "cost_per_success_usd = total_cost_usd / successes. Blank when there are no successes.",
        "inapplicable means the selected arm cannot serve that task; it counts as a scored failure with cost 0.",
        "missing means the log does not contain a run the policy needed; it is not counted as a failure.",
        "",
        "| policy | trials_scored | trials_missing | successes | total_cost_usd | success_rate | success_per_dollar | cost_per_success_usd |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    if n_rows == 0:
        for name in ("cascade", "classifier", "always_best", "always_cheapest"):
            lines.append(f"| {name} |  |  |  |  |  |  |  |")
        lines.append("")
        lines.append("No recorded runs. Metrics are blank.")
        lines.append("")
        return "\n".join(lines)
    for name in ("cascade", "classifier", "always_best", "always_cheapest"):
        group = [trial for trial in trials if trial.policy == name]
        lines.append("| " + " | ".join(_summary_cells(name, group)) + " |")
    lines.append("")
    return "\n".join(lines)


def _summary_cells(name: str, trials: list[Trial]) -> list[str]:
    scored = [trial for trial in trials if trial.status in {"scored", "inapplicable"}]
    missing = sum(1 for trial in trials if trial.status == "missing")
    successes = sum(1 for trial in scored if trial.passed)
    costs = [trial.cost_usd for trial in scored]
    if not scored or any(cost is None for cost in costs):
        total = None
    else:
        total = float(sum(cost or 0.0 for cost in costs))
    rate = (successes / len(scored)) if scored else None
    per_dollar = (successes / total) if total else None
    per_success = (total / successes) if total is not None and successes else None
    return [
        name,
        str(len(scored)) if scored else "",
        str(missing) if missing else "",
        str(successes) if scored else "",
        _num(total),
        f"{rate:.4f}" if rate is not None else "",
        _num(per_dollar),
        _num(per_success),
    ]


def _num(value: float | None) -> str:
    if value is None:
        return ""
    return f"{value:.6f}"
