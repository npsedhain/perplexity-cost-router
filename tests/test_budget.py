from router.budget import BudgetGuard, Reserve


def test_reserve_stops_before_the_cap_and_does_not_start_the_call():
    guard = BudgetGuard(max_spend_usd=0.5, already_spent=0.0)
    assert guard.reserve(0.6, wait_s=5) is Reserve.STOPPED
    assert guard.spent == 0.0
    assert guard.reserved == 0.0
    assert "exceed" in (guard.stop_reason or "")


def test_in_flight_reservation_waits_instead_of_stopping():
    guard = BudgetGuard(max_spend_usd=1.0)
    assert guard.try_reserve(0.6) is Reserve.RESERVED
    assert guard.try_reserve(0.6) is Reserve.TIMED_OUT
    assert guard.stopped is False
    guard.reconcile(0.6, 0.6)
    assert guard.try_reserve(0.6) is Reserve.STOPPED


def test_actual_cost_below_the_estimate_frees_the_rest_of_the_cap():
    guard = BudgetGuard(max_spend_usd=1.0)
    assert guard.try_reserve(0.8) is Reserve.RESERVED
    guard.reconcile(0.8, 0.2)
    assert guard.spent == 0.2
    assert guard.reserved == 0.0
    assert guard.try_reserve(0.7) is Reserve.RESERVED


def test_recorded_spend_already_over_the_cap_stops_immediately():
    guard = BudgetGuard(max_spend_usd=1.0, already_spent=1.0)
    assert guard.reserve(0.01, wait_s=1) is Reserve.STOPPED


def test_zero_cost_calls_do_not_consume_the_cap():
    guard = BudgetGuard(max_spend_usd=0.0)
    assert guard.try_reserve(0.0) is Reserve.RESERVED
    guard.reconcile(0.0, 0.0)
    assert guard.spent == 0.0
    assert guard.stopped is False
