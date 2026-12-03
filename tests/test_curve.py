from datetime import date
from decimal import Decimal as D

import pytest

from bondengine.bond import Bond
from bondengine.curve import (CurvePoint, ZeroCurve, bootstrap_zero_curve,
                              key_rate_durations, par_yield_from_curve,
                              price_off_curve, z_spread)
from bondengine.numeric import BP, ValuationError

CURVE_DATE = date(2026, 12, 3)
POINTS = [
    CurvePoint(date(2027, 12, 3), D("0.06850")),
    CurvePoint(date(2029, 12, 3), D("0.07000")),
    CurvePoint(date(2031, 12, 3), D("0.07120")),
    CurvePoint(date(2036, 12, 3), D("0.07250")),
    CurvePoint(date(2046, 12, 3), D("0.07350")),
]


@pytest.fixture
def curve():
    return bootstrap_zero_curve(CURVE_DATE, POINTS)


@pytest.mark.parametrize("interp", ["loglinear_df", "linear_zero"])
def test_bootstrap_reprices_every_par_input(interp):
    c = bootstrap_zero_curve(CURVE_DATE, POINTS, interp)
    for p in POINTS:
        out = par_yield_from_curve(c, p.maturity, p.frequency)
        assert abs(out - p.par_yield) < D("1e-20"), (p.maturity, out)


def test_curve_starts_at_par(curve):
    assert curve.df(CURVE_DATE) == 1
    assert curve.df(date(2026, 12, 2)) == 1


def test_discount_factors_monotone(curve):
    dfs = [curve.df(p.maturity) for p in POINTS]
    assert all(a > b for a, b in zip(dfs, dfs[1:]))
    assert dfs[-1] > 0


def test_zero_rates_positive_and_ordered(curve):
    zs = [curve.zero_rate(p.maturity) for p in POINTS]
    assert all(z > 0 for z in zs)
    assert zs[-1] > zs[0]


def test_forward_rates_positive(curve):
    for a, b in zip(POINTS, POINTS[1:]):
        assert curve.forward_rate(a.maturity, b.maturity) > 0


def test_curve_priced_bond_has_zero_spread(curve):
    b = Bond("C", date(2028, 6, 30), date(2038, 6, 30), D("0.0725"), 2)
    px = price_off_curve(b, CURVE_DATE, curve)
    assert abs(z_spread(b, CURVE_DATE, curve, px)) < D("1e-18")


def test_z_spread_recovers_a_known_shift(curve):
    b = Bond("C", date(2028, 6, 30), date(2038, 6, 30), D("0.0725"), 2)
    base = price_off_curve(b, CURVE_DATE, curve)
    shifted = sum(cf.amount * curve.df(cf.period_end)
                  * (-D("0.005") * D((cf.period_end - CURVE_DATE).days) / D(365)).exp()
                  for cf in b.cashflows if cf.period_end > CURVE_DATE)
    assert abs(z_spread(b, CURVE_DATE, curve, shifted) - D("0.005")) < D("1e-20")
    assert base > shifted


def test_key_rates_sum_to_parallel_duration(curve):
    b = Bond("K", date(2028, 6, 30), date(2038, 6, 30), D("0.0725"), 2)
    krd = sum(k for _, k in key_rate_durations(b, CURVE_DATE, curve))
    p0 = price_off_curve(b, CURVE_DATE, curve)
    up = ZeroCurve(CURVE_DATE, curve.tenors,
                   [z + BP for z in curve.zero_rates], curve.interp)
    dn = ZeroCurve(CURVE_DATE, curve.tenors,
                   [z - BP for z in curve.zero_rates], curve.interp)
    parallel = -(price_off_curve(b, CURVE_DATE, up)
                 - price_off_curve(b, CURVE_DATE, dn)) / (2 * p0 * BP)
    assert abs(krd - parallel) / parallel < D("1e-4")
    assert all(k > 0 for _, k in key_rate_durations(b, CURVE_DATE, curve))


def test_settlement_must_equal_curve_date(curve):
    b = Bond("C", date(2028, 6, 30), date(2038, 6, 30), D("0.0725"), 2)
    with pytest.raises(ValuationError):
        price_off_curve(b, date(2026, 12, 4), curve)


def test_duplicate_and_unsorted_input_handled():
    c = bootstrap_zero_curve(CURVE_DATE, list(reversed(POINTS)) + POINTS[:1])
    assert abs(par_yield_from_curve(c, POINTS[-1].maturity) - POINTS[-1].par_yield) < D("1e-18")


def test_bad_interp_rejected():
    with pytest.raises(ValuationError):
        bootstrap_zero_curve(CURVE_DATE, POINTS, "cubic")
