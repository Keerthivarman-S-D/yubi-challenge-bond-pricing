from datetime import date

import pytest

from bondengine.numeric import ValuationError
from bondengine.schedule import add_months, coupon_dates, is_month_end


@pytest.mark.parametrize("freq", [1, 2, 4, 12])
def test_schedule_invariants(freq):
    issue, maturity = date(2024, 1, 15), date(2034, 1, 15)
    dates = coupon_dates(issue, maturity, freq)
    assert dates[0] == issue
    assert dates[-1] == maturity
    assert all(a < b for a, b in zip(dates, dates[1:]))
    months = 12 // freq
    for a, b in zip(dates[1:], dates[2:]):
        assert add_months(a, months) == b


def test_eom_rule_pins_to_month_end():
    dates = coupon_dates(date(2024, 1, 31), date(2034, 1, 31), 2, eom=True)
    assert all(is_month_end(d) for d in dates)


def test_no_eom_rule_clamps_short_months():
    # Generated backward from 2034-02-28, so interior dates keep day 28 and the
    # leap-day issue date becomes the (short) front stub.
    dates = coupon_dates(date(2024, 2, 29), date(2034, 2, 28), 2)
    assert dates[-1] == date(2034, 2, 28)
    assert dates[1] == date(2024, 8, 28)


def test_front_stub_is_retained():
    # 4-month first period, then regular semiannuals to maturity
    dates = coupon_dates(date(2024, 3, 15), date(2034, 1, 15), 2)
    assert dates[0] == date(2024, 3, 15)
    assert dates[1] == date(2024, 7, 15)


def test_single_period_bond():
    dates = coupon_dates(date(2026, 3, 1), date(2026, 9, 1), 2)
    assert dates == (date(2026, 3, 1), date(2026, 9, 1))


@pytest.mark.parametrize("freq", [3, 5, 0, -2])
def test_bad_frequency_rejected(freq):
    with pytest.raises(ValuationError):
        coupon_dates(date(2024, 1, 1), date(2030, 1, 1), freq)


def test_maturity_before_issue_rejected():
    with pytest.raises(ValuationError):
        coupon_dates(date(2030, 1, 1), date(2024, 1, 1), 2)


def test_add_months_leap_clamp():
    assert add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert add_months(date(2023, 1, 31), 1) == date(2023, 2, 28)
