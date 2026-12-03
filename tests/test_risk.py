from datetime import date
from decimal import Decimal as D

import pytest

from bondengine.bond import Bond
from bondengine.numeric import BP
from bondengine.pricing import dirty_price
from bondengine.risk import price_shift_estimate, risk_metrics

H = D("1e-6")


@pytest.mark.parametrize("y", ["0.01", "0.05", "0.0725", "0.15"])
def test_modified_duration_matches_finite_difference(bond10y, settle, y):
    m = risk_metrics(bond10y, settle, D(y))
    fd = (dirty_price(bond10y, settle, D(y) - H)
          - dirty_price(bond10y, settle, D(y) + H)) / (2 * H) / m.dirty
    assert abs(fd - m.modified_duration) < D("1e-8")


@pytest.mark.parametrize("y", ["0.01", "0.05", "0.0725"])
def test_convexity_matches_finite_difference(bond10y, settle, y):
    m = risk_metrics(bond10y, settle, D(y))
    up = dirty_price(bond10y, settle, D(y) + H)
    dn = dirty_price(bond10y, settle, D(y) - H)
    fd = (up - 2 * m.dirty + dn) / (H * H) / m.dirty
    assert abs(fd - m.convexity) < D("1e-6")


def test_dv01_is_duration_times_price(bond10y, settle):
    m = risk_metrics(bond10y, settle, D("0.06"))
    assert abs(m.dv01 - m.modified_duration * m.dirty * BP) < D("1e-20")


def test_zero_coupon_duration_is_time_to_maturity():
    b = Bond("Z", date(2024, 1, 15), date(2034, 1, 15), D("0"), 2)
    m = risk_metrics(b, date(2026, 1, 15), D("0.06"))
    assert abs(m.macaulay_duration - D(8)) < D("1e-20")
    assert abs(m.modified_duration - D(8) / D("1.03")) < D("1e-20")


def test_second_order_estimate_beats_first_order(bond10y, settle):
    m = risk_metrics(bond10y, settle, D("0.07"))
    dy = D("0.0025")
    actual = dirty_price(bond10y, settle, D("0.0725")) - m.dirty
    est = price_shift_estimate(m, dy)
    first_order = -m.modified_duration * m.dirty * dy
    assert abs(est - actual) < abs(first_order - actual)


def test_convexity_positive(bond10y, settle):
    assert risk_metrics(bond10y, settle, D("0.05")).convexity > 0
