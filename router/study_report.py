"""Tables and charts beyond the basic cost-per-success summary.

Trials are the latest row per task, arm, and repeat. Wilson intervals use
z = 1.96. A point is on the Pareto frontier when no other arm has both a
higher pass rate and a lower mean cost.
"""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from router.route import leave_one_task_out, latest_cells, views_from_rows


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float | None, float | None]:
    if n <= 0:
        return (None, None)
    proportion = successes / n
    z2 = z * z
    denom = 1 + z2 / n
    center = (proportion + z2 / (2 * n)) / denom
    margin = z * math.sqrt(proportion * (1 - proportion) / n + z2 / (4 * n * n)) / denom
    return (max(0.0, center - margin), min(1.0, center + margin))


def write_study_report(
    rows: list[dict],
    *,
    analysis_dir: Path,
    charts_dir: Path,
    min_pass_rate: float = 0.9,
    task_views: list | None = None,
    missing_lines: list[str] | None = None,
) -> str:
    """Write the study tables and charts. Returns markdown. Empty input writes headers only.

    ``task_views`` supplies prompt length. Rows do not store the prompt, so
    building views from the log alone leaves that column at 0.
    """

    analysis_dir.mkdir(parents=True, exist_ok=True)
    charts_dir.mkdir(parents=True, exist_ok=True)
    cells = latest_cells(rows)
    by_cat = _arm_category_table(cells)
    overall = _arm_table(cells)
    code_mode = _code_mode_table(cells)
    stability = _stability_table(cells)
    views = task_views if task_views is not None else views_from_rows(rows)
    validation = leave_one_task_out(views, rows, min_pass_rate=min_pass_rate)
    by_cat.to_csv(analysis_dir / "pass_rate_by_arm_category.csv", index=False)
    overall.to_csv(analysis_dir / "cost_per_success_by_arm.csv", index=False)
    code_mode.to_csv(analysis_dir / "code_mode_web.csv", index=False)
    stability.to_csv(analysis_dir / "repeat_stability.csv", index=False)
    charts: list[str] = []
    if not overall.empty:
        if _scatter(overall, charts_dir / "cost_vs_pass_rate.png"):
            charts.append("results/charts/cost_vs_pass_rate.png")
        if _router_chart(validation, charts_dir / "router_vs_arms.png"):
            charts.append("results/charts/router_vs_arms.png")
    coverage = _coverage_block(rows, cells, stability, validation, missing_lines or [])
    body = _markdown(
        by_cat,
        overall,
        code_mode,
        stability,
        validation,
        charts,
        n_cells=len(cells),
        coverage=coverage,
    )
    (analysis_dir / "study_report.md").write_text(body, encoding="utf-8")
    return body


def _arm_category_table(cells: list[dict]) -> pd.DataFrame:
    columns = [
        "category",
        "endpoint",
        "model",
        "code_mode",
        "trials",
        "successes",
        "pass_rate",
        "wilson_low",
        "wilson_high",
        "mean_cost_usd",
        "cost_per_success_usd",
    ]
    if not cells:
        return pd.DataFrame(columns=columns)
    frame = pd.DataFrame(cells)
    frame["code_mode"] = frame["code_mode"].map(lambda value: "on" if value else "off")
    rows = []
    for key, group in frame.groupby(["category", "endpoint", "model", "code_mode"], dropna=False):
        successes = int(group["passed"].map(lambda value: value is True).sum())
        trials = int(len(group))
        low, high = wilson_interval(successes, trials)
        costs = group["cost_usd"].dropna()
        total = float(costs.sum()) if len(costs) else None
        rows.append(
            {
                "category": key[0],
                "endpoint": key[1],
                "model": key[2],
                "code_mode": key[3],
                "trials": trials,
                "successes": successes,
                "pass_rate": successes / trials,
                "wilson_low": low,
                "wilson_high": high,
                "mean_cost_usd": float(costs.mean()) if len(costs) else None,
                "cost_per_success_usd": (total / successes) if total is not None and successes else None,
            }
        )
    return pd.DataFrame(rows, columns=columns).sort_values(["category", "endpoint", "model", "code_mode"])


