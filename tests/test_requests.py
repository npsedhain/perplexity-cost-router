import pytest

from router.graders import GraderSpec
from router.requests import (
    AGENT_URL,
    ORCHESTRATOR_URL,
    RequestBuildError,
    build_agent_body,
    build_orchestrator_body,
)
from router.tasks import Task


def _task(needs_search: bool) -> Task:
    return Task(
        id="t",
        category="web-lookup" if needs_search else "no-search-reasoning",
        needs_search=needs_search,
        prompt="  What is the code?  ",
        grader=GraderSpec(type="normalized_match", snapshot="s"),
    )


def test_urls_match_the_public_docs():
    assert AGENT_URL == "https://api.perplexity.ai/v1/agent"
    assert ORCHESTRATOR_URL == "https://api.perplexity.ai/orchestrator/v1/chat/completions"


def test_code_mode_on_sets_programmatic_tool_calling_and_allowed_callers():
    body = build_agent_body(
        _task(True),
        "perplexity/glm-5.3-flash",
        code_mode=True,
        max_output_tokens=128,
        max_steps_direct=3,
        max_steps_code_mode=5,
        max_steps_no_tools=1,
    )
    assert "code_mode" not in body
    assert body["model"] == "perplexity/glm-5.3-flash"
    assert body["input"] == "What is the code?"
    assert body["max_steps"] == 5
    assert body["max_output_tokens"] == 128
    assert body["tools"] == [
        {"type": "programmatic_tool_calling"},
        {"type": "web_search", "allowed_callers": ["programmatic"]},
    ]


def test_code_mode_off_is_direct_web_search_without_allowed_callers():
    body = build_agent_body(
        _task(True),
        "xai/grok-4.7",
        code_mode=False,
        max_output_tokens=128,
        max_steps_direct=3,
        max_steps_code_mode=5,
        max_steps_no_tools=1,
    )
    assert "code_mode" not in body
    assert body["max_steps"] == 3
    assert body["tools"] == [{"type": "web_search"}]
    assert "allowed_callers" not in body["tools"][0]


def test_no_search_omits_tools_and_rejects_code_mode():
    body = build_agent_body(
        _task(False),
        "google/gemini-3.8-flash",
        code_mode=False,
        max_output_tokens=64,
        max_steps_direct=3,
        max_steps_code_mode=5,
        max_steps_no_tools=1,
    )
    assert "tools" not in body
    assert body["max_steps"] == 1
    with pytest.raises(RequestBuildError):
        build_agent_body(
            _task(False),
            "google/gemini-3.8-flash",
            code_mode=True,
            max_output_tokens=64,
            max_steps_direct=3,
            max_steps_code_mode=5,
            max_steps_no_tools=1,
        )


def test_orchestrator_body_has_no_tools():
    body = build_orchestrator_body(_task(False), "perplexity/deepseek-v4.1-flash", max_tokens=64)
    assert body == {
        "model": "perplexity/deepseek-v4.1-flash",
        "max_tokens": 64,
        "messages": [{"role": "user", "content": "What is the code?"}],
    }
    assert "tools" not in body
    with pytest.raises(RequestBuildError):
        build_orchestrator_body(_task(True), "perplexity/glm-5.3-flash", max_tokens=64)
