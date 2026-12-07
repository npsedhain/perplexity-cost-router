from datetime import date

from router.config import ModelSpec
from router.parsing import (
    extract_agent_answer,
    extract_orchestrator_answer,
    extract_tool_calls,
    interpret_cost,
)


def _model() -> ModelSpec:
    return ModelSpec(
        id="perplexity/glm-5.3-flash",
        endpoint="agent",
        input_usd_per_1m=0.15,
        output_usd_per_1m=0.50,
        cache_read_usd_per_1m=0.03,
    )


def test_agent_answer_comes_from_message_output_text_not_the_sdk_field():
    body = {
        "output": [
            {
                "type": "message",
                "id": "msg_1",
                "role": "assistant",
                "status": "completed",
                "content": [{"type": "output_text", "text": "FR"}],
            }
        ],
        "output_text": "SHOULD-NOT-WIN",
    }
    assert extract_agent_answer(body) == "FR"
    assert extract_agent_answer({"output_text": "from the sdk field"}) == "from the sdk field"


def test_agent_total_cost_is_preferred_over_an_estimate():
    body = {
        "usage": {
            "input_tokens": 100,
            "output_tokens": 4,
            "total_tokens": 104,
            "cost": {"currency": "USD", "input_cost": 0.0001, "output_cost": 0.0001, "total_cost": 0.00252},
            "tool_calls_details": {"search_web": {"invocation": 1, "cost_usd": 0.0025}},
        },
        "output": [
            {"type": "program", "id": "prog_1", "call_id": "call_1", "code": "secret source"},
            {"type": "search_results", "results": [{"snippet": "do not store"}]},
        ],
    }
    cost, source, currency = interpret_cost(
        body,
        endpoint="agent",
        model=_model(),
        today=date(2026, 12, 7),
        web_search_usd_per_call=0.0025,
    )
    assert cost == 0.00252
    assert source == "usage.cost.total_cost"
    assert currency == "USD"
    tools = extract_tool_calls(body)
    assert tools["tool_calls_details"]["search_web"]["invocation"] == 1
    assert tools["output_items"][0] == {"type": "program", "call_id": "call_1"}
    assert "snippet" not in str(tools)
    assert "secret source" not in str(tools)


def test_agent_fallback_when_total_cost_is_absent():
    body = {
        "usage": {
            "input_tokens": 1_000_000,
            "output_tokens": 0,
            "total_tokens": 1_000_000,
            "tool_calls_details": {"search_web": {"invocation": 2}},
        }
    }
    cost, source, currency = interpret_cost(
        body,
        endpoint="agent",
        model=_model(),
        today=date(2026, 12, 7),
        web_search_usd_per_call=0.0025,
    )
    assert cost == 0.15 + 0.005
    assert source == "estimated_tokens_plus_tool_details"
    assert currency == "USD"


def test_orchestrator_estimate_when_the_schema_has_no_cost_object():
    model = ModelSpec(
        id="priced",
        endpoint="orchestrator",
        input_usd_per_1m=1,
        output_usd_per_1m=2,
        cache_read_usd_per_1m=0.1,
    )
    body = {
        "choices": [{"message": {"role": "assistant", "content": [{"type": "text", "text": "22.5"}]}}],
        "usage": {
            "prompt_tokens": 1000,
            "completion_tokens": 100,
            "total_tokens": 1100,
            "prompt_tokens_details": {"cached_tokens": 200, "cache_write_tokens": 100},
        },
    }
    assert extract_orchestrator_answer(body) == "22.5"
    cost, source, _currency = interpret_cost(
        body,
        endpoint="orchestrator",
        model=model,
        today=date(2026, 12, 7),
        web_search_usd_per_call=0.0025,
    )
    assert source == "estimated_from_published_rates"
    assert cost == (700 * 1 + 200 * 0.1 + 100 * 1 + 100 * 2) / 1_000_000


def test_missing_usage_does_not_invent_a_zero_cost():
    cost, source, currency = interpret_cost(
        {"id": "resp"},
        endpoint="agent",
        model=_model(),
        today=date(2026, 12, 7),
        web_search_usd_per_call=0.0025,
    )
    assert cost is None
    assert source is None
    assert currency is None
