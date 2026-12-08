"""Run the grid, or print it.

Dry-run does not read PERPLEXITY_API_KEY and does not open a socket.
A real run appends one JSON line per attempt and skips keys already in the file.
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timezone
from pathlib import Path

import httpx

from router.budget import BudgetGuard, ObservedCosts, Reserve, reservation_usd
from router.client import PerplexityClient
from router.config import ModelCatalog, StudyConfig
from router.graders import grade
from router.grid import Cell, build_grid
from router.parsing import (
    error_from_body,
    extract_agent_answer,
    extract_orchestrator_answer,
    extract_tool_calls,
    interpret_cost,
    token_triple,
)
from router.pricing import collect_rate_notes
from router.requests import AGENT_URL, ORCHESTRATOR_URL, build_agent_body, build_orchestrator_body
from router.results import RunRecord, append_run, latest_by_key, load_runs, should_skip, total_recorded_spend
from router.tasks import Task
from router.tracing import Tracer

_print_lock = threading.Lock()


def format_dry_run(
    cells: list[Cell],
    *,
    max_spend_usd: float,
    already_spent: float,
    skipped: set[tuple],
    notes: list[str],
    assumptions_line: str,
) -> str:
    lines = [
        "Planning estimate, not a measurement.",
        assumptions_line,
        "The live guard reserves each in-flight estimate, then replaces it with the response cost.",
        "Actual spend can land above or below this table.",
    ]
    for note in notes:
        lines.append(f"warning: {note}")
    lines.append(f"max_spend_usd={max_spend_usd:.6f} already_recorded_usd={already_spent:.6f}")
    lines.append(
        f"{'task':<22} {'endpoint':<13} {'model':<32} {'code':<5} {'rep':>3} {'est_usd':>10}  plan"
    )
    cursor = already_spent
    planned = skipped_n = blocked = 0
    estimate_sum = 0.0
    for cell in cells:
        code = "on" if cell.code_mode else "off"
        if cell.key in skipped:
            plan = "skip-existing"
            skipped_n += 1
        elif cursor + cell.estimate_usd > max_spend_usd + 1e-6:
            plan = "over-budget"
            blocked += 1
        else:
            plan = "run"
            planned += 1
            cursor += cell.estimate_usd
            estimate_sum += cell.estimate_usd
        lines.append(
            f"{cell.task_id:<22} {cell.endpoint:<13} {cell.model:<32} {code:<5} "
            f"{cell.repeat:>3} {cell.estimate_usd:>10.6f}  {plan}"
        )
    lines.append(
        f"cells={len(cells)} planned_to_run={planned} skipped_existing={skipped_n} "
        f"blocked_by_budget={blocked} estimated_spend_if_run_usd={estimate_sum:.6f}"
    )
    return "\n".join(lines)


def execute(
    *,
    tasks: list[Task],
    gold: dict,
    catalog: ModelCatalog,
    study: StudyConfig,
    results_path: Path,
    max_spend_usd: float,
    repeats: int,
    endpoint: str,
    dry_run: bool,
    retry_errors: bool,
    today: date | None = None,
    api_key: str | None = None,
    http: httpx.Client | None = None,
    sleep=None,
    concurrency: int | None = None,
) -> str:
    today = today or datetime.now(timezone.utc).date()
    cells = build_grid(tasks, catalog, study, repeats=repeats, endpoint=endpoint, today=today)
    existing = load_runs(results_path)
    latest = latest_by_key(existing)
    skipped = {key for key, row in latest.items() if should_skip(row, retry_errors=retry_errors)}
    already = total_recorded_spend(existing)
    notes = collect_rate_notes(catalog.agent_models + catalog.orchestrator_models, today)
    assumptions = study.planning_estimate
    assumptions_line = (
        "Assumptions from config/study.yaml planning_estimate, calibrated from the pilot log: "
        f"no_search_input_tokens={assumptions.no_search_input_tokens} "
        f"no_search_output_tokens={assumptions.no_search_output_tokens} "
        f"search_input_tokens_per_call={assumptions.search_input_tokens_per_call} "
        f"search_output_tokens={assumptions.search_output_tokens} "
        f"web_search_usd_per_call={assumptions.web_search_usd_per_call:.4f}. "
        "Each search task multiplies the per-call input and the tool fee by its search_calls. "
        "Code mode uses that same count. Rates come from config/models.yaml. "
        "This table is the planning estimate. The live guard instead reserves the mean "
        "observed cost of the same endpoint, model, code mode, and needs_search flag when "
        "any such row is already in the log."
    )
    if dry_run:
        return format_dry_run(
            cells,
            max_spend_usd=max_spend_usd,
            already_spent=already,
            skipped=skipped,
            notes=notes,
            assumptions_line=assumptions_line,
        )

    if not api_key:
        raise RuntimeError("PERPLEXITY_API_KEY is not set. A dry-run does not need a key.")

    pending = [cell for cell in cells if cell.key not in skipped]
    guard = BudgetGuard(max_spend_usd, already_spent=already)
    observed = ObservedCosts(existing)
    tasks_by_id = {task.id: task for task in tasks}
    workers = concurrency or study.concurrency
    owns_http = http is None
    client_http = http or httpx.Client(timeout=httpx.Timeout(study.timeout_s))
    sleeper = sleep or time.sleep
    tracer = Tracer()
    started = errors = blocked = 0
    try:
        api = PerplexityClient(
            api_key,
            max_retries=study.max_retries,
            backoff_s=study.retry_backoff_s,
            http=client_http,
            sleep=sleeper,
        )
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [
                pool.submit(
                    _run_cell,
                    cell,
                    api=api,
                    guard=guard,
                    task=tasks_by_id[cell.task_id],
                    gold=gold[tasks_by_id[cell.task_id].grader.snapshot],
                    catalog=catalog,
                    study=study,
                    results_path=results_path,
                    today=today,
                    tracer=tracer,
                    observed=observed,
                    deadline_s=_cell_deadline_s(study),
                )
                for cell in pending
            ]
            for future in as_completed(futures):
                status = future.result()
                if status == "ok":
                    started += 1
                elif status == "error":
                    started += 1
                    errors += 1
                else:
                    blocked += 1
        tracer.flush(timeout_s=10)
    finally:
        if owns_http:
            _close_client(client_http, timeout_s=5)

    lines = [
        f"started={started} errors={errors} blocked={blocked} skipped_existing={len(cells) - len(pending)}",
        f"recorded_spend_usd={guard.spent:.6f} max_spend_usd={max_spend_usd:.6f}",
    ]
    if guard.stop_reason and blocked:
        lines.append(f"budget: {guard.stop_reason}")
    if tracer.disabled_reason:
        lines.append(f"tracing: off ({tracer.disabled_reason})")
    else:
        lines.append("tracing: langfuse")
    for note in notes:
        lines.append(f"warning: {note}")
    return "\n".join(lines)


def _run_cell(
    cell: Cell,
    *,
    api: PerplexityClient,
    guard: BudgetGuard,
    task: Task,
    gold: dict,
    catalog: ModelCatalog,
    study: StudyConfig,
    results_path: Path,
    today: date,
    tracer: Tracer,
    observed: ObservedCosts,
    deadline_s: float,
) -> str:
    deadline = time.monotonic() + deadline_s
    reservation = reservation_usd(
        observed,
        endpoint=cell.endpoint,
        model=cell.model,
        code_mode=cell.code_mode,
        needs_search=cell.needs_search,
        config_estimate=cell.estimate_usd,
    )
    outcome = guard.reserve(reservation, max(0.0, deadline - time.monotonic()))
    if outcome is Reserve.STOPPED:
        _log(f"blocked {cell.task_id} {cell.endpoint} {cell.model} code_mode={_on(cell)} repeat={cell.repeat}")
        return "blocked"
    if outcome is Reserve.TIMED_OUT:
        _log(f"wait-timeout {cell.task_id} {cell.endpoint} {cell.model} code_mode={_on(cell)} repeat={cell.repeat}")
        return "blocked"
    actual: float | None = None
    try:
        record = _call_and_grade(
            cell,
            api=api,
            task=task,
            gold=gold,
            catalog=catalog,
            study=study,
            today=today,
            tracer=tracer,
            deadline=deadline,
        )
        actual = record.cost_usd
        observed.add(cell.endpoint, cell.model, cell.code_mode, cell.needs_search, actual)
        append_run(results_path, record)
        flag = "error" if record.error else ("pass" if record.passed else "fail")
        cost = "unknown" if record.cost_usd is None else f"{record.cost_usd:.6f}"
        _log(
            f"{flag} {cell.task_id} {cell.endpoint} {cell.model} code_mode={_on(cell)} "
            f"repeat={cell.repeat} cost_usd={cost} source={record.cost_source or '-'}"
        )
        return "error" if record.error else "ok"
    except Exception as exc:  # noqa: BLE001 — one cell must not kill the grid
        append_run(
            results_path,
            RunRecord(
                task=cell.task_id,
                category=cell.category,
                needs_search=cell.needs_search,
                model=cell.model,
                endpoint=cell.endpoint,  # type: ignore[arg-type]
                code_mode=cell.code_mode,
                repeat=cell.repeat,
                passed=False,
                error=f"{exc.__class__.__name__}: {exc}",
                estimate_usd=cell.estimate_usd,
                started_at=_now(),
            ),
        )
        _log(f"error {cell.task_id} {cell.endpoint} {cell.model}: {exc.__class__.__name__}")
        return "error"
    finally:
        guard.reconcile(reservation, actual)


def _cell_deadline_s(study: StudyConfig) -> float:
    """Wall-clock budget for one cell, including every attempt and the gaps between them.

    httpx's timeout resets whenever a socket makes progress, so it is not a
    deadline. This is. ``cell_deadline_s`` overrides the formula in tests.
    """

    if study.cell_deadline_s is not None:
        return study.cell_deadline_s
    attempts = study.max_retries + 1
    gaps = max(attempts - 1, 0)
    # Client caps a gap at 60s of Retry-After or backoff, plus 1s of jitter.
    return study.timeout_s * attempts + 61.0 * gaps


def _close_client(client: httpx.Client, timeout_s: float) -> None:
    """Don't let pool shutdown wait on a request thread we already abandoned."""

    thread = threading.Thread(target=client.close, name="http-close", daemon=True)
    thread.start()
    thread.join(timeout_s)


