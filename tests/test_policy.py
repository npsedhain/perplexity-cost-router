from datetime import date

import pytest

from router.config import ConfidenceConfig, ModelCatalog, ModelSpec, RouterConfig, load_models, repo_root
from router.graders import GraderSpec
from router.policy import FeatureClassifier, accepts, evaluate_policies
from router.tasks import Task, load_tasks

TODAY = date(2026, 12, 7)


def _task(task_id: str, needs_search: bool) -> Task:
    return Task(
        id=task_id,
        category="web-lookup" if needs_search else "multi-step-calc",
        needs_search=needs_search,
        prompt="Question?",
        grader=GraderSpec(type="numeric", snapshot=task_id),
    )


def _row(task: str, endpoint: str, model: str, *, passed: bool, cost: float, answer: str, code_mode: bool = False) -> dict:
    return {
        "task": task,
        "endpoint": endpoint,
        "model": model,
        "code_mode": code_mode,
        "repeat": 1,
        "passed": passed,
        "cost_usd": cost,
        "raw_answer": answer,
    }


def test_classifier_uses_task_features_and_published_rates():
    root = repo_root()
    catalog = load_models(root / "config" / "models.yaml")
    tasks = load_tasks(root / "tasks" / "pilot", root / "tasks" / "gold" / "pilot.json")
    by_id = {task.id: task for task in tasks}
    classifier = FeatureClassifier(catalog, TODAY)
    search = classifier.choose(by_id["web-iso-france"])
    assert search.endpoint == "agent"
    assert search.model == "perplexity/glm-5.3-flash"
    assert search.code_mode is True
    quiet = classifier.choose(by_id["reason-divisible"])
    assert quiet.endpoint == "orchestrator"
    assert quiet.model == "perplexity/glm-5.3-flash"
    assert quiet.code_mode is False
    # After the $0 window, deepseek's post-promo rate was not published, so the
    # router keeps the model whose after_promo rates are on file.
    later = FeatureClassifier(catalog, date(2026, 12, 16)).choose(by_id["reason-divisible"])
    assert later.model == "perplexity/glm-5.3-flash"


def test_confidence_does_not_read_the_gold_answer():
    task = _task("n", False)
    confidence = ConfidenceConfig(max_chars_short_answer=20, refusal_substrings=["i don't know"])
    assert accepts(task, "22.5", confidence)[0]
    assert accepts(task, "I don't know", confidence) == (False, "refusal:i don't know")
    assert accepts(task, "", confidence)[0] is False
    short = Task(
        id="s",
        category="no-search-reasoning",
        needs_search=False,
        prompt="?",
        grader=GraderSpec(type="exact", snapshot="s"),
    )
    assert accepts(short, "x" * 21, confidence)[0] is False


def test_evaluate_compares_success_per_dollar_on_held_out_tasks():
    catalog = ModelCatalog(
        agent_models=[
            ModelSpec(id="agent/best", endpoint="agent", input_usd_per_1m=1, output_usd_per_1m=1, cache_read_usd_per_1m=0)
        ],
        orchestrator_models=[
            ModelSpec(id="orch/free", endpoint="orchestrator", input_usd_per_1m=0.01, output_usd_per_1m=0.01, cache_read_usd_per_1m=0)
        ],
    )
    tasks = [_task("train-free", False), _task("train-search", True), _task("hold-free", False)]
    router = RouterConfig(
        holdout_task_ids=["hold-free"],
        confidence=ConfidenceConfig(refusal_substrings=["i don't know"]),
    )
    rows = [
        _row("train-free", "orchestrator", "orch/free", passed=False, cost=0.01, answer="I don't know"),
        _row("train-free", "agent", "agent/best", passed=True, cost=0.10, answer="22.5"),
        _row("train-search", "agent", "agent/best", passed=True, cost=0.10, answer="79"),
        _row("hold-free", "orchestrator", "orch/free", passed=False, cost=0.01, answer="I don't know"),
        _row("hold-free", "agent", "agent/best", passed=True, cost=0.10, answer="22.5"),
    ]
    text = evaluate_policies(tasks, catalog, router, rows, today=TODAY)
    assert "always_best arm: agent agent/best code_mode=off" in text
    assert "always_cheapest arm: orchestrator orch/free code_mode=off" in text

    def row(policy: str) -> list[str]:
        for line in text.splitlines():
            if line.startswith(f"| {policy} |"):
                return [part.strip() for part in line.strip("|").split("|")]
        raise AssertionError(policy)

    best = row("always_best")
    cheap = row("always_cheapest")
    cascade = row("cascade")
    classifier = row("classifier")
    assert best[3] == "1"
    assert float(best[4]) == pytest.approx(0.10)
    assert float(best[6]) == pytest.approx(10)
    assert cheap[3] == "0"
    assert float(cheap[4]) == pytest.approx(0.01)
    assert cascade[3] == "1"
    assert float(cascade[4]) == pytest.approx(0.11)
    assert float(cascade[6]) == pytest.approx(1 / 0.11)
    assert classifier[3] == "0"


def test_evaluate_with_no_runs_does_not_invent_metrics():
    catalog = ModelCatalog(
        agent_models=[
            ModelSpec(id="agent/best", endpoint="agent", input_usd_per_1m=1, output_usd_per_1m=1, cache_read_usd_per_1m=0)
        ],
        orchestrator_models=[
            ModelSpec(id="orch/free", endpoint="orchestrator", input_usd_per_1m=0, output_usd_per_1m=0, cache_read_usd_per_1m=0)
        ],
    )
    tasks = [_task("train-free", False), _task("hold-free", False)]
    router = RouterConfig(holdout_task_ids=["hold-free"])
    text = evaluate_policies(tasks, catalog, router, [], today=TODAY)
    assert "No recorded runs. Metrics are blank." in text
    assert "0.10" not in text
    assert "always_best arm: " in text


def test_unknown_holdout_id_raises():
    catalog = ModelCatalog(
        agent_models=[
            ModelSpec(id="a", endpoint="agent", input_usd_per_1m=1, output_usd_per_1m=1, cache_read_usd_per_1m=0)
        ],
        orchestrator_models=[
            ModelSpec(id="o", endpoint="orchestrator", input_usd_per_1m=0, output_usd_per_1m=0, cache_read_usd_per_1m=0)
        ],
    )
    with pytest.raises(ValueError, match="holdout"):
        evaluate_policies([_task("only", False)], catalog, RouterConfig(holdout_task_ids=["missing"]), [], today=TODAY)
