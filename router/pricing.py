"""Published-rate math for planning estimates and Orchestrator fallbacks.

Agent API responses are billed from ``usage.cost.total_cost`` when that field
is present. This module is the fallback, and the dry-run planner.

Uncertainties (docs read 2026-12-07):

* Orchestrator ``CompletionUsage`` has no ``cost`` object. Chat completions are
  documented to return ``prompt_tokens``, ``completion_tokens``, ``total_tokens``,
  and optional ``prompt_tokens_details``. See
  https://docs.perplexity.ai/api-reference/gateway-chat-completions-post
* Agent ``ResponsesUsage.cost`` is not in the required field list. ``total_cost``
  can be missing. See https://docs.perplexity.ai/api-reference/agent-post
* ``prompt_tokens`` / ``input_tokens`` include cache reads and writes. Fresh
  tokens are total minus cached minus cache-write. If that remainder is
  negative, the breakdown does not match the total and every input token is
  billed at the input rate (no extra cache term).
* Cache writes for the Tier 0 models in config are billed at the input rate.
  grok-4.7's published cache-write rate equals its input rate. Models with no
  cache-write column bill writes at the input rate
  (https://docs.perplexity.ai/docs/agent-api/models).
* grok-4.7's higher band is per model call, at >= 200k input tokens. The
  response reports aggregate ``input_tokens``. The fallback uses the high band
  only when that aggregate is >= 200k, which can mis-classify a multi-call run.
* Reasoning tokens are already inside output / completion tokens and are billed
  at the output rate. They are not added a second time.
* Standard ``web_search`` is $0.0025 per invocation. The usage key is
  ``search_web``, not ``web_search``.
"""

from __future__ import annotations

from datetime import date

from router.config import ModelSpec, PlanningEstimate, Rates


class RateSelection(Rates):
    source_note: str = ""


def effective_rates(model: ModelSpec, today: date) -> tuple[Rates, list[str]]:
    """Rates to use on ``today``, plus human-readable warnings."""

    notes: list[str] = []
    if model.promo_through is not None and today > model.promo_through:
        if model.after_promo is not None:
            notes.append(
                f"{model.endpoint}:{model.id}: promo ended {model.promo_through.isoformat()}; "
                "using after_promo rates from config/models.yaml"
            )
            return model.after_promo, notes
        notes.append(
            f"{model.endpoint}:{model.id}: promo ended {model.promo_through.isoformat()}; "
            "config has no after_promo rates. Still using the promo figure, which may be wrong. "
            "Update config/models.yaml before spending."
        )
    if model.rate_through is not None and today > model.rate_through:
        notes.append(
            f"{model.endpoint}:{model.id}: published rate window ended "
            f"{model.rate_through.isoformat()}. Config still has that window's price. "
            "Update config/models.yaml before spending."
        )
    return model.list_rates(), notes


def rates_for_tokens(model: ModelSpec, input_tokens: int, today: date) -> tuple[Rates, list[str]]:
    rates, notes = effective_rates(model, today)
    if (
        model.high_band is not None
        and model.high_band_input_tokens is not None
        and input_tokens >= model.high_band_input_tokens
    ):
        notes.append(
            f"{model.endpoint}:{model.id}: aggregate input_tokens {input_tokens} "
            f">= {model.high_band_input_tokens}; using the high band. "
            "The band is defined per model call, and the API reports an aggregate, "
            "so this can mis-classify a multi-call run."
        )
        return model.high_band, notes
    return rates, notes


def token_usd(
    input_tokens: int,
    output_tokens: int,
    cached_tokens: int,
    cache_write_tokens: int,
    rates: Rates,
) -> float:
    fresh = input_tokens - cached_tokens - cache_write_tokens
    if fresh < 0:
        return (input_tokens * rates.input_usd_per_1m + output_tokens * rates.output_usd_per_1m) / 1_000_000
    return (
        fresh * rates.input_usd_per_1m
        + cached_tokens * rates.cache_read_usd_per_1m
        + cache_write_tokens * rates.input_usd_per_1m
        + output_tokens * rates.output_usd_per_1m
    ) / 1_000_000


def planning_cost(
    model: ModelSpec,
    *,
    needs_search: bool,
    code_mode: bool,
    search_calls: int,
    assumptions: PlanningEstimate,
    today: date,
) -> float:
    """Planning figure: calibrated token counts × published rates, plus search fees.

    This is not a measurement. The dry-run prints it so a person can see whether
    the grid fits in the cap before any request is sent.

    ``code_mode`` does not change the search-call count. All 16 pilot search
    rows invoked ``search_web`` once, with code mode on and off. Multi-entity
    tasks set ``search_calls`` above 1. Each extra call adds another
    ``search_input_tokens_per_call`` of input, because the pilot's input was
    dominated by the pages from that one search, plus another tool fee.
    Output tokens stayed near ``search_output_tokens`` and are not scaled.
    That input scaling is a linear extrapolation: the pilot never issued more
    than one search, so a five-lookup task may not land on five times the tokens.
    """

    _ = code_mode
    if needs_search and model.endpoint == "agent":
        calls = max(int(search_calls), 1)
        input_tokens = assumptions.search_input_tokens_per_call * calls
        output_tokens = assumptions.search_output_tokens
        fees = calls * assumptions.web_search_usd_per_call
    else:
        input_tokens = assumptions.no_search_input_tokens
        output_tokens = assumptions.no_search_output_tokens
        fees = 0.0
    rates, _notes = rates_for_tokens(model, input_tokens, today)
    return token_usd(input_tokens, output_tokens, 0, 0, rates) + fees


def rates_untrusted(model: ModelSpec, today: date) -> bool:
    """True when the only figure on file is a promo price the docs no longer support.

    ``deepseek-v4.1-flash`` is the case this was written for: after 2026-12-15
    the models table we read did not publish a post-promo rate, so config keeps
    $0 and warns. The router will not prefer that arm while another model has
    a rate that is still in force.
    """

    _rates, notes = effective_rates(model, today)
    return any("may be wrong" in note for note in notes)


def collect_rate_notes(models: list[ModelSpec], today: date) -> list[str]:
    notes: list[str] = []
    for model in models:
        _rates, model_notes = effective_rates(model, today)
        notes.extend(model_notes)
    return notes
