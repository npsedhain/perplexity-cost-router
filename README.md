# perplexity-cost-router

Independent research on what a successful task costs on Perplexity's APIs, and whether routing lowers that cost.

## Question

What does a successful task cost on Perplexity's [Agent API](https://docs.perplexity.ai/docs/agent-api/quickstart) and [Orchestrator API](https://docs.perplexity.ai/docs/orchestrator/quickstart), and can a router cut cost per success?

## Method

The harness runs a grid of tasks across Tier 0 models, grades each answer against a frozen snapshot, and records the cost the API reports. A router stub then replays those logs. The study uses Tier 0 models only. This study's budget cap is **$25** of Perplexity credits (`budget_cap_usd` in `config/study.yaml`). The default `--max-spend-usd` is that cap. The runner adds each cell's observed cost, including any cost a failed retry actually returned, and will not start a call whose reservation would cross the cap. The reservation is the mean cost already logged for that endpoint, model, code mode, and search flag. Until a row like that exists, the reservation is the planning estimate in `config/study.yaml`.

You can pass a smaller cap, for example `--max-spend-usd 1`, to smoke-test a few cells before the rest of the grid. Do not raise the cap above this study's budget cap.

Model ids and rates live in `config/models.yaml`, not in code. The account this study is written for is usage tier 0.

## Findings

The committed pilot log, `results/runs.jsonl`, has 34 cells on 5 tasks. Every cell passed, so those tasks do not separate the models. Recorded spend was $0.25185. Search inputs on that run were 4,125–20,293 tokens, several times a 2,000-token planning guess, which is why the current planner uses the pilot medians. Pass rates for the 40-task suite are whatever `results/` currently records. This README does not restate them.

## Limitations

- The pilot tasks were too easy to compare models. The larger suite is built so a small model can miss some items. That is a design aim, not a measured pass rate, until the log says otherwise.
- The account is usage tier 0, so the model list is the Tier 0 set in `config/models.yaml`.
- Spending stays inside this study's $25 budget cap.
- Search planning multiplies the median tokens from one observed search by `search_calls`. The pilot never issued more than one search per run, so that scale is an extrapolation.
- Orchestrator chat completions are not documented to return `usage.cost`. Those rows are priced from published token rates when the field is absent.
- Gold answers are frozen snapshots. A fact that changes over time is included only when the prompt pins an as-of date.

## Setup

Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
cp .env.example .env
```

Set `PERPLEXITY_API_KEY` in `.env` for a real run. A dry-run does not need a key. `.env` is gitignored.

Tracing is optional. Set `LANGFUSE_HOST`, `LANGFUSE_PUBLIC_KEY`, and `LANGFUSE_SECRET_KEY` together to send spans to Langfuse Cloud. The US host is `https://us.cloud.langfuse.com`. If any of the three is unset, tracing is a no-op.

## Tasks

`tasks/suite/` is four categories of 10. Gold answers are in `tasks/gold/suite.json`. The original five pilot tasks are in that suite with the same ids. `tasks/pilot/` is the set that produced the committed log.

Web tasks ask for several stable facts (ISO numeric codes, calling codes, atomic numbers, first Olympic years, a pinned World Cup as-of date) so a Code Mode program can search once per entity and combine the results. Calculations, JSON objects, and reasoning items are meant to be missable by a small model: tight numeric tolerance, a best-student field that is not the highest raw score, affirming the consequent, the Wason cards, Monty Hall as a decimal. That difficulty is a design aim. It is not a measured pass rate.

The grid is task × model × code mode × repeat. Default `repeats` in the config is 1. Pass `--repeats 3` for the full study plan.

- Agent API, `needs_search: true`: code mode off (direct `web_search`) and on (`programmatic_tool_calling` plus `allowed_callers: ["programmatic"]`).
- Agent API, `needs_search: false`: no tools, code mode off. Code Mode needs a tool programs can call, so it is not crossed with these tasks.
- Orchestrator chat completions have no tools, so they only run `needs_search: false`.