def _arm_table(cells: list[dict]) -> pd.DataFrame:
    columns = [
        "endpoint",
        "model",
        "code_mode",
        "trials",
        "successes",
        "pass_rate",
        "wilson_low",
        "wilson_high",
        "mean_cost_usd",
        "total_cost_usd",
        "cost_per_success_usd",
        "pareto",
    ]
    if not cells:
        return pd.DataFrame(columns=columns)
    frame = pd.DataFrame(cells)
    frame["code_mode"] = frame["code_mode"].map(lambda value: "on" if value else "off")
    rows = []
    for key, group in frame.groupby(["endpoint", "model", "code_mode"], dropna=False):
        successes = int(group["passed"].map(lambda value: value is True).sum())
        trials = int(len(group))
        low, high = wilson_interval(successes, trials)
        costs = group["cost_usd"].dropna()
        total = float(costs.sum()) if len(costs) else None
        rows.append(
            {
                "endpoint": key[0],
                "model": key[1],
                "code_mode": key[2],
                "trials": trials,
                "successes": successes,
                "pass_rate": successes / trials if trials else None,
                "wilson_low": low,
                "wilson_high": high,
                "mean_cost_usd": float(costs.mean()) if len(costs) else None,
                "total_cost_usd": total,
                "cost_per_success_usd": (total / successes) if total is not None and successes else None,
            }
        )
    table = pd.DataFrame(rows)
    table["pareto"] = _pareto_mask(table)
    return table.sort_values(["endpoint", "model", "code_mode"])


def _pareto_mask(table: pd.DataFrame) -> list[bool]:
    flags = []
    records = table.to_dict(orient="records")
    for item in records:
        dominated = False
        for other in records:
            if other is item:
                continue
            if other["pass_rate"] is None or item["pass_rate"] is None:
                continue
            if other["mean_cost_usd"] is None or item["mean_cost_usd"] is None:
                continue
            better_or_equal = other["pass_rate"] >= item["pass_rate"] and other["mean_cost_usd"] <= item["mean_cost_usd"]
            strictly = other["pass_rate"] > item["pass_rate"] or other["mean_cost_usd"] < item["mean_cost_usd"]
            if better_or_equal and strictly:
                dominated = True
                break
        flags.append(not dominated)
    return flags


def _code_mode_table(cells: list[dict]) -> pd.DataFrame:
    columns = [
        "code_mode",
        "trials",
        "successes",
        "pass_rate",
        "mean_cost_usd",
        "mean_searches",
        "cost_per_success_usd",
    ]
    web = [
        cell
        for cell in cells
        if cell.get("category") == "web-lookup" and cell.get("endpoint") == "agent"
    ]
    if not web:
        return pd.DataFrame(columns=columns)
    rows = []
    for mode in (False, True):
        group = [cell for cell in web if bool(cell.get("code_mode")) is mode]
        if not group:
            continue
        successes = sum(1 for cell in group if cell.get("passed") is True)
        costs = [float(cell["cost_usd"]) for cell in group if cell.get("cost_usd") is not None]
        searches = [_searches(cell) for cell in group]
        total = sum(costs) if costs else None
        unpriced = len(costs) != len(group)
        rows.append(
            {
                "code_mode": "on" if mode else "off",
                "trials": len(group),
                "successes": successes,
                "pass_rate": successes / len(group),
                "mean_cost_usd": sum(costs) / len(costs) if costs else None,
                "mean_searches": sum(searches) / len(searches) if searches else None,
                "cost_per_success_usd": (total / successes) if successes and total is not None and not unpriced else None,
            }
        )
    return pd.DataFrame(rows, columns=columns)


def _searches(cell: dict) -> float:
    details = ((cell.get("tool_calls") or {}).get("tool_calls_details") or {})
    info = details.get("search_web") or {}
    try:
        return float(info.get("invocation") or 0)
    except (TypeError, ValueError):
        return 0.0


