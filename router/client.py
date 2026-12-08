"""httpx client. Retries 408/429/5xx and transport errors. Does not log the API key."""

from __future__ import annotations

import json
import random
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

import httpx

RETRY_STATUSES = {408, 429, 500, 502, 503, 504}


@dataclass
class ApiCallResult:
    ok: bool
    status_code: int | None
    body: dict[str, Any] | None
    error: str | None
    latency_ms: float
    attempts: int
    # One entry per failed try before the attempt that produced this result.
    retries: list[dict[str, Any]]


class PerplexityClient:
    def __init__(
        self,
        api_key: str,
        *,
        max_retries: int,
        backoff_s: float,
        http: httpx.Client,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self._api_key = api_key
        self._max_retries = max_retries
        self._backoff_s = backoff_s
        self._http = http
        self._sleep = sleep

    def post_json(self, url: str, body: dict[str, Any], deadline: float | None = None) -> ApiCallResult:
        """POST one cell. ``deadline`` is a ``time.monotonic`` instant for the whole cell.

        The httpx client timeout is an idle limit between socket operations. A
        body that trickles, or a transport that never returns, does not hit it.
        Each attempt therefore runs on a daemon thread and is abandoned when
        the deadline passes. Backoff sleeps are cut to the time remaining.
        """

        last_error = "request was not sent"
        retries: list[dict[str, Any]] = []
        attempts = self._max_retries + 1
        for attempt in range(1, attempts + 1):
            left = _remaining(deadline)
            if left is not None and left <= 0:
                return ApiCallResult(False, None, None, "cell deadline exceeded", 0.0, attempt, retries)
            started = time.perf_counter()
            outcome = self._post_bounded(url, body, left)
            if outcome is None:
                last_error = "cell deadline exceeded"
                retries.append(_retry(attempt, None, last_error, None))
                return ApiCallResult(False, None, None, last_error, _ms(started), attempt, retries)
            if isinstance(outcome, BaseException):
                if isinstance(outcome, httpx.TimeoutException):
                    last_error = f"timeout: {outcome.__class__.__name__}"
                elif isinstance(outcome, httpx.TransportError):
                    last_error = f"transport: {outcome.__class__.__name__}"
                else:
                    last_error = f"{outcome.__class__.__name__}: {outcome}"
                if attempt < attempts and _sleep_within(self, attempt, None, deadline):
                    retries.append(_retry(attempt, None, last_error, None))
                    continue
                return ApiCallResult(False, None, None, last_error, _ms(started), attempt, retries)
            response = outcome
            payload = _json_object(response)
            latency_ms = _ms(started)
            if response.status_code in RETRY_STATUSES and attempt < attempts:
                last_error = _http_error(response.status_code, payload, response.text)
                retries.append(_retry(attempt, response.status_code, last_error, payload))
                if not _sleep_within(self, attempt, response, deadline):
                    return ApiCallResult(False, response.status_code, payload, "cell deadline exceeded", latency_ms, attempt, retries)
                continue
            if response.status_code >= 400:
                return ApiCallResult(
                    False,
                    response.status_code,
                    payload,
                    _http_error(response.status_code, payload, response.text),
                    latency_ms,
                    attempt,
                    retries,
                )
            if payload is None:
                return ApiCallResult(
                    False,
                    response.status_code,
                    None,
                    f"HTTP {response.status_code}: response JSON was not an object",
                    latency_ms,
                    attempt,
                    retries,
                )
            return ApiCallResult(True, response.status_code, payload, None, latency_ms, attempt, retries)
        return ApiCallResult(False, None, None, last_error, 0.0, attempts, retries)

    def _post_bounded(self, url: str, body: dict[str, Any], timeout_s: float | None) -> httpx.Response | BaseException | None:
        """Return the response, an exception, or None if the deadline elapsed."""

        box: dict[str, httpx.Response | BaseException] = {}

        def run() -> None:
            try:
                box["value"] = self._http.post(url, headers=self._headers(), json=body)
            except BaseException as exc:  # noqa: BLE001 — the caller records it and moves on
                box["value"] = exc

        thread = threading.Thread(target=run, name="perplexity-post", daemon=True)
        thread.start()
        thread.join(timeout_s)
        if thread.is_alive():
            return None
        return box.get("value")

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    def _delay(self, attempt: int, response: httpx.Response | None) -> float:
        """Wait at least Retry-After on 429, otherwise exponential backoff, plus jitter.

        Jitter is uniform on [0, 1] second and is added on top of the base, so a
        Retry-After of 7s never waits less than 7s. The calibration run at
        concurrency 2 produced 107 HTTP 429s; the default concurrency is now 1.
        """

        base = min(self._backoff_s * (2 ** (attempt - 1)), 30.0)
        if response is not None and response.status_code == 429:
            raw = response.headers.get("Retry-After", "").strip()
            try:
                base = min(max(float(raw), 0.0), 60.0)
            except ValueError:
                pass
        jitter = random.uniform(0.0, 1.0)
        return min(base + jitter, 60.0)


def _remaining(deadline: float | None) -> float | None:
    if deadline is None:
        return None
    return deadline - time.monotonic()


def _sleep_within(client: PerplexityClient, attempt: int, response: httpx.Response | None, deadline: float | None) -> bool:
    """Sleep for backoff, but not past ``deadline``. False means the cell is out of time."""

    delay = client._delay(attempt, response)
    left = _remaining(deadline)
    if left is not None:
        if left <= 0:
            return False
        delay = min(delay, left)
    if delay > 0:
        client._sleep(delay)
    return _remaining(deadline) is None or _remaining(deadline) > 0


def _ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000


def _json_object(response: httpx.Response) -> dict[str, Any] | None:
    try:
        payload = response.json()
    except json.JSONDecodeError:
        return None
    if isinstance(payload, dict):
        return payload
    return None


def _retry(attempt: int, status_code: int | None, reason: str, body: dict[str, Any] | None) -> dict[str, Any]:
    """What a failed try reported. Usage is copied only when the body has it.

    HTTP error bodies are not documented to include ``usage``. When they do,
    ``cost_usd`` is ``usage.cost.total_cost`` and the token fields use the
    Agent names, falling back to the Orchestrator prompt/completion names.
    """

    usage = body.get("usage") if isinstance(body, dict) and isinstance(body.get("usage"), dict) else {}
    cost = None
    cost_obj = usage.get("cost") if isinstance(usage.get("cost"), dict) else None
    if cost_obj is not None and cost_obj.get("total_cost") is not None:
        try:
            cost = float(cost_obj["total_cost"])
        except (TypeError, ValueError):
            cost = None
    return {
        "attempt": attempt,
        "status_code": status_code,
        "reason": reason,
        "cost_usd": cost,
        "input_tokens": _as_int(usage.get("input_tokens", usage.get("prompt_tokens"))),
        "output_tokens": _as_int(usage.get("output_tokens", usage.get("completion_tokens"))),
        "total_tokens": _as_int(usage.get("total_tokens")),
    }


def _as_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _http_error(status_code: int, payload: dict[str, Any] | None, text: str) -> str:
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict) and error.get("message"):
            return f"HTTP {status_code}: {error['message']}"
        if isinstance(error, str):
            return f"HTTP {status_code}: {error}"
    snippet = " ".join(text.split())[:300]
    return f"HTTP {status_code}: {snippet}" if snippet else f"HTTP {status_code}"
