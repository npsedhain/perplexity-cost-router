"""Request bodies for the Agent API and the Orchestrator chat-completions API.

Shapes follow the public docs (read 2026-12-07). The official SDKs do not ship
Code Mode types (Python SDK 0.50.0 and @perplexity-ai/perplexity_ai 0.45.0, per
https://docs.perplexity.ai/docs/agent-api/tools/code-mode), so callers send these
dicts with httpx.

Agent API: POST https://api.perplexity.ai/v1/agent
  Fields used: model, input, tools, max_steps, max_output_tokens.
  Code Mode is NOT a ``code_mode`` field. The docs say that field returns 400
  with the message to add {"type":"programmatic_tool_calling"} and set
  allowed_callers. This builder never sends ``code_mode``.

  code_mode on (search tasks only):
    tools: [
      {"type": "programmatic_tool_calling"},
      {"type": "web_search", "allowed_callers": ["programmatic"]},
    ]
  code_mode off, search:
    tools: [{"type": "web_search"}]
    allowed_callers omitted => direct calls only.
  no search:
    tools omitted. max_steps is 1. Code Mode is rejected here because a
    programmatic caller needs another tool with allowed_callers set.

  max_steps defaults to 1 when ``model`` is set without an effort level, which
  is too small for Code Mode (the model needs two or more steps to read a
  program's output). Callers pass max_steps explicitly.

Orchestrator: POST https://api.perplexity.ai/orchestrator/v1/chat/completions
  Fields used: model, messages, max_tokens. No tools. The quickstart uses
  max_tokens; the reference also honors max_completion_tokens. We send
  max_tokens, matching the quickstart.
  needs_search tasks are not sent here.
"""

from __future__ import annotations

from typing import Any

from router.tasks import Task

AGENT_URL = "https://api.perplexity.ai/v1/agent"
ORCHESTRATOR_URL = "https://api.perplexity.ai/orchestrator/v1/chat/completions"
ORCHESTRATOR_MODELS_URL = "https://api.perplexity.ai/orchestrator/v1/models"


class RequestBuildError(ValueError):
    pass


def build_agent_body(
    task: Task,
    model_id: str,
    *,
    code_mode: bool,
    max_output_tokens: int,
    max_steps_direct: int,
    max_steps_code_mode: int,
    max_steps_no_tools: int,
) -> dict[str, Any]:
    if code_mode and not task.needs_search:
        raise RequestBuildError(
            f"{task.id}: code_mode requires a tool with programmatic allowed_callers; "
            "no-search tasks are sent without tools"
        )
    body: dict[str, Any] = {
        "model": model_id,
        "input": task.prompt.strip(),
        "max_output_tokens": max_output_tokens,
    }
    if not task.needs_search:
        body["max_steps"] = max_steps_no_tools
        return body
    if code_mode:
        body["max_steps"] = max_steps_code_mode
        body["tools"] = [
            {"type": "programmatic_tool_calling"},
            {"type": "web_search", "allowed_callers": ["programmatic"]},
        ]
    else:
        body["max_steps"] = max_steps_direct
        body["tools"] = [{"type": "web_search"}]
    return body


def build_orchestrator_body(task: Task, model_id: str, *, max_tokens: int) -> dict[str, Any]:
    if task.needs_search:
        raise RequestBuildError(
            f"{task.id}: the Orchestrator chat-completions endpoint has no tools; "
            "needs_search tasks stay on the Agent API"
        )
    return {
        "model": model_id,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": task.prompt.strip()}],
    }
