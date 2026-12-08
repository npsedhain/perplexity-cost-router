# perplexity-cost-router

Independent research on what a successful call costs on Perplexity's APIs, and whether choosing the arm from the log beats using one arm for every task.

## Question

What does a successful task cost on the Agent API and the Orchestrator API, and can a router cut cost per success?

An arm is an endpoint, a model, and whether Code Mode is on. Cost per success is total cost divided by the number of graded passes.

## Setup

The account is usage tier 0. The model list and the token rates live in `config/models.yaml`, not in code.

- **Agent API.** `POST https://api.perplexity.ai/v1/agent`. The run records `usage.cost.total_cost` when the response includes it. Code Mode is not a `code_mode` field. It is a tool `{"type":"programmatic_tool_calling"}` plus `allowed_callers: ["programmatic"]` on `web_search`. Direct search omits `allowed_callers`. The official SDKs do not ship those types, so the client is `httpx`.
- **Orchestrator API.** `POST https://api.perplexity.ai/orchestrator/v1/chat/completions`. No tools, so only tasks with `needs_search: false` are sent. The published usage object has token counts and no cost field. Rows are priced from the published token rates when `usage.cost.total_cost` is absent (`cost_source=estimated_from_published_rates`). `perplexity/glm-5.3-flash` and `perplexity/deepseek-v4.1-flash` are $0 per million tokens on this endpoint through 2026-12-15, so those rows are $0. That promotion is not the Agent API price.
- **Budget.** This study's cap is $25 (`budget_cap_usd`). The runner will not start a call whose reservation would cross `--max-spend-usd`. A call that was already reserved can finish above the cap.

## Tasks and grading

`tasks/suite/` has four categories of ten tasks. Gold values are frozen in `tasks/gold/suite.json`. Web tasks ask for several stable facts so a program can search once per entity. A fact that changes over time is included only when the prompt names an as-of date.

Graders are exact, normalized, numeric, regex, JSON fields, or a small Python function. After the first full pass, several correct answers were failing the grader: password lists versus counts, `March` versus month `3`, `45/7`, `12√5`, and a bold `32` followed by an explanation. The numeric grader now prefers a `Final answer:` line, then a bold value, then an `Answer:` line, and it evaluates simple fractions and surds. JSON fields accept a count or the gold list of passwords, and a month name or number. Break-even accepts the exact quotient and 145 whole units, and the prompt says so. `python -m router regrade` writes the new pass/fail and keeps the previous one in `grade_v1`.

## Method

The grid is task × arm × repeat. Search tasks run on the Agent API with Code Mode off and on. Other tasks run on the Agent API with Code Mode off and on the Orchestrator.

Defaults in `config/study.yaml`: one repeat, concurrency 1, per-request timeout 180s, two retries. Concurrency was 2 on the calibration run and that produced 107 HTTP 429s, so the default is now one request at a time. A 429 waits at least the `Retry-After` header, then adds up to one second of jitter. The httpx timeout is an idle limit on the socket. It does not bound a body that keeps arriving, or a call that never returns. Each cell therefore has a wall-clock deadline covering every attempt and the backoff between them (`timeout_s` per attempt, plus up to 61s per gap). A cell that misses the deadline is written as an error row and the run continues. Langfuse tracing is optional and its flush gives up after 10s.

The planning estimate uses pilot medians (14,015 input tokens and 141 output tokens per search, 80 / 102 with no search, $0.0025 per search) scaled by each task's `search_calls`. Output tokens are capped at 4096 because 2048 cut off `calc-compound` before the number was written.

## Results

Regenerate the tables, charts, and this section from `results/runs.jsonl`. These commands do not call the API.

```bash
python -m router analyze
python -m router evaluate
python -m router route
python -m router report
```

`analyze` writes cost per success, pass rate by arm and category with Wilson 95% intervals, Code Mode on versus off for web tasks, a cost-versus-pass-rate scatter with the Pareto frontier marked, repeat stability, and the router comparison. `evaluate` and `route` score leave-one-task-out routing. `report` rewrites the block between the markers below from `results/study_report.md` and `results/cost_per_success.md`.

<!-- RESULTS:START -->

### Findings

Leave-one-task-out routing passes 110 of 120 (0.9167) at $0.004130 per success. The oracle, the cheapest passing arm on each trial, passes 120 of 120 at $0.002970. Agent gemini-3.8-flash with Code Mode off passes 114 of 120 at $0.008950. Agent glm-5.3 with Code Mode off passes 116 of 120 at $0.014788. Agent glm-5.3-flash with Code Mode off passes 107 of 120 at $0.003987. Orchestrator deepseek-v4.1-flash with Code Mode off passes 83 of 90 at $0. That is slightly above the cheapest paid arm, Agent glm-5.3-flash with Code Mode off at $0.003987 per success. The router's pass rate is lower than gemini-3.8-flash (0.9500) and glm-5.3 (0.9667). Most of the savings versus gemini-3.8-flash and glm-5.3 come from routing no-search reasoning to the free Orchestrator models and web lookup to glm-5.3-flash with Code Mode off. On 7 of 10 calc tasks the other tasks in the category leave no arm at or above the 0.90 pass-rate bar, so those choices are fallbacks.

