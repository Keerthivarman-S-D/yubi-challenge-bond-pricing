"""System-level invariants: determinism, precision discipline, conservation."""

import re
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest

from bondengine.bond import Bond
from bondengine.daycount import DayCount, year_fraction
from bondengine.engine import PricingEngine
from bondengine.numeric import PRECISION, ctx
from bondengine.pricing import dirty_price, flows_from_settlement

SRC = Path(__file__).resolve().parents[1] / "src" / "bondengine"
PRICING_PATH = ["numeric.py", "daycount.py", "schedule.py", "bond.py",
                "pricing.py", "risk.py", "curve.py", "engine.py"]


@pytest.mark.parametrize("name", PRICING_PATH)
def test_no_binary_float_in_pricing_path(name):
    """Determinism is only credible if nothing touches a C double."""
    text = (SRC / name).read_text()
    assert "float(" not in text, f"{name} casts to float"
    assert "import math" not in text, f"{name} imports math"
    assert "numpy" not in text, f"{name} imports numpy"


def test_decimal_context_is_pinned():
    assert PRECISION >= 34
    with ctx() as c:
        assert c.prec == PRECISION


def test_repeated_pricing_is_bit_identical(bond10y, settle):
    e = PricingEngine()
    a = e.quote(bond10y, settle, ytm=D("0.0715"))
    b = e.quote(bond10y, settle, ytm=D("0.0715"))
    assert a == b
    assert str(a.dirty_price) == str(b.dirty_price)


def test_price_equals_sum_of_discounted_cashflows(bond10y, settle):
    y = D("0.0685")
    flows, w = flows_from_settlement(bond10y, settle)
    f = D(bond10y.frequency)
    manual = sum(cf.amount * (D(1) + y / f) ** (-(w + k))
                 for k, cf in enumerate(flows))
    assert abs(dirty_price(bond10y, settle, y) - manual) < D("1e-20")


def test_schedule_year_fractions_sum_to_total(bond10y):
    sched = bond10y.schedule
    parts = sum(year_fraction(bond10y.day_count, a, b, coupon_dates=sched,
                              frequency=bond10y.frequency)
                for a, b in zip(sched, sched[1:]))
    whole = year_fraction(bond10y.day_count, sched[0], sched[-1],
                          coupon_dates=sched, frequency=bond10y.frequency)
    assert abs(parts - whole) < D("1e-30")


def test_coupons_reconstruct_face_worth_of_coupon(bond10y):
    total = sum(cf.coupon for cf in bond10y.cashflows)
    assert abs(total - D("60")) < D("1e-20")


def test_quote_fields_are_internally_consistent(bond10y, settle):
    q = PricingEngine().quote(bond10y, settle, clean=D("101.25"))
    assert abs(q.dirty_price - q.clean_price - q.accrued) < D("1e-6")
    assert q.dv01 > 0
    assert q.convexity > 0
    assert q.modified_duration < q.macaulay_duration
