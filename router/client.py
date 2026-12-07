"""httpx client. Retries 408/429/5xx and transport errors. Does not log the API key."""

from __future__ import annotations

import json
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

    def post_json(self, url: str, body: dict[str, Any]) -> ApiCallResult:
        last_error = "request was not sent"
        attempts = self._max_retries + 1
        for attempt in range(1, attempts + 1):
            started = time.perf_counter()
            try:
                response = self._http.post(url, headers=self._headers(), json=body)
            except httpx.TimeoutException as exc:
                last_error = f"timeout: {exc.__class__.__name__}"
                if attempt < attempts:
                    self._sleep(self._delay(attempt, None))
                    continue
                return ApiCallResult(False, None, None, last_error, _ms(started), attempt)
            except httpx.TransportError as exc:
                last_error = f"transport: {exc.__class__.__name__}"
                if attempt < attempts:
                    self._sleep(self._delay(attempt, None))
                    continue
                return ApiCallResult(False, None, None, last_error, _ms(started), attempt)

            payload = _json_object(response)
            latency_ms = _ms(started)
            if response.status_code in RETRY_STATUSES and attempt < attempts:
                last_error = _http_error(response.status_code, payload, response.text)
                self._sleep(self._delay(attempt, response))
                continue
            if response.status_code >= 400:
                return ApiCallResult(
                    False,
                    response.status_code,
                    payload,
                    _http_error(response.status_code, payload, response.text),
                    latency_ms,
                    attempt,
                )
            if payload is None:
                return ApiCallResult(
                    False,
                    response.status_code,
                    None,
                    f"HTTP {response.status_code}: response JSON was not an object",
                    latency_ms,
                    attempt,
                )
            return ApiCallResult(True, response.status_code, payload, None, latency_ms, attempt)
        return ApiCallResult(False, None, None, last_error, 0.0, attempts)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    def _delay(self, attempt: int, response: httpx.Response | None) -> float:
        if response is not None and response.status_code == 429:
            retry_after = response.headers.get("Retry-After", "")
            if retry_after.isdigit():
                return min(float(retry_after), 60.0)
        return min(self._backoff_s * (2 ** (attempt - 1)), 30.0)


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


def _http_error(status_code: int, payload: dict[str, Any] | None, text: str) -> str:
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict) and error.get("message"):
            return f"HTTP {status_code}: {error['message']}"
        if isinstance(error, str):
            return f"HTTP {status_code}: {error}"
    snippet = " ".join(text.split())[:300]
    return f"HTTP {status_code}: {snippet}" if snippet else f"HTTP {status_code}"
