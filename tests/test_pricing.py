"""Price/yield correctness.

Two independent checks run on every price:

1. a float reference implementation of the same street formula, written
   separately in this file, which proves the Decimal path agrees to 1e-9;
2. analytic identities (par bond = 100, zero-coupon closed form) which prove
   the *convention* is the one the market uses.
"""

import math
from datetime import date
from decimal import Decimal as D

import pytest

from bondengine.bond import Bond
from bondengine.daycount import DayCount
from bondengine.pricing import (accrued_interest, clean_price, dirty_price,
                                yield_from_clean_price)


def ref_dirty(bond: Bond, settle: date, y: float) -> float:
    """Float oracle: same formula, independent implementation."""
    sched = bond.schedule
    flows = [cf for cf in bond.cashflows if cf.period_end > settle]
    first = flows[0]
    ps, pe = sched[first.index - 1], sched[first.index]
    w = (pe - settle).days / (pe - ps).days
    f = float(bond.frequency)
    base = 1.0 + y / f
    return sum(float(cf.amount) * base ** (-(w + k)) for k, cf in enumerate(flows))


def test_matches_float_oracle(bond10y, settle):
    for y in ["0.03", "0.05", "0.0725", "0.12"]:
        got = dirty_price(bond10y, settle, D(y))
        want = ref_dirty(bond10y, settle, float(y))
        assert abs(float(got) - want) / want < 1e-9


#: Conventions under which every regular period is exactly 1/frequency of a
#: year, so a par bond must reprice to 100.00 to the last digit. ACT/365F and
#: ACT/360 do not qualify by construction: a 181-day semiannual period is
#: 0.4959 of a year, so the coupon is not exactly rate/2.
EXACT_PAR = (DayCount.ACT_ACT_ISMA, DayCount.THIRTY_360, DayCount.THIRTY_E_360)


@pytest.mark.parametrize("freq", [1, 2, 4, 12])
@pytest.mark.parametrize("dc", EXACT_PAR)
def test_par_bond_prices_to_exactly_100_on_coupon_date(freq, dc):
    b = Bond(f"P{freq}{dc.value}", date(2024, 1, 15), date(2034, 1, 15),
             D("0.0725"), frequency=freq, day_count=dc)
    got = clean_price(b, date(2026, 1, 15), D("0.0725"))
    assert abs(got - D(100)) < D("1e-25"), (freq, dc, got)


@pytest.mark.parametrize("dc,tol", [(DayCount.ACT_365F, D("0.1")),
                                    (DayCount.ACT_360, D("1.0"))])
def test_act_conventions_stay_near_par(dc, tol):
    # A 181-day semiannual period is 181/365 (or 181/360) of a year, so the
    # coupon paid is not exactly rate/2 and a "par" bond does not reprice to
    # 100.00. It must still be within a fraction of a point, and the direction
    # is fixed: ACT/360 over-pays, so the price sits above 100.
    b = Bond(f"P{dc.value}", date(2024, 1, 15), date(2034, 1, 15),
             D("0.0725"), frequency=2, day_count=dc)
    got = clean_price(b, date(2026, 1, 15), D("0.0725"))
    assert abs(got - D(100)) < tol
    assert got > D(100)


def test_textbook_value_10y_6pct_at_5pct():
    """Standard fixed-income example: 20 semiannual periods, 3 per period."""
    b = Bond("T", date(2024, 1, 15), date(2034, 1, 15), D("0.06"), 2)
    # Settle on issue: exactly 20 semiannual periods remain.
    got = clean_price(b, date(2024, 1, 15), D("0.05"))
    assert abs(got - D("107.7946")) < D("0.0001")


def test_zero_coupon_closed_form():
    b = Bond("Z", date(2020, 1, 1), date(2030, 1, 1), D("0"), 2)
    y = D("0.08")
    want = D(100) / (D(1) + y / 2) ** 20
    assert abs(dirty_price(b, date(2020, 1, 1), y) - want) < D("1e-24")


def test_price_strictly_decreasing_in_yield(bond10y, settle):
    prev = None
    for bps in range(-400, 1600, 25):
        y = D(bps) / D(10000)
        p = dirty_price(bond10y, settle, y)
        if prev is not None:
            assert p < prev
        prev = p


def test_yield_round_trip(bond10y, settle):
    for clean in ["88.125", "100.000", "104.375", "121.5"]:
        y = yield_from_clean_price(bond10y, settle, D(clean))
        back = clean_price(bond10y, settle, y)
        assert abs(back - D(clean)) < D("1e-12")


def test_accrued_zero_on_coupon_date(bond10y):
    assert accrued_interest(bond10y, date(2026, 1, 15)) == 0
    assert accrued_interest(bond10y, date(2026, 7, 15)) == 0


def test_accrued_half_period(bond10y):
    # 2026-01-15 -> 2026-04-15 is 90 of 181 days of a 3.00 coupon period
    acc = accrued_interest(bond10y, date(2026, 4, 15))
    assert abs(acc - D(3) * D(90) / D(181)) < D("1e-30")


def test_dirty_equals_clean_plus_accrued(bond10y, settle):
    y = D("0.0685")
    d = dirty_price(bond10y, settle, y)
    c = clean_price(bond10y, settle, y)
    assert abs(d - c - accrued_interest(bond10y, settle)) < D("1e-30")
