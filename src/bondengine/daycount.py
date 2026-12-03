"""Day-count conventions.

Implemented: ACT/ACT (ISMA), ACT/365F, ACT/360, 30/360 (bond basis, US) and
30E/360 (Eurobond). Each function is pure, Decimal-only and has no lookahead,
so a coupon schedule can be valued period by period.
"""

from __future__ import annotations

import calendar as _cal
from datetime import date
from decimal import Decimal as D
from enum import Enum

from .numeric import ValuationError, dec
from .schedule import add_months

__all__ = ["DayCount", "year_fraction", "days_30_360", "act_act_isma",
           "period_fraction"]


class DayCount(str, Enum):
    ACT_ACT_ISMA = "ACT/ACT"
    ACT_365F = "ACT/365F"
    ACT_360 = "ACT/360"
    THIRTY_360 = "30/360"
    THIRTY_E_360 = "30E/360"


def _is_leap(y: int) -> bool:
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)


def _days_in_year(d: date) -> int:
    return 366 if _is_leap(d.year) else 365


def days_30_360(start: date, end: date, *, euro: bool = False) -> int:
    """30/360 day count.

    Bond basis (``euro=False``): if D1 == 31 -> D1 = 30; if D2 == 31 and
    D1 >= 30 -> D2 = 30. The US February end-of-month rule is deliberately
    *not* applied (this is ISDA 30/360 / "bond basis", the corporate and
    agency convention).
    Eurobond basis (``euro=True``): D1 == 31 -> 30 and D2 == 31 -> 30,
    independently.
    """
    d1, m1, y1 = start.day, start.month, start.year
    d2, m2, y2 = end.day, end.month, end.year
    if euro:
        if d1 == 31:
            d1 = 30
        if d2 == 31:
            d2 = 30
    else:
        if d1 == 31:
            d1 = 30
        if d2 == 31 and d1 == 30:
            d2 = 30
    return (y2 - y1) * 360 + (m2 - m1) * 30 + (d2 - d1)


def period_fraction(start: date, end: date, frequency: int) -> Decimal:
    """ACT/ACT (ISMA) year fraction of one period, stub-aware.

    A regular period is worth exactly ``1/frequency`` of a year. A *short*
    stub is measured against the notional full period it would have been
    (``start + 12/frequency months``), and a *long* stub is decomposed into
    whole notional periods plus a remainder. Without that, every period would
    be worth 1/frequency by construction and a 4-month stub would be charged a
    full 6-month coupon.
    """
    if end <= start:
        return D(0)
    months = 12 // frequency
    freq = D(frequency)
    total = D(0)
    cursor = start
    while True:
        notional_end = add_months(cursor, months)
        if end <= notional_end:
            total += D((end - cursor).days) / D((notional_end - cursor).days) / freq
            return total
        total += D(1) / freq
        cursor = notional_end


def act_act_isma(start: date, end: date, coupon_dates: tuple[date, ...],
                 frequency: int) -> Decimal:
    """ACT/ACT (ISMA / ICMA) year fraction over a known coupon schedule.

    Each coupon period contributes its own :func:`period_fraction`, scaled by
    the share of that period the window covers, so a window spanning several
    periods is the exact sum of its parts. ``coupon_dates`` must be sorted and
    must span ``[start, end]``.
    """
    if end <= start:
        return D(0)
    if len(coupon_dates) < 2:
        raise ValuationError("ACT/ACT needs a coupon schedule with >= 2 dates")
    if coupon_dates[0] > start or coupon_dates[-1] < end:
        raise ValuationError("coupon schedule does not cover the accrual window")
    total = D(0)
    for ps, pe in zip(coupon_dates, coupon_dates[1:]):
        if pe <= start or ps >= end:
            continue
        lo = ps if ps > start else start
        hi = pe if pe < end else end
        if hi <= lo:
            continue
        share = D((hi - lo).days) / D((pe - ps).days)
        total += period_fraction(ps, pe, frequency) * share
    return total


def year_fraction(day_count: DayCount, start: date, end: date, *,
                  coupon_dates: tuple[date, ...] | None = None,
                  frequency: int | None = None) -> Decimal:
    """Year fraction between two dates under ``day_count``."""
    if day_count is DayCount.ACT_365F:
        return D((end - start).days) / D(365)
    if day_count is DayCount.ACT_360:
        return D((end - start).days) / D(360)
    if day_count is DayCount.THIRTY_360:
        return D(days_30_360(start, end)) / D(360)
    if day_count is DayCount.THIRTY_E_360:
        return D(days_30_360(start, end, euro=True)) / D(360)
    if day_count is DayCount.ACT_ACT_ISMA:
        if coupon_dates is None or frequency is None:
            raise ValuationError("ACT/ACT requires coupon_dates and frequency")
        return act_act_isma(start, end, coupon_dates, frequency)
    raise ValuationError(f"unsupported day count {day_count!r}")