On web tasks, Code Mode on costs $0.029628 per success (111 of 118 passed) and Code Mode off costs $0.038983 (119 of 119 passed). Mean searches per answer are 4.49 with Code Mode on and 3.05 with it off. Code Mode lowers cost per success for glm-5.3 ($0.049337 to $0.028280) and grok-4.7 ($0.071163 to $0.045332). It raises cost per success for gemini-3.8-flash ($0.023395 to $0.027703) and glm-5.3-flash ($0.013110 to $0.015340). glm-5.3-flash with Code Mode on passes 24 of 30.

Across repeats, 31 of 259 task-arm pairs disagree on pass/fail, covering 18 of 40 tasks. 31 latest cells have an empty answer. 23 of them stopped at the 4096 output-token cap, and 5 stopped at the earlier 2048 cap. The other 3 did not stop on either cap. Recorded spend is $9.46276. Repeats 2 and 3 were run with a $9.40 guard, and one call that had already been reserved finished above that cap.

| Policy | Trials | Successes | Pass rate | Cost per success (USD) |
| --- | --- | --- | --- | --- |
| Router (leave-one-task-out) | 120 | 110 | 0.9167 | $0.004130 |
| Oracle (cheapest passing arm per trial) | 120 | 120 | 1.0000 | $0.002970 |
| Agent gemini-3.8-flash, Code Mode off | 120 | 114 | 0.9500 | $0.008950 |
| Agent glm-5.3, Code Mode off | 120 | 116 | 0.9667 | $0.014788 |
| Agent glm-5.3-flash, Code Mode off | 120 | 107 | 0.8917 | $0.003987 |
| Orchestrator deepseek-v4.1-flash (no-search only) | 90 | 83 | 0.9222 | $0 |

The full tables, including Wilson intervals, are in `results/study_report.md` and `results/cost_per_success.md`.

![Cost versus pass rate. Pareto arms are marked.](results/charts/cost_vs_pass_rate.png)

![Cost per success by arm.](results/charts/cost_per_success.png)

![Pass rate by arm.](results/charts/success_rate.png)

![Mean cost by arm.](results/charts/mean_cost.png)

![Router versus fixed arms and the oracle, cost per success.](results/charts/router_vs_arms.png)

### Limitations

- 5 cells are missing or errored.
  - web-world-cup-titles, agent grok-4.7, Code Mode off, repeat 3: no row
  - web-world-cup-titles, agent grok-4.7, Code Mode on, repeat 2: no row
  - web-world-cup-titles, agent grok-4.7, Code Mode on, repeat 3: no row
  - calc-compound, agent grok-4.7, Code Mode off, repeat 2: timeout: ReadTimeout
  - calc-compound, agent grok-4.7, Code Mode off, repeat 3: timeout: ReadTimeout
- The cells with no row were still unrun when the $9.40 guard stopped the run.
- 40 tasks and 3 repeats. Category rows are a few dozen trials, so the intervals stay wide. For example, Agent gemini-3.8-flash with Code Mode off has a Wilson 95% interval of 0.8952–0.9769 on 120 trials.
- One provider, and only usage tier 0 models.
- Orchestrator responses have token counts and no cost field, so those rows are estimated from the published rates. perplexity/glm-5.3-flash and perplexity/deepseek-v4.1-flash are $0 per million tokens on that endpoint through 2026-12-15, and the log counts them as $0. That promotion is not the Agent API price.
- Graders were corrected after repeat 1. 747 rows keep the previous verdict in `grade_v1`. Regrade applied the current graders to saved answers and did not call the API.
- 22 of 40 tasks pass on every latest cell, so they do not separate the arms.
- The planner scaled a one-search pilot median by each task's `search_calls`. On this log, web answers average 3.05 searches with Code Mode off and 4.49 with Code Mode on.
- A cell that misses its deadline is written as an error and the run moves on. The abandoned request can still be billed.

<!-- RESULTS:END -->

## Router

`python -m router route` is the same leave-one-task-out assignment. For each task it scores arms on the other tasks in that category, keeps arms whose pass rate is at least `router.min_pass_rate` in `config/study.yaml` (0.9), and picks the lowest cost per success. If none clear the bar, it falls back to the highest pass rate and says so. Prompt length is stored on the decision and is not used to split the data; a length split would leave too few cells. There is no second live call. Escalation would need a score the model can check without the gold answer, and this comparison does not pretend to have one.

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
python -m router route
python -m router report
pytest
```

`--results /tmp/empty-runs.jsonl` plans the full grid. The default path is `results/runs.jsonl`, and cells already in it are skipped.

## License

MIT. Copyright (c) 2026 Anup Sedhain.
