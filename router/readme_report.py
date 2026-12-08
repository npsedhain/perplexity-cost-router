"""Fill the README results section from the generated markdown.

The measured numbers live in ``results/study_report.md`` and
``results/cost_per_success.md``. This module only reads those files and
rewrites the marker block in the README. It does not read or write the runs
log and it does not call an API.
"""

from __future__ import annotations

from pathlib import Path

START = "<!-- RESULTS:START -->"
END = "<!-- RESULTS:END -->"

# The repeats-2-and-3 invocation passed --max-spend-usd 9.40. That flag is not
# a column in the log. Spend itself is read from the generated report.
_RUN_GUARD_USD = 9.40

_CHART_ORDER = [
    "results/charts/cost_vs_pass_rate.png",
    "results/charts/cost_per_success.png",
    "results/charts/success_rate.png",
    "results/charts/mean_cost.png",
    "results/charts/router_vs_arms.png",
]

_CHART_ALT = {
    "results/charts/cost_vs_pass_rate.png": "Cost versus pass rate. Pareto arms are marked.",
    "results/charts/cost_per_success.png": "Cost per success by arm.",
    "results/charts/success_rate.png": "Pass rate by arm.",
    "results/charts/mean_cost.png": "Mean cost by arm.",
    "results/charts/router_vs_arms.png": "Router versus fixed arms and the oracle, cost per success.",
}

_HEADLINE_POLICIES = [
    "router",
    "oracle",
    "agent google/gemini-3.8-flash code_mode=off",
    "agent perplexity/glm-5.3 code_mode=off",
    "agent perplexity/glm-5.3-flash code_mode=off",
    "orchestrator perplexity/deepseek-v4.1-flash code_mode=off",
]


def rewrite_readme_file(readme: Path, study_report: Path, cost_report: Path) -> str:
    """Replace the marker block. Returns the findings paragraph."""

    section, headline = render_results_section(study_report.read_text(encoding="utf-8"), cost_report.read_text(encoding="utf-8"))
    original = readme.read_text(encoding="utf-8")
    readme.write_text(rewrite_marked_section(original, section), encoding="utf-8")
    return headline


def rewrite_marked_section(text: str, section: str) -> str:
    if START not in text or END not in text:
        raise ValueError(f"README is missing {START} and {END} markers")
    pre, rest = text.split(START, 1)
    _, post = rest.split(END, 1)
    body = section.strip("\n")
    return f"{pre}{START}\n\n{body}\n\n{END}{post}"


def render_results_section(study_md: str, cost_md: str) -> tuple[str, str]:
    """Build the README block. The second item is the findings paragraph."""

    facts = _coverage(study_md)
    facts["min_pass_rate"] = _min_pass_rate(study_md)
    tables = _tables(study_md)
    scores = _by(tables, "policy", "policy")
    by_arm = _rows_with(tables, "pareto")
    by_category = _rows_with(tables, "category")
    code_mode = _rows_with(tables, "mean_searches")
    chosen = _rows_with(tables, "fallback")
    for name in _HEADLINE_POLICIES:
        if name not in scores:
            raise ValueError(f"study report has no leave-one-task-out row for {name}")
    headline = _headline(scores, chosen, facts)
    lines = [
        "### Findings",
        "",
        headline,
        "",
        _code_mode_paragraph(code_mode, by_category),
        "",
        _stability_paragraph(facts),
        "",
        _policy_table(scores),
        "",
        "The full tables, including Wilson intervals, are in `results/study_report.md` and `results/cost_per_success.md`.",
        "",
    ]
    charts = _charts(study_md, cost_md)
    for chart in charts:
        lines.append(f"![{_CHART_ALT.get(chart, chart)}]({chart})")
        lines.append("")
    lines.append("### Limitations")
    lines.append("")
    lines.extend(_limitations(facts, by_arm, code_mode))
    return "\n".join(lines).rstrip() + "\n", headline


