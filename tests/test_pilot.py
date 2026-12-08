from datetime import date

from router.config import load_models, load_study, repo_root, resolve_under
from router.grid import build_grid
from router.tasks import load_tasks


def test_suite_has_ten_tasks_in_each_category_and_keeps_the_pilot_ids():
    root = repo_root()
    study = load_study(root / "config" / "study.yaml")
    catalog = load_models(root / "config" / "models.yaml")
    tasks = load_tasks(resolve_under(root, study.tasks_dir), resolve_under(root, study.gold_path))
    assert len(tasks) == 40
    counts: dict[str, int] = {}
    for task in tasks:
        counts[task.category] = counts.get(task.category, 0) + 1
    assert counts == {
        "web-lookup": 10,
        "multi-step-calc": 10,
        "code-structured": 10,
        "no-search-reasoning": 10,
    }
    ids = {task.id for task in tasks}
    assert {"web-iso-france", "web-gold-atomic", "calc-weighted-mean", "code-line-total", "reason-divisible"} <= ids
    multi = [task for task in tasks if task.needs_search and (task.search_calls or 0) >= 3]
    assert len(multi) >= 6
    assert [model.id for model in catalog.agent_models] == [
        "perplexity/glm-5.3-flash",
        "google/gemini-3.8-flash",
        "perplexity/glm-5.3",
        "xai/grok-4.7",
    ]
    assert [model.id for model in catalog.orchestrator_models] == [
        "perplexity/glm-5.3-flash",
        "perplexity/deepseek-v4.1-flash",
    ]
    grid = build_grid(tasks, catalog, study, repeats=1, endpoint="all", today=date(2026, 12, 7))
    # 10 search × 4 agent × 2 code modes + 30 no-search × 4 agent + 30 no-search × 2 orchestrator
    assert len(grid) == 260
    assert study.planning_estimate.search_input_tokens_per_call == 14015
    assert all(cell.needs_search for cell in grid if cell.code_mode)
    assert all(not cell.needs_search and not cell.code_mode for cell in grid if cell.endpoint == "orchestrator")
    assert study.budget_cap_usd == 25
    assert study.usage_tier == 0
