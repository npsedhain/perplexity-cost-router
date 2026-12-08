"""Cost-per-success tables and charts from results/runs.jsonl.

cost_per_success = total known cost / successes, for one endpoint × model × code_mode.
Blank means there were no successes, or every cost in the group was missing.
No numbers in this module are study results; they are computed from the file you pass.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from router.results import collapse_attempts

_MAIN_KEYS = ["endpoint", "model", "code_mode"]
_CATEGORY_KEYS = ["category", "endpoint", "model", "code_mode"]
_METRICS = [
    "runs",
    "successes",
    "success_rate",
    "total_cost_usd",
    "mean_cost_usd",
    "cost_per_success_usd",
    "unpriced_runs",
]

_DEFINITIONS = (
    "Attempts for the same cell are collapsed: cost is the sum, pass/fail is the latest row. "
    "total_cost_usd sums rows that recorded a cost. unpriced_runs had no cost. "
    "mean_cost_usd divides by priced runs. "
    "cost_per_success_usd = total_cost_usd / successes. "
    "A blank cost_per_success_usd means zero successes or no priced cost."
)


def write_analysis(
    rows: list[dict],
    *,
    analysis_dir: Path,
    charts_dir: Path,
    min_pass_rate: float = 0.9,
    task_views: list | None = None,
    missing_lines: list[str] | None = None,
) -> str:
    analysis_dir.mkdir(parents=True, exist_ok=True)
    charts_dir.mkdir(parents=True, exist_ok=True)
    cells = collapse_attempts(rows)
    frame = _frame(cells)
    main = _aggregate(frame, _MAIN_KEYS)
    by_category = _aggregate(frame, _CATEGORY_KEYS)
    csv_kwargs = {"index": False, "float_format": "%.6f", "na_rep": ""}
    main.to_csv(analysis_dir / "cost_per_success.csv", **csv_kwargs)
    by_category.to_csv(analysis_dir / "cost_per_success_by_category.csv", **csv_kwargs)
    charts: list[str] = []
    if not main.empty:
        if _bar(main, "cost_per_success_usd", charts_dir / "cost_per_success.png", "Cost per success (USD)", "USD"):
            charts.append("results/charts/cost_per_success.png")
        if _bar(main, "success_rate", charts_dir / "success_rate.png", "Success rate", "success rate"):
            charts.append("results/charts/success_rate.png")
        if _bar(main, "mean_cost_usd", charts_dir / "mean_cost.png", "Mean cost (USD)", "USD"):
            charts.append("results/charts/mean_cost.png")
    recorded = [float(row["cost_usd"]) for row in rows if row.get("cost_usd") is not None]
    body = _markdown(
        main,
        by_category,
        charts,
        n_cells=len(cells),
        n_attempts=len(rows),
        recorded_cost_usd=sum(recorded) if recorded else None,
    )
    (analysis_dir / "cost_per_success.md").write_text(body, encoding="utf-8")
    if rows:
        from router.study_report import write_study_report

        write_study_report(
            rows,
            analysis_dir=analysis_dir,
            charts_dir=charts_dir,
            min_pass_rate=min_pass_rate,
            task_views=task_views,
            missing_lines=missing_lines,
        )
    return body


def _frame(cells: list[dict]) -> pd.DataFrame:
    columns = ["endpoint", "model", "code_mode", "category", "passed", "cost_usd"]
    if not cells:
        return pd.DataFrame(columns=columns)
    frame = pd.DataFrame(cells)
    frame["code_mode"] = frame["code_mode"].map(lambda value: "on" if bool(value) else "off")
    frame["passed"] = frame["passed"].map(lambda value: bool(value) if value is not None else False)
    return frame


def _aggregate(frame: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    columns = keys + _METRICS
    if frame.empty:
        return pd.DataFrame(columns=columns)
    rows = []
    for key, group in frame.groupby(keys, dropna=False):
        if not isinstance(key, tuple):
            key = (key,)
        priced = group["cost_usd"].dropna()
        successes = int(group["passed"].sum())
        runs = int(len(group))
        unpriced = int(group["cost_usd"].isna().sum())
        total = float(priced.sum()) if len(priced) else None
        mean = float(priced.mean()) if len(priced) else None
        rate = successes / runs if runs else None
        per_success = (total / successes) if total is not None and successes else None
        row = dict(zip(keys, key))
        row.update(
            {
                "runs": runs,
                "successes": successes,
                "success_rate": rate,
                "total_cost_usd": total,
                "mean_cost_usd": mean,
                "cost_per_success_usd": per_success,
                "unpriced_runs": unpriced,
            }
        )
        rows.append(row)
    table = pd.DataFrame(rows, columns=columns)
    return table.sort_values(keys).reset_index(drop=True)


def _markdown(
    main: pd.DataFrame,
    by_category: pd.DataFrame,
    charts: list[str],
    *,
    n_cells: int,
    n_attempts: int,
    recorded_cost_usd: float | None,
) -> str:
    lines = [
        "# Cost per success",
        "",
        f"Cells: {n_cells}.",
        "",
        "## Endpoint × model × code mode",
        "",
        _md_table(main),
        "",
        "## By category",
        "",
        _md_table(by_category),
        "",
    ]
    if charts:
        lines.append("## Charts")
        lines.append("")
        for chart in charts:
            lines.append(f"- `{chart}`")
        lines.append("")
    else:
        lines.append("No charts. A chart is written when a column has at least one number.")
        lines.append("")
    lines.append(_coverage_note(n_attempts, n_cells, recorded_cost_usd))
    lines.append(_DEFINITIONS)
    lines.append("")
    return "\n".join(lines)


def _coverage_note(n_attempts: int, n_cells: int, recorded_cost_usd: float | None) -> str:
    if n_attempts == 0:
        return (
            "No runs are in this file yet, so the tables have headers only. "
            "This file is generated from the runs log."
        )
    cost = f"{recorded_cost_usd:.5f} USD" if recorded_cost_usd is not None else "unknown"
    return (
        f"Generated from the runs log: {n_attempts} attempt(s) covering {n_cells} cell(s). "
        f"Recorded cost on those attempts is {cost}."
    )


def _md_table(frame: pd.DataFrame) -> str:
    columns = list(frame.columns)
    header = "| " + " | ".join(columns) + " |"
    rule = "| " + " | ".join("---" for _ in columns) + " |"
    lines = [header, rule]
    for _, row in frame.iterrows():
        lines.append("| " + " | ".join(_fmt(column, row[column]) for column in columns) + " |")
    return "\n".join(lines)


def _fmt(column: str, value) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    if column == "success_rate":
        return f"{float(value):.4f}"
    if column.endswith("_usd"):
        return f"{float(value):.6f}"
    if column in {"runs", "successes", "unpriced_runs"}:
        return str(int(value))
    return str(value)


def _bar(frame: pd.DataFrame, column: str, path: Path, title: str, ylabel: str) -> bool:
    plot = frame.dropna(subset=[column])
    if plot.empty:
        return False
    labels = [
        f"{row.endpoint} / {row.model} / code {row.code_mode}"
        for row in plot.itertuples(index=False)
    ]
    fig, ax = plt.subplots(figsize=(10.0, max(3.0, 0.45 * len(plot) + 1.2)))
    positions = list(range(len(plot)))[::-1]
    ax.barh(positions, list(plot[column]), color="#3d5a80")
    ax.set_yticks(positions)
    ax.set_yticklabels(labels, fontsize=8)
    ax.set_xlabel(ylabel)
    ax.set_title(title)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return True