def _headline(scores: dict[str, dict[str, str]], chosen: list[dict[str, str]], facts: dict) -> str:
    router = scores["router"]
    oracle = scores["oracle"]
    gemini = scores["agent google/gemini-3.8-flash code_mode=off"]
    glm = scores["agent perplexity/glm-5.3 code_mode=off"]
    flash = scores["agent perplexity/glm-5.3-flash code_mode=off"]
    deepseek = scores["orchestrator perplexity/deepseek-v4.1-flash code_mode=off"]
    calc = [row for row in chosen if row.get("category") == "multi-step-calc"]
    fallbacks = sum(1 for row in calc if row.get("fallback") == "true")
    threshold = facts.get("min_pass_rate", "0.90")
    router_cps = float(router["cost_per_success_usd"])
    flash_cps = float(flash["cost_per_success_usd"])
    if router_cps < flash_cps:
        cost_clause = (
            f"That is slightly below the cheapest paid arm, {_arm(flash['policy'])} "
            f"at {_money(flash['cost_per_success_usd'])} per success."
        )
    else:
        cost_clause = (
            f"That is slightly above the cheapest paid arm, {_arm(flash['policy'])} "
            f"at {_money(flash['cost_per_success_usd'])} per success."
        )
    lower = [
        f"{_model(row['policy'])} ({_rate(row)})"
        for row in (gemini, glm)
        if float(router["pass_rate"]) < float(row["pass_rate"])
    ]
    pass_clause = (
        f"The router's pass rate is lower than {' and '.join(lower)}."
        if lower
        else "The router's pass rate is at least as high as gemini-3.8-flash and glm-5.3 with Code Mode off."
    )
    savings = _savings_clause(chosen)
    return (
        f"Leave-one-task-out routing passes {_count(router)} ({_rate(router)}) at "
        f"{_money(router['cost_per_success_usd'])} per success. "
        f"The oracle, the cheapest passing arm on each trial, passes {_count(oracle)} at "
        f"{_money(oracle['cost_per_success_usd'])}. "
        f"{_arm(gemini['policy'])} passes {_count(gemini)} at {_money(gemini['cost_per_success_usd'])}. "
        f"{_arm(glm['policy'])} passes {_count(glm)} at {_money(glm['cost_per_success_usd'])}. "
        f"{_arm(flash['policy'])} passes {_count(flash)} at {_money(flash['cost_per_success_usd'])}. "
        f"{_arm(deepseek['policy'])} passes {_count(deepseek)} at {_money(deepseek['cost_per_success_usd'])}. "
        f"{cost_clause} {pass_clause} {savings} "
        f"On {fallbacks} of {len(calc)} calc tasks the other tasks in the category leave no arm at or above "
        f"the {threshold} pass-rate bar, so those choices are fallbacks."
    )


def _savings_clause(chosen: list[dict[str, str]]) -> str:
    web = [row for row in chosen if row.get("category") == "web-lookup"]
    reasoning = [row for row in chosen if row.get("category") == "no-search-reasoning"]
    web_flash = bool(web) and all(
        "glm-5.3-flash" in row.get("arm", "") and "code_mode=off" in row.get("arm", "") and row.get("arm", "").startswith("agent")
        for row in web
    )
    reasoning_free = bool(reasoning) and all(row.get("arm", "").startswith("orchestrator") for row in reasoning)
    if web_flash and reasoning_free:
        return (
            "Most of the savings versus gemini-3.8-flash and glm-5.3 come from routing no-search reasoning "
            "to the free Orchestrator models and web lookup to glm-5.3-flash with Code Mode off."
        )
    return "The chosen arm for each held-out task is in the table below and in `results/study_report.md`."


def _code_mode_paragraph(code_mode: list[dict[str, str]], by_category: list[dict[str, str]]) -> str:
    off = _mode_row(code_mode, "off")
    on = _mode_row(code_mode, "on")
    lowered: list[str] = []
    raised: list[str] = []
    for model in (
        "perplexity/glm-5.3",
        "xai/grok-4.7",
        "google/gemini-3.8-flash",
        "perplexity/glm-5.3-flash",
    ):
        before = _web(by_category, model, "off")
        after = _web(by_category, model, "on")
        phrase = f"{_model(model)} ({_money(before['cost_per_success_usd'])} to {_money(after['cost_per_success_usd'])})"
        if float(after["cost_per_success_usd"]) < float(before["cost_per_success_usd"]):
            lowered.append(phrase)
        else:
            raised.append(phrase)
    flash_on = _web(by_category, "perplexity/glm-5.3-flash", "on")
    sentences = [
        f"On web tasks, Code Mode on costs {_money(on['cost_per_success_usd'])} per success "
        f"({_count(on)} passed) and Code Mode off costs {_money(off['cost_per_success_usd'])} "
        f"({_count(off)} passed). Mean searches per answer are {float(on['mean_searches']):.2f} with Code Mode on "
        f"and {float(off['mean_searches']):.2f} with it off."
    ]
    if lowered:
        sentences.append(f"Code Mode lowers cost per success for {_join(lowered)}.")
    if raised:
        sentences.append(f"It raises cost per success for {_join(raised)}.")
    sentences.append(f"glm-5.3-flash with Code Mode on passes {_count(flash_on)}.")
    return " ".join(sentences)


