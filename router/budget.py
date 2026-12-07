"""Hard spend guard.

The guard sums recorded cost and refuses to start a call whose reservation
would push spent + in-flight reservations over ``max_spend_usd``.

The reservation is the mean observed cost of the same endpoint, model, code
mode, and needs_search flag, once any such row exists. Otherwise it is the
config planning estimate. A high planning estimate therefore does not block a
cell whose siblings have already come back far cheaper. After the call,
``reconcile`` drops the reservation and adds the observed cost, including any
cost a failed retry actually reported. The API does not quote a price up front,
so a cell that returns above the reservation can push the total over the cap;
later cells then stop.

HTTP errors are not documented to include ``usage.cost``. A timed-out request
may have been billed without a figure we can add. The guard only sums costs it
was given.

In-flight reservations can block a call that would fit once those calls
reconcile. ``reserve`` waits for that, and stops only when the spent total
plus this estimate exceeds the cap even with nothing in flight.
"""

from __future__ import annotations

import threading
from collections import defaultdict
from enum import Enum
from typing import Any

# A millionth of a dollar. Stops float dust from tripping the cap, and still
# catches anything a person would call an overrun.
_EPS = 1e-6


class Reserve(Enum):
    RESERVED = "reserved"
    STOPPED = "stopped"
    TIMED_OUT = "timed_out"


class BudgetGuard:
    def __init__(self, max_spend_usd: float, already_spent: float = 0.0):
        if max_spend_usd < 0:
            raise ValueError("max_spend_usd must be >= 0")
        self.max_spend_usd = float(max_spend_usd)
        self.spent = float(already_spent)
        self.reserved = 0.0
        self.stopped = self.spent > self.max_spend_usd + _EPS
        self.stop_reason: str | None = None
        if self.stopped:
            self.stop_reason = (
                f"recorded spend {self.spent:.6f} USD is already above max {self.max_spend_usd:.6f} USD"
            )
        self._lock = threading.Lock()
        self._cv = threading.Condition(self._lock)

    def try_reserve(self, estimate: float) -> Reserve:
        with self._lock:
            decision = self._decide(estimate)
            if decision is Reserve.RESERVED:
                self.reserved += estimate
            return decision

    def reserve(self, estimate: float, wait_s: float) -> Reserve:
        """Block while other calls hold the headroom this estimate needs."""

        import time

        deadline = time.monotonic() + max(wait_s, 0.0)
        with self._cv:
            while True:
                decision = self._decide(estimate)
                if decision is Reserve.RESERVED:
                    self.reserved += estimate
                    return Reserve.RESERVED
                if decision is Reserve.STOPPED:
                    return Reserve.STOPPED
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return Reserve.TIMED_OUT
                self._cv.wait(remaining)

    def reconcile(self, estimate: float, actual: float | None) -> None:
        with self._cv:
            self.reserved = max(0.0, self.reserved - float(estimate))
            if actual is not None and actual > 0:
                self.spent += float(actual)
            if self.spent > self.max_spend_usd + _EPS:
                self.stopped = True
                self.stop_reason = (
                    f"recorded spend {self.spent:.6f} USD exceeded max {self.max_spend_usd:.6f} USD"
                )
            self._cv.notify_all()

    def _decide(self, estimate: float) -> Reserve:
        """Caller holds the lock. Does not mutate the reservation."""

        estimate = float(estimate)
        if self.stopped:
            return Reserve.STOPPED
        if self.spent + estimate > self.max_spend_usd + _EPS:
            self.stopped = True
            self.stop_reason = (
                f"next call estimate {estimate:.6f} USD plus spent {self.spent:.6f} USD "
                f"would exceed max {self.max_spend_usd:.6f} USD"
            )
            self._cv.notify_all()
            return Reserve.STOPPED
        if self.spent + self.reserved + estimate > self.max_spend_usd + _EPS:
            return Reserve.TIMED_OUT
        return Reserve.RESERVED


class ObservedCosts:
    """Mean billed cost for one endpoint × model × code mode × needs_search.

    ``needs_search`` is part of the key because a no-search call and a search
    call on the same model and code mode are not the same price. The pilot's
    grok-4.7 code-mode-off rows were about $0.002 without search and $0.02–$0.04
    with search.
    """

    def __init__(self, rows: list[dict[str, Any]] | None = None):
        self._lock = threading.Lock()
        self._values: dict[tuple, list[float]] = defaultdict(list)
        for row in rows or []:
            self.add(
                row.get("endpoint"),
                row.get("model"),
                row.get("code_mode"),
                row.get("needs_search"),
                row.get("cost_usd"),
            )

    @staticmethod
    def key(endpoint: object, model: object, code_mode: object, needs_search: object) -> tuple:
        return (str(endpoint), str(model), bool(code_mode), bool(needs_search))

    def mean(self, endpoint: object, model: object, code_mode: object, needs_search: object) -> float | None:
        with self._lock:
            values = self._values.get(self.key(endpoint, model, code_mode, needs_search))
            if not values:
                return None
            return sum(values) / len(values)

    def add(
        self,
        endpoint: object,
        model: object,
        code_mode: object,
        needs_search: object,
        cost: float | None,
    ) -> None:
        if cost is None or endpoint is None or model is None:
            return
        with self._lock:
            self._values[self.key(endpoint, model, code_mode, needs_search)].append(float(cost))


def reservation_usd(observed: ObservedCosts, *, endpoint, model, code_mode, needs_search, config_estimate: float) -> float:
    """Observed mean for this arm, or the config estimate when nothing has been seen."""

    mean = observed.mean(endpoint, model, code_mode, needs_search)
    if mean is None:
        return float(config_estimate)
    return mean