def _call_and_grade(
    cell: Cell,
    *,
    api: PerplexityClient,
    task: Task,
    gold: dict,
    catalog: ModelCatalog,
    study: StudyConfig,
    today: date,
    tracer: Tracer,
    deadline: float,
) -> RunRecord:
    model = catalog.get(cell.endpoint, cell.model)
    if cell.endpoint == "agent":
        body = build_agent_body(
            task,
            cell.model,
            code_mode=cell.code_mode,
            max_output_tokens=study.max_output_tokens,
            max_steps_direct=study.max_steps_direct,
            max_steps_code_mode=study.max_steps_code_mode,
            max_steps_no_tools=study.max_steps_no_tools,
        )
        url = AGENT_URL
    else:
        body = build_orchestrator_body(task, cell.model, max_tokens=study.max_output_tokens)
        url = ORCHESTRATOR_URL
    # The HTTP call is outside the tracing span on purpose: a tracing failure
    # must not retry a request that may already have been billed.
    result = api.post_json(url, body, deadline=deadline)
    record = _to_record(cell, result=result, task=task, gold=gold, model=model, study=study, today=today)
    _trace(tracer, cell, record)
    return record


def _to_record(cell, *, result, task: Task, gold: dict, model, study: StudyConfig, today: date) -> RunRecord:
    body = result.body or {}
    if cell.endpoint == "agent":
        answer = extract_agent_answer(body) if result.body else ""
    else:
        answer = extract_orchestrator_answer(body) if result.body else ""
    err = result.error
    if result.body and not err:
        err = error_from_body(result.body, result.status_code if not result.ok else None)
        if result.ok and result.body.get("status") == "failed":
            err = error_from_body(result.body, None)
    cost, source, currency = (None, None, None)
    if result.body:
        cost, source, currency = interpret_cost(
            result.body,
            endpoint=cell.endpoint,
            model=model,
            today=today,
            web_search_usd_per_call=study.planning_estimate.web_search_usd_per_call,
        )
    input_tokens, output_tokens, total_tokens = token_triple(body, cell.endpoint) if result.body else (None, None, None)
    retries = list(result.retries or [])
    retry_costs = [float(item["cost_usd"]) for item in retries if item.get("cost_usd") is not None]
    if retry_costs:
        cost = (0.0 if cost is None else float(cost)) + sum(retry_costs)
        source = f"{source}+failed_attempts" if source else "failed_attempts"
    if err:
        passed = False
        grader_name = None
        detail = err
        if answer:
            graded = grade(task.grader, answer, gold)
            grader_name = graded.grader
            detail = f"{err}; grader: {graded.detail}"
    else:
        graded = grade(task.grader, answer, gold)
        passed = graded.passed
        grader_name = graded.grader
        detail = graded.detail
    status = None
    response_id = None
    if result.body:
        response_id = result.body.get("id") if isinstance(result.body.get("id"), str) else None
        if cell.endpoint == "agent":
            status = result.body.get("status") if isinstance(result.body.get("status"), str) else None
        else:
            choices = result.body.get("choices") or []
            if choices and isinstance(choices[0], dict):
                finish = choices[0].get("finish_reason")
                status = finish if isinstance(finish, str) else None
    return RunRecord(
        task=cell.task_id,
        category=cell.category,
        needs_search=cell.needs_search,
        model=cell.model,
        endpoint=cell.endpoint,
        code_mode=cell.code_mode,
        repeat=cell.repeat,
        raw_answer=answer or None,
        passed=passed,
        grader=grader_name,
        grade_detail=detail,
        cost_usd=cost,
        cost_source=source,
        currency=currency,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
        latency_ms=result.latency_ms,
        tool_calls=extract_tool_calls(body) if result.body else None,
        error=err,
        response_id=response_id,
        response_status=status,
        http_status=result.status_code,
        attempts=result.attempts,
        retries=retries,
        estimate_usd=cell.estimate_usd,
        started_at=_now(),
        schema_version=2,
    )


def _trace(tracer: Tracer, cell: Cell, record: RunRecord) -> None:
    try:
        with tracer.span(
            "perplexity-run",
            metadata={
                "task": cell.task_id,
                "model": cell.model,
                "endpoint": cell.endpoint,
                "code_mode": cell.code_mode,
            },
        ) as span:
            span.update(
                output={
                    "passed": record.passed,
                    "cost_usd": record.cost_usd,
                    "cost_source": record.cost_source,
                    "error": record.error,
                }
            )
    except Exception:
        # Tracing is optional. Swallow so a collector outage cannot duplicate a billed call.
        return


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _on(cell: Cell) -> str:
    return "on" if cell.code_mode else "off"


def _log(message: str) -> None:
    with _print_lock:
        print(message, flush=True)
