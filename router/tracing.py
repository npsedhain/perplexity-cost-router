"""Optional Langfuse tracing.

No-op unless LANGFUSE_HOST, LANGFUSE_PUBLIC_KEY, and LANGFUSE_SECRET_KEY are
all set. The study runs either way.

Langfuse Cloud US host is https://us.cloud.langfuse.com. The Python SDK has
called this setting both ``host`` and ``base_url``; we pass whichever
``Langfuse.__init__`` accepts and always read it from LANGFUSE_HOST (not
LANGFUSE_BASE_URL), matching the env var this project documents.
"""

from __future__ import annotations

import inspect
import os
import threading
from contextlib import contextmanager
from typing import Any, Iterator


class _Span:
    def update(self, **kwargs: Any) -> None:
        return None


class _LiveSpan:
    def __init__(self, observation: Any):
        self._observation = observation

    def update(self, **kwargs: Any) -> None:
        update = getattr(self._observation, "update", None)
        if callable(update):
            update(**kwargs)


class Tracer:
    def __init__(self) -> None:
        self.enabled = False
        self._client: Any = None
        self.disabled_reason: str | None = None
        host = os.environ.get("LANGFUSE_HOST", "").strip()
        public = os.environ.get("LANGFUSE_PUBLIC_KEY", "").strip()
        secret = os.environ.get("LANGFUSE_SECRET_KEY", "").strip()
        present = sum(1 for value in (host, public, secret) if value)
        if present == 0:
            self.disabled_reason = "langfuse env unset"
            return
        if present < 3:
            self.disabled_reason = (
                "langfuse env incomplete; set LANGFUSE_HOST, LANGFUSE_PUBLIC_KEY, "
                "and LANGFUSE_SECRET_KEY together"
            )
            return
        try:
            from langfuse import Langfuse
        except ImportError:
            self.disabled_reason = "langfuse package is not installed"
            return
        try:
            self._client = _construct(Langfuse, host, public, secret)
            self.enabled = True
        except Exception as exc:  # noqa: BLE001 — tracing must not block the study
            self.disabled_reason = f"langfuse init failed: {type(exc).__name__}"

    @contextmanager
    def span(self, name: str, metadata: dict[str, Any] | None = None) -> Iterator[_Span]:
        if not self.enabled or self._client is None:
            yield _Span()
            return
        metadata = metadata or {}
        start = getattr(self._client, "start_as_current_observation", None)
        if callable(start):
            with start(as_type="span", name=name, metadata=metadata) as observation:
                yield _LiveSpan(observation)
            return
        start_span = getattr(self._client, "start_as_current_span", None)
        if callable(start_span):
            with start_span(name=name, metadata=metadata) as observation:
                yield _LiveSpan(observation)
            return
        # Langfuse 2 named the root a trace. Kept so an older pin still records.
        trace_fn = getattr(self._client, "trace", None)
        if callable(trace_fn):
            trace = trace_fn(name=name, metadata=metadata)
            span_fn = getattr(trace, "span", None)
            span = span_fn(name=name) if callable(span_fn) else trace
            try:
                yield _LiveSpan(span)
            finally:
                end = getattr(span, "end", None)
                if callable(end):
                    end()
            return
        yield _Span()

    def flush(self, timeout_s: float = 10.0) -> None:
        """Flush in a daemon thread. A stuck collector must not hold the run."""

        if self._client is None or not self.enabled:
            return

        def _run() -> None:
            try:
                flush = getattr(self._client, "flush", None)
                if callable(flush):
                    flush()
            except Exception:
                return

        thread = threading.Thread(target=_run, name="langfuse-flush", daemon=True)
        thread.start()
        thread.join(timeout_s)
        if thread.is_alive():
            self.disabled_reason = "langfuse flush timed out"


def _construct(cls: type, host: str, public_key: str, secret_key: str) -> Any:
    params = inspect.signature(cls.__init__).parameters
    kwargs: dict[str, Any] = {"public_key": public_key, "secret_key": secret_key}
    if "base_url" in params:
        kwargs["base_url"] = host
    elif "host" in params:
        kwargs["host"] = host
    else:
        # Unknown generation: try the documented env name as host.
        kwargs["host"] = host
    return cls(**kwargs)
