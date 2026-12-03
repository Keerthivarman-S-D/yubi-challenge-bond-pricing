"""Coupon schedule generation.

Schedules are generated **backward from maturity** so that the final period is
always a full period and any odd period appears as a front stub. That is the
convention used for quoted bond analytics: the maturity date is contractual,
the issue date is not.
"""

from __future__ import annotations

import calendar as _cal
from datetime import date

from .numeric import ValuationError

__all__ = ["add_months", "is_month_end", "coupon_dates", "periods"]


def is_month_end(d: date) -> bool:
    return d.day == _cal.monthrange(d.year, d.month)[1]


def add_months(d: date, months: int, *, eom: bool = False) -> date:
    """Shift ``d`` by ``months``, clamping the day to the target month length.

    With ``eom=True`` and ``d`` on the last day of its month, the result is the
    last day of the target month (the end-of-month rule).
    """
    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    last = _cal.monthrange(y, m)[1]
    day = last if (eom and is_month_end(d)) else min(d.day, last)
    return date(y, m, day)


def coupon_dates(issue: date, maturity: date, frequency: int, *,
                 eom: bool = False) -> tuple[date, ...]:
    """Full accrual schedule from ``issue`` to ``maturity``, inclusive.

    Invariants guaranteed: strictly increasing, ``dates[0] == issue``,
    ``dates[-1] == maturity``, every interior gap is exactly
    ``12 // frequency`` months.
    """
    if frequency not in (1, 2, 4, 12):
        raise ValuationError(f"unsupported coupon frequency {frequency}")
    if maturity <= issue:
        raise ValuationError("maturity must be strictly after issue")
    months = 12 // frequency
    dates: list[date] = [maturity]
    k = 1
    while True:
        d = add_months(maturity, -k * months, eom=eom)
        if d <= issue:
            break
        dates.append(d)
        k += 1
    dates.append(issue)
    dates.reverse()
    return tuple(dates)


def periods(dates: tuple[date, ...]) -> tuple[tuple[date, date], ...]:
    return tuple(zip(dates, dates[1:]))