def _stability_table(cells: list[dict]) -> pd.DataFrame:
    columns = ["task", "endpoint", "model", "code_mode", "repeats", "pass_counts", "stable"]
    grouped: dict[tuple, list[dict]] = {}
    for cell in cells:
        key = (cell["task"], cell["endpoint"], cell["model"], bool(cell["code_mode"]))
        grouped.setdefault(key, []).append(cell)
    rows = []
    for key, group in grouped.items():
        repeats = sorted({int(cell["repeat"]) for cell in group})
        passes = sum(1 for cell in group if cell.get("passed") is True)
        stable = len(repeats) > 1 and (passes == 0 or passes == len(group))
        rows.append(
            {
                "task": key[0],
                "endpoint": key[1],
                "model": key[2],
                "code_mode": "on" if key[3] else "off",
                "repeats": len(repeats),
                "pass_counts": f"{passes}/{len(group)}",
                "stable": stable if len(repeats) > 1 else None,
            }
        )
    if not rows:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame(rows, columns=columns).sort_values(["task", "endpoint", "model", "code_mode"])


def _scatter(table: pd.DataFrame, path: Path) -> bool:
    plot = table.dropna(subset=["pass_rate", "mean_cost_usd"])
    if plot.empty:
        return False
    fig, ax = plt.subplots(figsize=(8, 5))
    frontier = plot[plot["pareto"] == True]  # noqa: E712 — pandas boolean column
    rest = plot[plot["pareto"] != True]  # noqa: E712
    ax.scatter(rest["mean_cost_usd"], rest["pass_rate"], color="#98c1d9", label="dominated")
    ax.scatter(frontier["mean_cost_usd"], frontier["pass_rate"], color="#ee6c4d", label="Pareto")
    for row in frontier.itertuples(index=False):
        ax.annotate(f"{row.model} {row.code_mode}", (row.mean_cost_usd, row.pass_rate), fontsize=7)
    ax.set_xlabel("Mean cost (USD)")
    ax.set_ylabel("Pass rate")
    ax.set_title("Cost vs pass rate")
    ax.legend()
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return True


def _router_chart(validation, path: Path) -> bool:
    scored = [score for score in validation.scores if score.cost_per_success is not None]
    if not scored:
        return False
    # Keep the router, the oracle, and fixed arms. Long labels are fine on a horizontal bar.
    labels = [score.name for score in scored]
    values = [score.cost_per_success for score in scored]
    fig, ax = plt.subplots(figsize=(10, max(3.0, 0.35 * len(scored) + 1)))
    positions = list(range(len(scored)))[::-1]
    ax.barh(positions, values, color="#3d5a80")
    ax.set_yticks(positions)
    ax.set_yticklabels(labels, fontsize=7)
    ax.set_xlabel("Cost per success (USD)")
    ax.set_title("Router vs fixed arms vs oracle")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return True