def _stability_paragraph(facts: dict) -> str:
    spend = float(facts["Recorded spend USD"])
    other = int(facts["Empty other"])
    other_clause = f"The other {other} did not stop on either cap. " if other else ""
    sentence = (
        f"Across repeats, {facts['Disagree pairs']} of {facts['Compared pairs']} task-arm pairs disagree on pass/fail, "
        f"covering {facts['Disagree tasks']} of {facts['Tasks']} tasks. "
        f"{facts['Empty answers']} latest cells have an empty answer. "
        f"{facts['Empty at 4096']} of them stopped at the 4096 output-token cap, and "
        f"{facts['Empty at 2048']} stopped at the earlier 2048 cap. "
        f"{other_clause}"
        f"Recorded spend is ${spend:.5f}."
    )
    if spend > _RUN_GUARD_USD:
        sentence += (
            f" Repeats 2 and 3 were run with a ${_RUN_GUARD_USD:.2f} guard, and one call that had already "
            "been reserved finished above that cap."
        )
    return sentence


def _policy_table(scores: dict[str, dict[str, str]]) -> str:
    lines = [
        "| Policy | Trials | Successes | Pass rate | Cost per success (USD) |",
        "| --- | --- | --- | --- | --- |",
    ]
    labels = {
        "router": "Router (leave-one-task-out)",
        "oracle": "Oracle (cheapest passing arm per trial)",
        "agent google/gemini-3.8-flash code_mode=off": "Agent gemini-3.8-flash, Code Mode off",
        "agent perplexity/glm-5.3 code_mode=off": "Agent glm-5.3, Code Mode off",
        "agent perplexity/glm-5.3-flash code_mode=off": "Agent glm-5.3-flash, Code Mode off",
        "orchestrator perplexity/deepseek-v4.1-flash code_mode=off": "Orchestrator deepseek-v4.1-flash (no-search only)",
    }
    for name in _HEADLINE_POLICIES:
        row = scores[name]
        lines.append(
            f"| {labels[name]} | {row['trials']} | {row['successes']} | {_rate(row)} | {_money(row['cost_per_success_usd'])} |"
        )
    return "\n".join(lines)


def _limitations(facts: dict, by_arm: list[dict[str, str]], code_mode: list[dict[str, str]]) -> list[str]:
    missing = facts["missing"]
    errors = facts["errors"]
    bullets = [
        f"- {len(missing) + len(errors)} cells are missing or errored.",
    ]
    for line in missing:
        bullets.append(f"  - {_cell_phrase(line)}")
    for line in errors:
        bullets.append(f"  - {_cell_phrase(line)}")
    if missing:
        bullets.append(
            "- The cells with no row were still unrun when the "
            f"${_RUN_GUARD_USD:.2f} guard stopped the run."
        )
    gemini = next((row for row in by_arm if row.get("model") == "google/gemini-3.8-flash" and row.get("code_mode") == "off"), None)
    if gemini and gemini.get("wilson_low") and gemini.get("wilson_high"):
        interval = (
            f" For example, Agent gemini-3.8-flash with Code Mode off has a Wilson 95% interval of "
            f"{float(gemini['wilson_low']):.4f}–{float(gemini['wilson_high']):.4f} on {gemini['trials']} trials."
        )
    else:
        interval = ""
    off = _mode_row(code_mode, "off")
    on = _mode_row(code_mode, "on")
    bullets.extend(
        [
            f"- {facts['Tasks']} tasks and {facts['Max repeat']} repeats. Category rows are a few dozen trials, so the intervals stay wide.{interval}",
            "- One provider, and only usage tier 0 models.",
            "- Orchestrator responses have token counts and no cost field, so those rows are estimated from the published rates. "
            "perplexity/glm-5.3-flash and perplexity/deepseek-v4.1-flash are $0 per million tokens on that endpoint through 2026-12-15, "
            "and the log counts them as $0. That promotion is not the Agent API price.",
            f"- Graders were corrected after repeat 1. {facts['Grade v1 rows']} rows keep the previous verdict in `grade_v1`. "
            "Regrade applied the current graders to saved answers and did not call the API.",
            f"- {facts['All-pass tasks']} of {facts['Tasks']} tasks pass on every latest cell, so they do not separate the arms.",
            "- The planner scaled a one-search pilot median by each task's `search_calls`. "
            f"On this log, web answers average {float(off['mean_searches']):.2f} searches with Code Mode off and "
            f"{float(on['mean_searches']):.2f} with Code Mode on.",
            "- A cell that misses its deadline is written as an error and the run moves on. The abandoned request can still be billed.",
        ]
    )
    return bullets


