from datetime import date
from decimal import Decimal as D

import pytest

from bondengine.bond import Bond
from bondengine.curve import CurvePoint, bootstrap_zero_curve
from bondengine.daycount import DayCount
from bondengine.engine import PricingEngine
from bondengine.numeric import ValuationError
from bondengine.pricing import (accrued_interest, clean_price, dirty_price,
                                yield_from_clean_price)
from bondengine.risk import risk_metrics


def test_settlement_one_day_before_maturity():
    b = Bond("S", date(2026, 1, 15), date(2026, 12, 3), D("0.06"), 2)
    p = dirty_price(b, date(2026, 12, 2), D("0.06"))
    assert abs(p - D(100) - D("0.06") * D(100) / 2 * D(322) / D(365)) < D("1")


def test_settlement_equals_issue():
    b = Bond("S", date(2026, 12, 3), date(2036, 12, 3), D("0.07"), 2)
    assert accrued_interest(b, date(2026, 12, 3)) == 0
    assert abs(clean_price(b, date(2026, 12, 3), D("0.07")) - D(100)) < D("1e-25")


def test_settlement_on_or_after_maturity_raises():
    b = Bond("S", date(2026, 1, 15), date(2036, 1, 15), D("0.07"), 2)
    for bad in (date(2036, 1, 15), date(2037, 1, 1)):
        with pytest.raises(ValuationError):
            dirty_price(b, bad, D("0.07"))


def test_settlement_before_issue_raises():
    b = Bond("S", date(2026, 1, 15), date(2036, 1, 15), D("0.07"), 2)
    with pytest.raises(ValuationError):
        accrued_interest(b, date(2020, 1, 1))


def test_negative_yield_is_priced_and_invertible():
    b = Bond("N", date(2024, 1, 15), date(2034, 1, 15), D("0.01"), 2)
    y = D("-0.005")
    p = dirty_price(b, date(2026, 12, 3), y)
    assert p > D(100)
    assert abs(yield_from_clean_price(b, date(2026, 12, 3),
                                      p - accrued_interest(b, date(2026, 12, 3))) - y) < D("1e-18")


def test_very_high_yield():
    b = Bond("H", date(2024, 1, 15), date(2034, 1, 15), D("0.06"), 2)
    y = D("0.35")
    p = clean_price(b, date(2026, 12, 3), y)
    assert D(0) < p < D(100)


def test_discount_rate_at_domain_edge_raises():
    b = Bond("E", date(2024, 1, 15), date(2034, 1, 15), D("0.06"), 2)
    with pytest.raises(ValuationError):
        dirty_price(b, date(2026, 12, 3), D("-2"))


def test_fifty_year_bond():
    b = Bond("L", date(2026, 12, 3), date(2076, 12, 3), D("0.055"), 2)
    q = PricingEngine().quote(b, date(2026, 12, 3), ytm=D("0.06"))
    assert q.clean_price < D(100)
    assert q.modified_duration > D(14)


def test_leap_day_maturity():
    b = Bond("F", date(2024, 2, 29), date(2036, 2, 29), D("0.065"), 2, eom_rule=True)
    assert b.schedule[-1] == date(2036, 2, 29)
    assert all(d.day == 29 or d.day == 28 or d.day == 31 for d in b.schedule)
    PricingEngine().quote(b, date(2026, 12, 3), ytm=D("0.07"))


def test_front_stub_pricing_uses_actual_coupon():
    b = Bond("FS", date(2024, 3, 15), date(2034, 1, 15), D("0.06"), 2)
    first = b.cashflows[0]
    # 4 months of accrual on ACT/ACT at 6% is ~4/12 of a year, i.e. ~2.00,
    # not the 3.00 a naive 1/frequency-per-period rule would charge.
    assert abs(first.coupon - D("2")) < D("0.02")
    assert first.coupon < D("2.5")


def test_all_day_counts_price_a_plain_bond():
    for dc in DayCount:
        b = Bond(f"D{dc.value}", date(2024, 1, 15), date(2034, 1, 15),
                 D("0.06"), 2, dc)
        p = clean_price(b, date(2026, 12, 3), D("0.065"))
        assert D(80) < p < D(120)


def test_zero_coupon_has_zero_accrued():
    b = Bond("Z", date(2020, 1, 1), date(2030, 1, 1), D("0"), 2)
    assert accrued_interest(b, date(2026, 12, 3)) == 0


def test_curve_extrapolates_beyond_last_anchor():
    c = bootstrap_zero_curve(date(2026, 12, 3),
                             [CurvePoint(date(2031, 12, 3), D("0.07"))])
    far = c.df(date(2060, 12, 3))
    # Flat-DF extrapolation: no rate information past the last anchor, so the
    # discount factor is held, never extended upward.
    assert D(0) < far <= c.df(date(2031, 12, 3))


def test_invalid_bond_definitions_rejected():
    with pytest.raises(ValuationError):
        Bond("X", date(2030, 1, 1), date(2024, 1, 1), D("0.05"))
    with pytest.raises(ValuationError):
        Bond("X", date(2024, 1, 1), date(2030, 1, 1), D("-0.01"))
    with pytest.raises(ValuationError):
        Bond("X", date(2024, 1, 1), date(2030, 1, 1), D("0.05"), frequency=7)
    with pytest.raises(ValuationError):
        Bond("X", date(2024, 1, 1), date(2030, 1, 1), D("0.05"), face=D(0))


def test_risk_metrics_domain_guard():
    b = Bond("E", date(2024, 1, 15), date(2034, 1, 15), D("0.06"), 2)
    with pytest.raises(ValueError):
        risk_metrics(b, date(2026, 12, 3), D("-3"))
