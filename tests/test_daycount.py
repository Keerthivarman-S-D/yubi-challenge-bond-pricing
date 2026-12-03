from datetime import date
from decimal import Decimal as D

import pytest

from bondengine.daycount import (DayCount, act_act_isma, days_30_360,
                                 period_fraction, year_fraction)
from bondengine.numeric import ValuationError


def test_act_365f_full_year():
    assert year_fraction(DayCount.ACT_365F, date(2023, 1, 1), date(2024, 1, 1)) == D(1)


def test_act_365f_ignores_leap_day_in_denominator():
    # 366 actual days over a fixed 365 denominator: 1.0027..., not 1.0
    yf = year_fraction(DayCount.ACT_365F, date(2024, 1, 1), date(2025, 1, 1))
    assert yf == D(366) / D(365)


def test_act_360_quarter():
    assert year_fraction(DayCount.ACT_360, date(2024, 1, 15), date(2024, 4, 14)) == \
        D(90) / D(360)


def test_thirty_360_jan31_to_feb28():
    assert days_30_360(date(2007, 1, 31), date(2007, 2, 28)) == 28


def test_thirty_360_jan31_to_mar31():
    # D1 31 -> 30, then D2 31 -> 30 because D1 is 30: 60 days
    assert days_30_360(date(2007, 1, 31), date(2007, 3, 31)) == 60


def test_thirty_360_feb28_to_mar31_is_not_capped():
    # D1 is 28, so D2 stays 31 under bond basis
    assert days_30_360(date(2007, 2, 28), date(2007, 3, 31)) == 33


def test_thirty_e_360_feb28_to_mar31_is_capped():
    assert days_30_360(date(2007, 2, 28), date(2007, 3, 31), euro=True) == 32


def test_act_act_isma_half_period():
    sched = (date(2024, 3, 1), date(2024, 9, 1))
    assert act_act_isma(date(2024, 3, 1), date(2024, 9, 1), sched, 2) == D("0.5")


def test_act_act_isma_spans_two_periods_exactly():
    sched = (date(2024, 1, 15), date(2025, 1, 15), date(2026, 1, 15))
    assert act_act_isma(date(2024, 1, 15), date(2026, 1, 15), sched, 1) == D(2)


def test_act_act_isma_partial_sums_to_period():
    sched = (date(2024, 1, 15), date(2024, 7, 15))
    a = act_act_isma(date(2024, 1, 15), date(2024, 4, 1), sched, 2)
    b = act_act_isma(date(2024, 4, 1), date(2024, 7, 15), sched, 2)
    assert abs(a + b - D("0.5")) < D("1e-30")


def test_act_act_requires_schedule():
    with pytest.raises(ValuationError):
        year_fraction(DayCount.ACT_ACT_ISMA, date(2024, 1, 1), date(2024, 7, 1))


def test_stub_period_is_not_a_full_coupon():
    # 4-month first period: 4/12 of a year, not 1/2
    assert abs(period_fraction(date(2024, 3, 15), date(2024, 7, 15), 2)
               - D("0.331521739")) < D("1e-8")


def test_long_stub_decomposes_into_notional_periods():
    # 8-month period = one full 6-month period + 2 months
    assert abs(period_fraction(date(2024, 1, 15), date(2024, 9, 15), 2)
               - D("0.668478261")) < D("1e-8")
