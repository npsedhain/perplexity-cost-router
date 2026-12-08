# perplexity-cost-router

Independent research on what a successful call costs on Perplexity's APIs, and whether choosing the arm from the log beats using one arm for every task.

## Question

What does a successful task cost on the Agent API and the Orchestrator API, and can a router cut cost per success?

An arm is an endpoint, a model, and whether Code Mode is on. Cost per success is total cost divided by the number of graded passes.

## Setup

The account is usage tier 0. The model list and the token rates live in `config/models.yaml`, not in code.

- **Agent API.** `POST https://api.perplexity.ai/v1/agent`. The run records `usage.cost.total_cost` when the response includes it. Code Mode is not a `code_mode` field. It is a tool `{"type":"programmatic_tool_calling"}` plus `allowed_callers: ["programmatic"]` on `web_search`. Direct search omits `allowed_callers`. The official SDKs do not ship those types, so the client is `httpx`.
- **Orchestrator API.** `POST https://api.perplexity.ai/orchestrator/v1/chat/completions`. No tools, so only tasks with `needs_search: false` are sent. The published usage object has token counts and no cost field. Rows are priced from the published token rates when `usage.cost.total_cost` is absent (`cost_source=estimated_from_published_rates`). `perplexity/glm-5.3-flash` and `perplexity/deepseek-v4.1-flash` are $0 per million tokens on this endpoint through 2026-12-15, so those rows are $0. That promotion is not the Agent API price.
- **Budget.** This study's cap is $25 (`budget_cap_usd`). The runner will not start a call whose reservation would cross it.

## Tasks and grading

`tasks/suite/` has four categories of ten tasks. Gold values are frozen in `tasks/gold/suite.json`. Web tasks ask for several stable facts so a program can search once per entity. A fact that changes over time is included only when the prompt names an as-of date.

Graders are exact, normalized, numeric, regex, JSON fields, or a small Python function. After the first full pass, several correct answers were failing the grader: password lists versus counts, `March` versus month `3`, `45/7`, `12√5`, and a bold `32` followed by an explanation. The numeric grader now prefers a `Final answer:` line, then a bold value, then an `Answer:` line, and it evaluates simple fractions and surds. JSON fields accept a count or the gold list of passwords, and a month name or number. Break-even accepts the exact quotient and 145 whole units, and the prompt says so. `python -m router regrade` writes the new pass/fail and keeps the previous one in `grade_v1`.

## Method

The grid is task × arm × repeat. Search tasks run on the Agent API with Code Mode off and on. Other tasks run on the Agent API with Code Mode off and on the Orchestrator.

Defaults in `config/study.yaml`: one repeat, concurrency 1, per-request timeout 180s, two retries. Concurrency was 2 on the calibration run and that produced 107 HTTP 429s, so the default is now one request at a time. A 429 waits at least the `Retry-After` header, then adds up to one second of jitter. The httpx timeout is an idle limit on the socket. It does not bound a body that keeps arriving, or a call that never returns. Each cell therefore has a wall-clock deadline covering every attempt and the backoff between them (`timeout_s` per attempt, plus up to 61s per gap). A cell that misses the deadline is written as an error row and the run continues. Langfuse tracing is optional and its flush gives up after 10s.

The planning estimate uses pilot medians (14,015 input tokens and 141 output tokens per search, 80 / 102 with no search, $0.0025 per search) scaled by each task's `search_calls`. Output tokens are capped at 4096 because 2048 cut off `calc-compound` before the number was written.

## Results

Regenerate the tables and charts from whatever is in `results/runs.jsonl`:

```bash
python -m router analyze
python -m router evaluate
python -m router route
```

`analyze` writes cost per success, pass rate by arm and category with Wilson 95% intervals, Code Mode on versus off for web tasks (cost, searches per answer, pass rate), a cost-versus-pass-rate scatter with the Pareto frontier marked, repeat stability, and the router comparison. Files go under `results/` as csv, markdown, and png. `evaluate` and `route` print leave-one-task-out scores. They do not call the API.

On the log in this checkout (271 attempt rows, 260 latest cells, repeat 1 only; later repeats append to the same file):

| Policy | Trials | Successes | Pass rate | Cost per success (USD) |
| --- | --- | --- | --- | --- |
| Router | 40 | 39 | 0.975 | 0.004049 |
| Oracle (cheapest passing arm per task) | 40 | 40 | 1.000 | 0.003093 |
| Orchestrator `deepseek-v4.1-flash` (no-search tasks only) | 30 | 29 | 0.967 | 0 |
| Agent `glm-5.3-flash`, Code Mode off | 40 | 35 | 0.875 | 0.004061 |
| Agent `gemini-3.8-flash`, Code Mode off | 40 | 39 | 0.975 | 0.007242 |

The router keeps an arm only when its pass rate on the other tasks in the category is at least 0.9, then picks the lowest cost per success. On this log that is Orchestrator `deepseek-v4.1-flash` for the no-search categories when that arm still clears 0.9 without the held-out task, and Agent `glm-5.3-flash` with Code Mode off for web lookup. Code Mode on does not clear 0.9 for the flash model (6/10 on web). `grok-4.7` with Code Mode off has cells with no recorded cost (timeouts), so its cost per success is left blank rather than filled in.

These figures move when more repeats land in the log. Run the three commands above instead of copying this table forward.

## Router

`python -m router route` is the same leave-one-task-out assignment. Prompt length is stored on the decision and is not used to split the data; a length split would leave too few cells. There is no second live call. Escalation would need a score the model can check without the gold answer, and this comparison does not pretend to have one.

## Limitations

- Forty tasks and, in this log, one finished repeat. Intervals are wide.
- One provider, and only Tier 0 models.
- Several tasks pass on every arm, so they do not help the comparison.
- The Orchestrator $0 rows are the published promotion, not a measured invoice. Agent rows use `usage.cost.total_cost` when it is present.
- Search cost in the planner scales the one-search median by `search_calls`. The pilot never issued more than one search.
- A deadline writes an error and moves on. The abandoned read can still be billed.

## Reproduce

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
cp .env.example .env
# PERPLEXITY_API_KEY for a real run. Langfuse variables are optional.

python -m router run --dry-run --repeats 3 --max-spend-usd 25 --results /tmp/empty-runs.jsonl
python -m router run --max-spend-usd 25 --timeout 180
python -m router regrade
python -m router analyze
python -m router evaluate
pytest
```

`--results /tmp/empty-runs.jsonl` plans the full grid. The default path is `results/runs.jsonl`, and cells already in it are skipped.

## License

MIT. Copyright (c) 2026 Anup Sedhain.