def _coverage(study_md: str) -> dict:
    start = study_md.find("## Coverage")
    if start < 0:
        raise ValueError("study report has no Coverage section")
    block = study_md[start:].split("\n## ", 1)[0]
    facts: dict = {"missing": [], "errors": []}
    mode = None
    for raw in block.splitlines():
        line = raw.strip()
        if line in {"## Coverage", ""}:
            continue
        if line == "Missing cells:":
            mode = "missing"
            continue
        if line == "Error cells:":
            mode = "error"
            continue
        if line.startswith("- ") and mode in {"missing", "error"}:
            key = "missing" if mode == "missing" else "errors"
            facts[key].append(line[2:].strip())
            continue
        if ": " in line:
            key, value = line.split(": ", 1)
            facts[key] = value.strip()
            mode = None
    required = [
        "Recorded spend USD",
        "Disagree pairs",
        "Compared pairs",
        "Disagree tasks",
        "Tasks",
        "Empty answers",
        "Empty at 4096",
        "Empty at 2048",
        "Empty other",
        "Max repeat",
        "All-pass tasks",
        "Grade v1 rows",
    ]
    missing_keys = [key for key in required if key not in facts]
    if missing_keys:
        raise ValueError(f"Coverage section is missing {', '.join(missing_keys)}")
    return facts


def _tables(md: str) -> list[list[dict[str, str]]]:
    lines = md.splitlines()
    tables: list[list[dict[str, str]]] = []
    index = 0
    while index < len(lines):
        if lines[index].startswith("| ") and index + 1 < len(lines) and lines[index + 1].startswith("| ---"):
            headers = [cell.strip() for cell in lines[index].strip().strip("|").split("|")]
            index += 2
            rows: list[dict[str, str]] = []
            while index < len(lines) and lines[index].startswith("|"):
                values = [cell.strip() for cell in lines[index].strip().strip("|").split("|")]
                rows.append(dict(zip(headers, values)))
                index += 1
            tables.append(rows)
        else:
            index += 1
    return tables


def _rows_with(tables: list[list[dict[str, str]]], column: str) -> list[dict[str, str]]:
    matches = [table for table in tables if table and column in table[0]]
    if not matches:
        raise ValueError(f"study report has no table with column {column}")
    return matches[0]


def _by(tables: list[list[dict[str, str]]], column: str, key: str) -> dict[str, dict[str, str]]:
    return {row[key]: row for row in _rows_with(tables, column)}


def _charts(*documents: str) -> list[str]:
    found: list[str] = []
    for document in documents:
        for line in document.splitlines():
            stripped = line.strip()
            if stripped.startswith("- `results/charts/") and stripped.endswith("`"):
                path = stripped[3:-1]
                if path not in found:
                    found.append(path)
    ordered = [path for path in _CHART_ORDER if path in found]
    ordered.extend(path for path in found if path not in ordered)
    return ordered


def _mode_row(rows: list[dict[str, str]], mode: str) -> dict[str, str]:
    for row in rows:
        if row.get("code_mode") == mode:
            return row
    raise ValueError(f"no Code Mode {mode} row")


def _web(rows: list[dict[str, str]], model: str, mode: str) -> dict[str, str]:
    for row in rows:
        if row.get("category") == "web-lookup" and row.get("model") == model and row.get("code_mode") == mode:
            return row
    raise ValueError(f"no web row for {model} code_mode={mode}")


def _arm(policy: str) -> str:
    endpoint, model, mode = _split_policy(policy)
    where = "Orchestrator" if endpoint == "orchestrator" else "Agent"
    return f"{where} {_model(model)} with Code Mode {mode}"


def _split_policy(policy: str) -> tuple[str, str, str]:
    endpoint, model, flag = policy.split()
    return endpoint, model, flag.split("=", 1)[-1]


def _model(name: str) -> str:
    if " " in name:
        _endpoint, model, _mode = _split_policy(name)
        name = model
    return name.split("/", 1)[-1]


def _money(text: str) -> str:
    if text.strip() in {"", "0", "0.0", "0.000000"}:
        return "$0"
    return f"${float(text):.6f}"


def _rate(row: dict[str, str]) -> str:
    return f"{float(row['pass_rate']):.4f}"


def _count(row: dict[str, str]) -> str:
    return f"{row['successes']} of {row['trials']}"


def _min_pass_rate(study_md: str) -> str:
    for line in study_md.splitlines():
        if line.startswith("Minimum pass rate:"):
            return f"{float(line.split(':', 1)[1].strip().rstrip('.')):.2f}"
    return "0.90"


def _join(items: list[str]) -> str:
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " and " + items[-1]


def _cell_phrase(line: str) -> str:
    task, endpoint, model, mode, repeat, reason = [part.strip() for part in line.split("|")]
    code = "on" if mode.endswith("on") else "off"
    return (
        f"{task}, {endpoint} {_model(model)}, Code Mode {code}, "
        f"repeat {repeat.split('=', 1)[-1]}: {reason}"
    )
