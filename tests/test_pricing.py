from datetime import date

from router.config import ModelSpec, PlanningEstimate, load_models, repo_root
from router.pricing import effective_rates, planning_cost, rates_for_tokens, rates_untrusted, token_usd


def test_token_math_splits_cache_reads_and_writes():
    rates, _notes = effective_rates(
        ModelSpec(
            id="m",
            endpoint="orchestrator",
            input_usd_per_1m=1,
            output_usd_per_1m=2,
            cache_read_usd_per_1m=0.1,
        ),
        date(2026, 12, 7),
    )
    # fresh 700 at $1, cache read 200 at $0.10, cache write 100 at the input rate, output 100 at $2.
    cost = token_usd(1000, 100, 200, 100, rates)
    assert cost == (700 * 1 + 200 * 0.1 + 100 * 1 + 100 * 2) / 1_000_000


def test_negative_fresh_count_bills_all_input_at_the_input_rate():
    rates, _notes = effective_rates(
        ModelSpec(id="m", endpoint="agent", input_usd_per_1m=3, output_usd_per_1m=0, cache_read_usd_per_1m=0.1),
        date(2026, 12, 7),
    )
    assert token_usd(10, 0, 20, 0, rates) == 10 * 3 / 1_000_000


def test_grok_high_band_uses_aggregate_input_tokens():
    catalog = load_models(repo_root() / "config" / "models.yaml")
    grok = catalog.get("agent", "xai/grok-4.7")
    low, _low_notes = rates_for_tokens(grok, 199_999, date(2026, 12, 7))
    high, notes = rates_for_tokens(grok, 200_000, date(2026, 12, 7))
    assert low.input_usd_per_1m == 2
    assert high.input_usd_per_1m == 4
    assert high.output_usd_per_1m == 12
    assert any("aggregate" in note for note in notes)


def test_orchestrator_promo_switches_on_december_16():
    catalog = load_models(repo_root() / "config" / "models.yaml")
    flash = catalog.get("orchestrator", "perplexity/glm-5.3-flash")
    during, during_notes = effective_rates(flash, date(2026, 12, 15))
    after, after_notes = effective_rates(flash, date(2026, 12, 16))
    assert during.input_usd_per_1m == 0
    assert during_notes == []
    assert after.input_usd_per_1m == 0.15
    assert after.output_usd_per_1m == 0.50
    assert after_notes
    deepseek = catalog.get("orchestrator", "perplexity/deepseek-v4.1-flash")
    assert not rates_untrusted(deepseek, date(2026, 12, 15))
    _rates, notes = effective_rates(deepseek, date(2026, 12, 16))
    assert rates_untrusted(deepseek, date(2026, 12, 16))
    assert _rates.input_usd_per_1m == 0
    assert any("may be wrong" in note for note in notes)


def test_planning_estimate_adds_search_fees_only_for_agent_search():
    catalog = load_models(repo_root() / "config" / "models.yaml")
    flash = catalog.get("agent", "perplexity/glm-5.3-flash")
    assumptions = PlanningEstimate(
        no_search_input_tokens=1_000_000,
        no_search_output_tokens=0,
        search_input_tokens_per_call=1_000_000,
        search_output_tokens=0,
        web_search_usd_per_call=0.0025,
    )
    direct = planning_cost(
        flash, needs_search=True, code_mode=False, search_calls=1, assumptions=assumptions, today=date(2026, 12, 7)
    )
    coded = planning_cost(
        flash, needs_search=True, code_mode=True, search_calls=1, assumptions=assumptions, today=date(2026, 12, 7)
    )
    five = planning_cost(
        flash, needs_search=True, code_mode=False, search_calls=5, assumptions=assumptions, today=date(2026, 12, 7)
    )
    quiet = planning_cost(
        flash, needs_search=False, code_mode=False, search_calls=0, assumptions=assumptions, today=date(2026, 12, 7)
    )
    # One million input tokens at the flash input rate, plus one or five tool fees.
    # Code mode does not add searches of its own; the pilot logged one search either way.
    assert quiet == 0.15
    assert direct == 0.15 + 0.0025
    assert coded == direct
    assert five == 5 * 0.15 + 5 * 0.0025
