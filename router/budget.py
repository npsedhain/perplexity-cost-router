"""Hard spend guard.

The guard sums recorded ``total_cost`` (or the labeled fallback) and refuses to
start a call whose reservation would push spent + in-flight reservations over
``max_spend_usd``.

A reservation uses the planning estimate. After the call, ``reconcile`` releases
the reservation and adds the actual cost. If the actual cost is higher than the
estimate, a later call is stopped, but the call that already returned is kept:
the API does not quote the price up front.

HTTP errors are not documented to include ``usage.cost``. A timed-out request
may have been billed without a figure we can add. The guard only sums costs it
was given.

In-flight reservations can block a call that would fit once those calls
reconcile. ``reserve`` waits for that, and stops only when the spent total
plus this estimate exceeds the cap even with nothing in flight.
"""

from __future__ import annotations

import threading
from enum import Enum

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