`--dry-run` prints that grid and a **planning estimate**. The estimate is published rates times token counts taken from the pilot log: median search input 14,015 tokens per lookup, median search output 141, median no-search input 80 and output 102, and $0.0025 per search. A task with `search_calls` set multiplies the per-lookup input and the tool fee. It is not a measurement. The live guard then replaces that reservation with the observed mean for the same arm when the log has one.

```bash
python -m router run --dry-run --repeats 3 --max-spend-usd 25 --results /tmp/empty-runs.jsonl
python -m router run --max-spend-usd 25
python -m router analyze
python -m router evaluate
```

Point `--results` at an empty path when you want the full-grid plan. The default path is the committed pilot log, and cells already in it are skipped.

`pytest` runs the unit tests, including mocked HTTP. It does not call Perplexity.

A run appends one JSON object per attempt to `results/runs.jsonl`. Re-running skips cells already in the file. `--retry-errors` re-runs rows whose latest attempt has an error; graded failures stay skipped. `--endpoint agent` or `--endpoint orchestrator` limits the grid. `--repeats`, `--concurrency`, `--timeout`, and `--max-retries` override `config/study.yaml`.

## Results

Outputs of a run:

| Path | What it is |
| --- | --- |
| `results/runs.jsonl` | One JSON object per attempt |
| `results/cost_per_success.csv` | Cost per success by endpoint, model, and code mode |
| `results/cost_per_success.md` | The same table plus a category split |
| `results/cost_per_success_by_category.csv` | Category split |
| `results/charts/*.png` | Bar charts from the table |
| `results/router_eval.md` | Held-out comparison of the router stub |

The pilot snapshot in `results/` is already committed. A later full-grid log should be committed only when that study is published.

`cost_per_success` is total known cost divided by the number of successes for that endpoint × model × code mode. The same model id on the Agent API and the Orchestrator is two rows: `perplexity/glm-5.3-flash` is not the same price on both. A blank cost-per-success means there were no successes, or the cost was missing.

Each run line has: `task`, `category`, `needs_search`, `model`, `endpoint`, `code_mode`, `repeat`, `raw_answer`, `passed`, `grader`, `grade_detail`, `cost_usd`, `cost_source`, `currency`, `input_tokens`, `output_tokens`, `total_tokens`, `latency_ms`, `tool_calls`, `error`, `response_id`, `response_status`, `http_status`, `attempts`, `retries`, `estimate_usd`, `started_at`. `retries` lists each failed try's reason, status code, and any usage or `usage.cost.total_cost` the error body carried. `cost_usd` adds those failed-attempt costs to the final response when they were present. `cost_source` is `usage.cost.total_cost` when the API sends that field. Other values mean the figure was estimated, and the reason is in the name.

## Router

`python -m router evaluate` does not call the API. It replays `results/runs.jsonl`.

- **Cascade** tries cheaper arms first (published input rate, then output rate). It escalates when a grader-free check rejects the answer: empty text, a refusal phrase, or the wrong shape (no number, no JSON object, or a short-answer task with a long reply). The check does not see the gold snapshot. Pass/fail in the table is still the recorded grader result.
- **Classifier** picks one arm from task features. A search task goes to the cheapest Agent model with Code Mode on. A no-search task goes to the cheapest Orchestrator model. The Code Mode choice is a hypothesis to measure, not a result.
- **always_best** and **always_cheapest** are chosen on the training tasks only, then applied to the holdout ids in `config/study.yaml`.

`success_per_dollar` is successes divided by total cost. It is blank when that cost is missing or zero.

With no runs on disk, evaluate writes the policy table with blank metrics.

## API fields

Request and response shapes were taken from Perplexity's public docs (read 2026-12-07). The official SDKs do not ship Code Mode types, so the client is `httpx`.

**Agent API** `POST https://api.perplexity.ai/v1/agent`, `Authorization: Bearer $PERPLEXITY_API_KEY`.

