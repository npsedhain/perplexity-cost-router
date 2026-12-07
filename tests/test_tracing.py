from router.tracing import Tracer


def test_tracing_is_a_noop_when_env_is_unset(monkeypatch):
    for name in ("LANGFUSE_HOST", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(name, raising=False)
    tracer = Tracer()
    assert tracer.enabled is False
    assert tracer.disabled_reason == "langfuse env unset"
    with tracer.span("perplexity-run", metadata={"task": "iso"}) as span:
        span.update(output={"passed": True})
    tracer.flush()


def test_partial_env_stays_off(monkeypatch):
    monkeypatch.setenv("LANGFUSE_HOST", "https://us.cloud.langfuse.com")
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    tracer = Tracer()
    assert tracer.enabled is False
    assert "incomplete" in (tracer.disabled_reason or "")


def test_host_is_passed_to_the_sdk_constructor(monkeypatch):
    monkeypatch.setenv("LANGFUSE_HOST", "https://us.cloud.langfuse.com")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-test")
    created: dict = {}

    class FakeLangfuse:
        def __init__(self, public_key: str, secret_key: str, base_url: str):
            created["public_key"] = public_key
            created["secret_key"] = secret_key
            created["base_url"] = base_url

        def start_as_current_observation(self, **kwargs):
            created["observation"] = kwargs
            return _Span()

        def flush(self):
            created["flushed"] = True

    class _Span:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def update(self, **kwargs):
            created["update"] = kwargs

    import langfuse

    monkeypatch.setattr(langfuse, "Langfuse", FakeLangfuse)
    tracer = Tracer()
    assert tracer.enabled is True
    assert created["base_url"] == "https://us.cloud.langfuse.com"
    assert created["public_key"] == "pk-test"
    with tracer.span("perplexity-run", metadata={"model": "perplexity/glm-5.3-flash"}) as span:
        span.update(output={"cost_usd": 0.01})
    tracer.flush()
    assert created["flushed"] is True
    assert created["update"]["output"]["cost_usd"] == 0.01
    assert "sk-test" not in str(created["update"])
