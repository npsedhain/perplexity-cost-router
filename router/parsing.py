"""Pull answer text, tokens, tool calls, and cost out of API JSON.

Agent HTTP body (OpenAPI ResponsesResponse):
  id, object, created_at, status, model, output[], usage.
  usage.input_tokens, usage.output_tokens, usage.total_tokens are required
  when usage is present. usage.cost is NOT required. When present, cost has
  currency, input_cost, output_cost, total_cost.
  Answer text is output items with type "message" and content parts with
  type "output_text" and a text field.
  OpenAPI does not list a top-level output_text property. The SDKs add one.
  If message text is missing and output_text is a string, we use it and the
  caller can see that via the raw body we do not store. We record the answer
  we extracted; we do not record which branch was used beyond the answer text.

  Tool counts: usage.tool_calls_details.<name>.invocation, optional cost_usd.
  Web search is reported as search_web. A Code Mode direct web_search (not
  used by this harness; we set allowed_callers to programmatic only) is a
  function_call named search_web and may omit search_results.

Orchestrator chat completion:
  choices[0].message.content is a string in the quickstart example. We also
  accept a list of parts with a text field, in case a model returns parts.
  usage has prompt_tokens, completion_tokens, total_tokens. The published
  CompletionUsage schema has no cost field. If usage.cost.total_cost is
  present anyway, it wins. Otherwise the cost is estimated.
"""

from __future__ import annotations

from typing import Any

from router.config import ModelSpec
from router.pricing import rates_for_tokens, token_usd


def extract_agent_answer(body: dict[str, Any]) -> str:
    texts: list[str] = []
    for item in body.get("output") or []:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        for part in item.get("content") or []:
            if isinstance(part, dict) and part.get("type") == "output_text":
                texts.append(str(part.get("text") or ""))
    if texts:
        return "\n".join(texts).strip()
    # SDK convenience field. Not in ResponsesResponse's required or listed properties.
    fallback = body.get("output_text")
    if isinstance(fallback, str):
        return fallback.strip()
    return ""


def extract_orchestrator_answer(body: dict[str, Any]) -> str:
    choices = body.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        return ""
    message = choices[0].get("message") or {}
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict):
                parts.append(str(part.get("text") or ""))
        return "\n".join(parts).strip()
    return ""


def extract_tool_calls(body: dict[str, Any]) -> dict[str, Any] | None:
    """Compact tool record. Does not store search snippets or program source."""

    usage = body.get("usage") if isinstance(body.get("usage"), dict) else {}
    details = usage.get("tool_calls_details") if isinstance(usage.get("tool_calls_details"), dict) else None
    items: list[dict[str, Any]] = []
    for item in body.get("output") or []:
        if not isinstance(item, dict):
            continue
        kind = item.get("type")
        if kind not in {
            "function_call",
            "search_results",
            "program",
            "program_output",
            "fetch_url_results",
        }:
            continue
        entry: dict[str, Any] = {"type": kind}
        if item.get("name"):
            entry["name"] = item["name"]
        if item.get("call_id"):
            entry["call_id"] = item["call_id"]
        if kind == "program_output" and item.get("status"):
            entry["status"] = item["status"]
        if kind == "search_results" and isinstance(item.get("results"), list):
            entry["result_count"] = len(item["results"])
        items.append(entry)
    if details is None and not items:
        return None
    return {"tool_calls_details": details, "output_items": items}


def _usage(body: dict[str, Any]) -> dict[str, Any]:
    usage = body.get("usage")
    return usage if isinstance(usage, dict) else {}


def token_triple(body: dict[str, Any], endpoint: str) -> tuple[int | None, int | None, int | None]:
    usage = _usage(body)
    if not usage:
        return None, None, None
    if endpoint == "agent":
        return (
            _optional_int(usage.get("input_tokens")),
            _optional_int(usage.get("output_tokens")),
            _optional_int(usage.get("total_tokens")),
        )
    return (
        _optional_int(usage.get("prompt_tokens")),
        _optional_int(usage.get("completion_tokens")),
        _optional_int(usage.get("total_tokens")),
    )


def _optional_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _reported_total_cost(usage: dict[str, Any]) -> tuple[float, str] | None:
    cost = usage.get("cost")
    if isinstance(cost, dict) and cost.get("total_cost") is not None:
        try:
            currency = str(cost.get("currency") or "USD")
            return float(cost["total_cost"]), currency
        except (TypeError, ValueError):
            return None
    return None


def interpret_cost(
    body: dict[str, Any],
    *,
    endpoint: str,
    model: ModelSpec,
    today,
    web_search_usd_per_call: float,
) -> tuple[float | None, str | None, str | None]:
    """Return (cost_usd, cost_source, currency).

    ``usage.cost.total_cost`` wins on both endpoints. Orchestrator responses are
    not documented to send it; the estimate is labeled
    ``estimated_from_published_rates``.
    """

    usage = _usage(body)
    if not usage:
        return None, None, None
    reported = _reported_total_cost(usage)
    if reported is not None:
        amount, currency = reported
        return amount, "usage.cost.total_cost", currency

    if endpoint == "agent":
        input_tokens = int(usage.get("input_tokens") or 0)
        output_tokens = int(usage.get("output_tokens") or 0)
        details = usage.get("input_tokens_details") if isinstance(usage.get("input_tokens_details"), dict) else {}
        # Agent names, distinct from the Orchestrator's cached_tokens / cache_write_tokens.
        cached = int(details.get("cache_read_input_tokens") or 0)
        cache_write = int(details.get("cache_creation_input_tokens") or 0)
        rates, _notes = rates_for_tokens(model, input_tokens, today)
        amount = token_usd(input_tokens, output_tokens, cached, cache_write, rates)
        tool_details = usage.get("tool_calls_details") if isinstance(usage.get("tool_calls_details"), dict) else {}
        source = "estimated_tokens_tool_fees_unknown"
        if tool_details:
            source = "estimated_tokens_plus_tool_details"
            for name, info in tool_details.items():
                if not isinstance(info, dict):
                    continue
                if info.get("cost_usd") is not None:
                    amount += float(info["cost_usd"])
                elif name == "search_web":
                    amount += int(info.get("invocation") or 0) * web_search_usd_per_call
        return amount, source, "USD"

    prompt_tokens = int(usage.get("prompt_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or 0)
    details = usage.get("prompt_tokens_details") if isinstance(usage.get("prompt_tokens_details"), dict) else {}
    cached = int(details.get("cached_tokens") or 0)
    cache_write = int(details.get("cache_write_tokens") or 0)
    rates, _notes = rates_for_tokens(model, prompt_tokens, today)
    amount = token_usd(prompt_tokens, completion_tokens, cached, cache_write, rates)
    return amount, "estimated_from_published_rates", "USD"


def error_from_body(body: dict[str, Any] | None, status_code: int | None) -> str | None:
    if not isinstance(body, dict):
        if status_code and status_code >= 400:
            return f"HTTP {status_code}"
        return None
    error = body.get("error")
    if isinstance(error, dict) and error.get("message"):
        prefix = f"HTTP {status_code}: " if status_code and status_code >= 400 else ""
        return prefix + str(error["message"])
    if isinstance(error, str):
        return error
    status = body.get("status")
    if status == "failed":
        return "agent status failed"
    if status_code and status_code >= 400:
        return f"HTTP {status_code}"
    return None