| Used | Role |
| --- | --- |
| `model`, `input`, `max_output_tokens`, `max_steps` | Request |
| `tools[].type` = `web_search` | Direct search. `allowed_callers` omitted, which means direct only |
| `tools` contains `{"type":"programmatic_tool_calling"}` and `web_search.allowed_callers` = `["programmatic"]` | Code Mode. There is no `code_mode` field; sending one returns 400 |
| `output[].type` = `message`, `content[].type` = `output_text`, `content[].text` | Answer text |
| `usage.input_tokens`, `usage.output_tokens`, `usage.total_tokens` | Tokens |
| `usage.cost.total_cost`, `usage.cost.currency` | Per-run USD cost, when present |
| `usage.tool_calls_details.<name>.invocation`, optional `cost_usd` | Tool calls. Web search is reported as `search_web` |
| `id`, `status` | Response id and status |

**Orchestrator** `POST https://api.perplexity.ai/orchestrator/v1/chat/completions`.

| Used | Role |
| --- | --- |
| `model`, `messages[].role`, `messages[].content`, `max_tokens` | Request. No tools |
| `choices[0].message.content` | Answer. A string in the quickstart; a list of `{text}` parts is also accepted |
| `usage.prompt_tokens`, `usage.completion_tokens`, `usage.total_tokens` | Tokens. Mapped onto `input_tokens` / `output_tokens` in the log |
| `usage.prompt_tokens_details.cached_tokens`, `cache_write_tokens` | Cache split for the fallback estimate |
| `GET /orchestrator/v1/models` | Documented model list. The pilot does not call it; rates are in `config/models.yaml` |

### Uncertainty

These are called out in the code as well.

- `usage.cost` is not required on an Agent response. If `total_cost` is missing, the log stores an estimate (`estimated_tokens_plus_tool_details` or `estimated_tokens_tool_fees_unknown`) instead of a zero.
- Orchestrator `CompletionUsage` has no `cost` field in the published schema. When `usage.cost.total_cost` is absent, `cost_source` is `estimated_from_published_rates`. That estimate can disagree with the console bill. If a cost object shows up anyway, it wins.
- Token totals include cache reads and writes. Fresh tokens are total minus cached minus cache-write. If that goes negative, every input token is billed at the input rate and the cache terms are not added again.
- Cache writes for these Tier 0 models are billed at the input rate in the fallback. grok-4.7's published cache-write rate equals its input rate. Models with no cache-write column bill writes at the input rate.
- grok-4.7's higher band applies per model call at 200k input tokens or more. The response reports aggregate `input_tokens`. The fallback uses the high band only when that aggregate crosses 200k, which can mis-classify a multi-call run. Planning estimates use the lower band. A five-lookup task is 5 × 14,015 input tokens, which is still under 200,000.
- The planning estimate uses $0.0025 per standard `web_search` call (the default `search_type` of `web` when no effort level is set) and the same call count for Code Mode as for direct search. The pilot logged one search either way. A task with `search_calls` set multiplies that fee and the per-call input. Real calls can differ. The $0.0025 figure is the published tool fee, not a measured average.
- HTTP errors are not documented to include `usage`. A timeout can be billed without a `total_cost` for the guard to add. The guard only sums costs it actually sees.
- `perplexity/glm-5.3-flash` is $0.15 / $0.50 per million tokens on the Agent API. The $0 price through 2026-12-15 is Orchestrator-only, and it also covers `perplexity/deepseek-v4.1-flash`. The docs read for this harness do not publish deepseek's post-promo rate. After 2026-12-15 the dry-run warns and the router stops preferring that arm. Update `config/models.yaml` before spending past that date.
- `google/gemini-3.8-flash` rates in config are the prices published through 2026-12-31. No later rate was copied in.
- Agent answer text is read from `output[].content[]`. OpenAPI does not list a top-level `output_text` on the HTTP body; the SDKs add that property. It is used only if no message text is present.
- Code Mode output items (`program`, `program_output`) are counted in `tool_calls` but their source and page snippets are not stored.
- Langfuse's Python SDK has taken the host as `base_url` or `host` depending on version. This project reads `LANGFUSE_HOST` and passes whichever parameter the installed constructor accepts.

## Tests

```bash
pytest
```

Graders, the budget guard, JSONL resume, request builders, and a mocked grid (Agent `usage.cost.total_cost` and an Orchestrator body with no cost field) are covered. The mock transport is `httpx.MockTransport`.

## License

MIT. Copyright (c) 2026 Anup Sedhain.
