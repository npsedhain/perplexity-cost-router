"""CLI. Run from the repo root: python -m router --help"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

import typer

from router.analyze import write_analysis
from router.config import load_models, load_study, repo_root, resolve_under
from router.grid import build_grid
from router.policy import evaluate_policies
from router.readme_report import rewrite_readme_file
from router.route import TaskView, leave_one_task_out, render_validation
from router.regrade import regrade_file
from router.results import latest_by_key, load_runs
from router.runner import execute
from router.tasks import load_gold, load_tasks

app = typer.Typer(add_completion=False, no_args_is_help=True)


@app.command("run")
def run_cmd(
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Print the planned grid and a planning cost estimate. Does not call the API and does not need a key.",
    ),
    max_spend_usd: float | None = typer.Option(
        None,
        "--max-spend-usd",
        help="Stop before recorded spend would exceed this many USD. Defaults to budget_cap_usd in config/study.yaml (25).",
    ),
    repeats: int | None = typer.Option(None, "--repeats", min=1),
    concurrency: int | None = typer.Option(None, "--concurrency", min=1),
    timeout_s: float | None = typer.Option(None, "--timeout", help="Per-request timeout in seconds."),
    max_retries: int | None = typer.Option(
        None,
        "--max-retries",
        min=0,
        help="Extra attempts after the first request, for timeouts and 408/429/5xx.",
    ),
    endpoint: str = typer.Option("all", "--endpoint", help="all, agent, or orchestrator."),
    tasks_dir: Path | None = typer.Option(None, "--tasks", help="Task directory. Defaults to tasks/pilot."),
    results: Path | None = typer.Option(None, "--results", help="JSONL path. Defaults to results/runs.jsonl."),
    retry_errors: bool = typer.Option(
        False,
        "--retry-errors",
        help="Re-run cells whose latest row has an error. Successful and graded rows are still skipped.",
    ),
) -> None:
    """Run the pilot grid, or print it with --dry-run."""

    root, study, catalog, tasks, gold = _bundle(tasks_dir)
    updates = {}
    if repeats is not None:
        updates["repeats"] = repeats
    if concurrency is not None:
        updates["concurrency"] = concurrency
    if timeout_s is not None:
        updates["timeout_s"] = timeout_s
    if max_retries is not None:
        updates["max_retries"] = max_retries
    if updates:
        study = study.model_copy(update=updates)
    results_path = results or resolve_under(root, study.results_path)
    cap = study.budget_cap_usd if max_spend_usd is None else max_spend_usd
    api_key = os.environ.get("PERPLEXITY_API_KEY", "").strip() or None
    if not dry_run and not api_key:
        typer.echo("PERPLEXITY_API_KEY is not set. Copy .env.example to .env. A dry-run does not need a key.", err=True)
        raise typer.Exit(code=1)
    report = execute(
        tasks=tasks,
        gold=gold,
        catalog=catalog,
        study=study,
        results_path=results_path,
        max_spend_usd=cap,
        repeats=study.repeats,
        endpoint=endpoint,
        dry_run=dry_run,
        retry_errors=retry_errors,
        today=datetime.now(timezone.utc).date(),
        api_key=api_key,
        concurrency=study.concurrency,
    )
    typer.echo(report)


@app.command("regrade")
def regrade_cmd(
    results: Path | None = typer.Option(None, "--results"),
) -> None:
    """Re-apply current graders to raw answers in the runs log. No API calls."""

    root, study, _catalog, tasks, gold = _bundle(None)
    results_path = results or resolve_under(root, study.results_path)
    typer.echo(regrade_file(results_path, tasks, gold))


@app.command("analyze")
def analyze_cmd(
    results: Path | None = typer.Option(None, "--results"),
    out_dir: Path | None = typer.Option(None, "--out", help="Directory for the CSV and Markdown tables."),
) -> None:
    """Write cost-per-success CSV, Markdown, and charts from the runs file."""

    root, study, catalog, tasks, _gold = _bundle(None)
    results_path = results or resolve_under(root, study.results_path)
    analysis_dir = out_dir or resolve_under(root, study.analysis_dir)
    charts_dir = resolve_under(root, study.charts_dir)
    rows = load_runs(results_path) if results_path.exists() else []
    if not rows:
        typer.echo(f"No runs in {results_path}. Writing an empty table.")
    views = [TaskView(task.id, task.category, task.needs_search, len(task.prompt)) for task in tasks]
    report = write_analysis(
        rows,
        analysis_dir=analysis_dir,
        charts_dir=charts_dir,
        min_pass_rate=study.router.min_pass_rate,
        task_views=views,
        missing_lines=_missing_lines(tasks, catalog, study, rows),
    )
    typer.echo(report)


@app.command("evaluate")
def evaluate_cmd(
    results: Path | None = typer.Option(None, "--results"),
    out: Path | None = typer.Option(None, "--out", help="Markdown path. Defaults to results/router_eval.md."),
) -> None:
    """Compare cascade and classifier policies with always-best and always-cheapest on held-out tasks."""

    root, study, catalog, tasks, _gold = _bundle(None)
    results_path = results or resolve_under(root, study.results_path)
    out_path = out or (resolve_under(root, study.analysis_dir) / "router_eval.md")
    rows = load_runs(results_path) if results_path.exists() else []
    report = evaluate_policies(
        tasks,
        catalog,
        study.router,
        rows,
        today=datetime.now(timezone.utc).date(),
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows = load_runs(results_path) if results_path.exists() else []
    views = [
        TaskView(task.id, task.category, task.needs_search, len(task.prompt))
        for task in tasks
    ]
    validation = leave_one_task_out(views, rows, min_pass_rate=study.router.min_pass_rate)
    report = report + "\n" + render_validation(validation)
    out_path.write_text(report, encoding="utf-8")
    typer.echo(report)


@app.command("route")
def route_cmd(
    results: Path | None = typer.Option(None, "--results"),
    min_pass_rate: float | None = typer.Option(None, "--min-pass-rate"),
) -> None:
    """Print the leave-one-task-out arm for each task. No API calls."""

    root, study, _catalog, tasks, _gold = _bundle(None)
    results_path = results or resolve_under(root, study.results_path)
    rows = load_runs(results_path) if results_path.exists() else []
    views = [TaskView(task.id, task.category, task.needs_search, len(task.prompt)) for task in tasks]
    threshold = study.router.min_pass_rate if min_pass_rate is None else min_pass_rate
    typer.echo(render_validation(leave_one_task_out(views, rows, min_pass_rate=threshold)))


@app.command("report")
def report_cmd(
    readme: Path | None = typer.Option(None, "--readme", help="README to rewrite. Defaults to README.md."),
    analysis_dir: Path | None = typer.Option(None, "--analysis", help="Directory with study_report.md and cost_per_success.md."),
) -> None:
    """Rewrite the README results section from the generated markdown. No API calls."""

    root, study, _catalog, _tasks, _gold = _bundle(None)
    directory = analysis_dir or resolve_under(root, study.analysis_dir)
    readme_path = readme or (root / "README.md")
    headline = rewrite_readme_file(
        readme_path,
        directory / "study_report.md",
        directory / "cost_per_success.md",
    )
    typer.echo(headline)


def _missing_lines(tasks, catalog, study, rows: list[dict]) -> list[str]:
    """Grid cells with no row, using the highest repeat already in the log."""

    if not rows:
        return []
    repeats = max(int(row["repeat"]) for row in rows)
    grid = build_grid(
        tasks,
        catalog,
        study,
        repeats=repeats,
        endpoint="all",
        today=datetime.now(timezone.utc).date(),
    )
    have = set(latest_by_key(rows))
    lines = []
    for cell in grid:
        if cell.key not in have:
            mode = "on" if cell.code_mode else "off"
            lines.append(
                f"{cell.task_id} | {cell.endpoint} | {cell.model} | code_mode={mode} | repeat={cell.repeat} | no row"
            )
    return sorted(lines)


def _bundle(tasks_dir: Path | None):
    root = repo_root()
    _load_local_env(root / ".env")
    study = load_study(root / "config" / "study.yaml")
    catalog = load_models(root / "config" / "models.yaml")
    task_path = tasks_dir or resolve_under(root, study.tasks_dir)
    gold_path = resolve_under(root, study.gold_path)
    tasks = load_tasks(task_path, gold_path)
    gold = load_gold(gold_path)
    return root, study, catalog, tasks, gold


def _load_local_env(path: Path) -> None:
    """Fill unset variables from .env. Does not override the process environment or log values."""

    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and value and not os.environ.get(key):
            os.environ[key] = value
