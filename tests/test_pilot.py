from datetime import date

from router.config import load_models, load_study, repo_root, resolve_under
from router.grid import build_grid
from router.tasks import load_tasks


def test_pilot_grid_covers_the_four_categories_and_tier_0_models():
    root = repo_root()
    study = load_study(root / "config" / "study.yaml")
    catalog = load_models(root / "config" / "models.yaml")
    tasks = load_tasks(resolve_under(root, study.tasks_dir), resolve_under(root, study.gold_path))
    assert len(tasks) == 5
    assert sum(1 for task in tasks if not task.needs_search) >= 2
    assert {task.category for task in tasks} == {
        "web-lookup",
        "multi-step-calc",
        "code-structured",
        "no-search-reasoning",
    }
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
    # 2 search tasks × 4 agent models × 2 code modes
    # + 3 no-search tasks × 4 agent models
    # + 3 no-search tasks × 2 orchestrator models
    assert len(grid) == 34
    assert all(cell.needs_search for cell in grid if cell.code_mode)
    assert all(not cell.needs_search and not cell.code_mode for cell in grid if cell.endpoint == "orchestrator")
    assert study.budget_cap_usd == 25
    assert study.usage_tier == 0