def _coverage_block(rows: list[dict], cells: list[dict], stability: pd.DataFrame, validation, missing_lines: list[str]) -> str:
    """Key-value block the README rewriter reads. Every count comes from the rows just written."""

    multi = stability.dropna(subset=["stable"]) if not stability.empty and "stable" in stability.columns else stability
    disagree = multi[multi["stable"] == False] if not multi.empty and "stable" in multi.columns else multi  # noqa: E712
    empty = [cell for cell in cells if _blank_answer(cell)]
    at_4096 = [cell for cell in empty if cell.get("output_tokens") == 4096]
    at_2048 = [cell for cell in empty if cell.get("output_tokens") == 2048]
    tasks = {cell["task"] for cell in cells}
    by_task: dict[str, list[dict]] = {}
    for cell in cells:
        by_task.setdefault(cell["task"], []).append(cell)
    all_pass = sum(1 for group in by_task.values() if group and all(cell.get("passed") is True for cell in group))
    calc = [decision for decision in validation.decisions if decision.category == "multi-step-calc"]
    calc_fallbacks = sum(1 for decision in calc if decision.fallback)
    errors = []
    for cell in sorted(cells, key=lambda item: (item["task"], item["model"], bool(item["code_mode"]), int(item["repeat"]))):
        if cell.get("error"):
            mode = "on" if cell.get("code_mode") else "off"
            errors.append(
                f"{cell['task']} | {cell['endpoint']} | {cell['model']} | code_mode={mode} | repeat={cell['repeat']} | {cell['error']}"
            )
    repeats = [int(row["repeat"]) for row in rows if row.get("repeat") is not None]
    spend = sum(float(row["cost_usd"]) for row in rows if row.get("cost_usd") is not None)
    lines = [
        "## Coverage",
        "",
        f"Attempts: {len(rows)}",
        f"Latest cells: {len(cells)}",
        f"Recorded spend USD: {spend:.5f}",
        f"Max repeat: {max(repeats) if repeats else 0}",
        f"Compared pairs: {0 if multi.empty else int(len(multi))}",
        f"Disagree pairs: {0 if disagree.empty else int(len(disagree))}",
        f"Disagree tasks: {0 if disagree.empty else int(disagree['task'].nunique())}",
        f"Tasks: {len(tasks)}",
        f"All-pass tasks: {all_pass}",
        f"Empty answers: {len(empty)}",
        f"Empty at 4096: {len(at_4096)}",
        f"Empty at 2048: {len(at_2048)}",
        f"Empty other: {len(empty) - len(at_4096) - len(at_2048)}",
        f"Grade v1 rows: {sum(1 for row in rows if row.get('grade_v1'))}",
        f"Calc decisions: {len(calc)}",
        f"Calc fallbacks: {calc_fallbacks}",
        "Missing cells:",
    ]
    lines.extend(f"- {line}" for line in missing_lines)
    lines.append("Error cells:")
    lines.extend(f"- {line}" for line in errors)
    lines.append("")
    return "\n".join(lines)


def _blank_answer(cell: dict) -> bool:
    answer = cell.get("raw_answer")
    return answer is None or str(answer).strip() == ""


def _markdown(by_cat, overall, code_mode, stability, validation, charts, *, n_cells: int, coverage: str = "") -> str:
    from router.route import render_validation

    multi = stability.dropna(subset=["stable"]) if not stability.empty and "stable" in stability.columns else stability
    stable_n = int(multi["stable"].sum()) if not multi.empty and "stable" in multi.columns else 0
    stable_d = int(len(multi)) if not multi.empty else 0
    lines = [
        "# Study report",
        "",
        f"Latest cell per task, arm, and repeat: {n_cells}.",
        f"Task-arm pairs with more than one repeat that agree on pass/fail: {stable_n} of {stable_d}.",
        "",
        "## Pass rate by arm and category",
        "",
        _pipe(by_cat),
        "",
        "## Cost per success by arm",
        "",
        _pipe(overall),
        "",
        "## Code Mode on web tasks",
        "",
        _pipe(code_mode),
        "",
        render_validation(validation),
        coverage,
    ]
    if charts:
        lines.append("## Charts")
        lines.append("")
        for chart in charts:
            lines.append(f"- `{chart}`")
        lines.append("")
    return "\n".join(lines)


def _pipe(frame: pd.DataFrame) -> str:
    if frame.empty:
        return "(no rows)"
    show = frame.copy()
    for column in show.columns:
        if column in {"pass_rate", "wilson_low", "wilson_high", "mean_searches"}:
            show[column] = show[column].map(lambda value: "" if pd.isna(value) else f"{float(value):.4f}")
        elif str(column).endswith("_usd"):
            show[column] = show[column].map(lambda value: "" if pd.isna(value) else f"{float(value):.6f}")
    columns = list(show.columns)
    lines = ["| " + " | ".join(columns) + " |", "| " + " | ".join("---" for _ in columns) + " |"]
    for _, row in show.iterrows():
        lines.append("| " + " | ".join(str(row[column]) for column in columns) + " |")
    return "\n".join(lines)
