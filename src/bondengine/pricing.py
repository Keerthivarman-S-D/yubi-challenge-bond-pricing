"""Yield <-> price conversion and accrued interest.

Street convention, Decimal-only:

    Dirty(y) = sum_i  CF_i * (1 + y/f)^(-t_i),      t_i = w + (i-1)

where ``w`` is the fraction of the current coupon period still to run and
``f`` is the coupon frequency. ``t`` is therefore measured in *coupon
periods*, which is what makes a par bond price exactly to 100 at its own
coupon rate on any settlement date.

``CF_i`` is derived from the instrument's day count, so odd (stub) periods are
priced correctly rather than being approximated as full periods.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal as D
from functools import lru_cache

from .bond import Bond, CashFlow
from .daycount import year_fraction
from .numeric import ValuationError, dec

__all__ = [
    "accrued_interest",
    "dirty_price",
    "clean_price",
    "yield_from_clean_price",
    "yield_from_dirty_price",
    "current_period",
    "flows_from_settlement",
]


def current_period(bond: Bond, settle: date) -> tuple[date, date]:
    """Accrual period containing ``settle`` (left-closed, right-open)."""
    sched = bond.schedule
    if settle < sched[0]:
        raise ValuationError("settlement precedes issue")
    if settle >= sched[-1]:
        raise ValuationError("settlement on or after maturity")
    for ps, pe in zip(sched, sched[1:]):
        if ps <= settle < pe:
            return ps, pe
    raise ValuationError("settlement outside schedule")  # pragma: no cover


def accrued_interest(bond: Bond, settle: date) -> D:
    """Accrued interest per ``face`` units, on the bond's own day count."""
    ps, pe = current_period(bond, settle)
    if settle == ps:
        return D(0)
    yf = year_fraction(bond.day_count, ps, settle,
                       coupon_dates=bond.schedule, frequency=bond.frequency)
    return bond.face * bond.coupon_rate * yf


def flows_from_settlement(bond: Bond, settle: date) -> tuple[tuple[CashFlow, ...], D]:
    """Remaining cash flows plus ``w``, the fraction of the period to run."""
    return _flows_cached(bond, settle)


@lru_cache(maxsize=8192)
def _flows_cached(bond: Bond, settle: date) -> tuple[tuple[CashFlow, ...], D]:
    sched = bond.schedule
    current_period(bond, settle)  # validates the window
    flows = tuple(cf for cf in bond.cashflows if cf.period_end > settle)
    if not flows:
        raise ValuationError("no cash flows after settlement")
    first = flows[0]
    ps, pe = sched[first.index - 1], sched[first.index]
    w = D((pe - settle).days) / D((pe - ps).days)
    return flows, w


def _pv_and_derivative(bond: Bond, settle: date, y: D) -> tuple[D, D]:
    """Dirty price and dP/dy in one pass over the cash flows.

    Returning both from a single loop halves the transcendental work of a
    yield solve: the derivative is analytic, not a finite difference.
    """
    flows, w = flows_from_settlement(bond, settle)
    f = D(bond.frequency)
    base = D(1) + y / f
    if base <= 0:
        raise ValuationError("yield below the model domain: 1 + y/f <= 0")
    # Discount factors are geometric in the period index, so one power gives
    # the first factor and one gives the step; the rest are multiplications.
    # At 34 digits the accumulated rounding after 60 steps is ~1e-32 relative,
    # i.e. 24 orders of magnitude below the 1e-8 price tick.
    disc = base ** (-w)
    step = D(1) / base
    inv_base_f = step / f          # one division for the whole loop
    pv = D(0)
    dpv = D(0)
    t = w
    for cf in flows:
        v = cf.amount * disc
        pv += v
        dpv -= t * v * inv_base_f
        disc *= step
        t += 1
    return pv, dpv


def dirty_price(bond: Bond, settle: date, ytm: D | str | float) -> D:
    """Present value of all remaining cash flows at annual yield ``ytm``."""
    return _pv_and_derivative(bond, settle, dec(ytm))[0]


def clean_price(bond: Bond, settle: date, ytm: D | str | float) -> D:
    return dirty_price(bond, settle, ytm) - accrued_interest(bond, settle)


def _initial_guess(bond: Bond, settle: date, clean: D) -> D:
    """Classic approximation: current yield plus amortised capital gain.

    Within a few basis points of the answer for any bond near par, which is
    where a Newton solve is cheapest and safest to start.
    """
    flows, w = flows_from_settlement(bond, settle)
    n_years = (w + len(flows) - 1) / D(bond.frequency)
    if n_years <= 0:
        return D("0.07")
    per100 = clean * D(100) / bond.face
    coupon_per100 = bond.coupon_rate * D(100)
    return (coupon_per100 + (D(100) - per100) / n_years) / ((D(100) + per100) / 2)


def _solve(target: D, f_and_df, y0: D = D("0.07")) -> D:
    """Safeguarded Newton, bracketed so it can never diverge.

    Price is strictly decreasing in yield, so a sign change exists once the
    bracket contains the root. Newton supplies the speed (5-8 iterations from
    a flat 7% start); bisection is the fallback whenever a Newton step would
    leave the bracket. The result is deterministic: same inputs, same
    iteration path, same digits.
    """
    lo, hi = D("-0.95"), D("2")
    flo = f_and_df(lo)[0] - target
    fhi = f_and_df(hi)[0] - target
    guard = 0
    while flo * fhi > 0:
        hi *= 2
        fhi = f_and_df(hi)[0] - target
        guard += 1
        if guard > 40:
            raise ValuationError("no yield root in (-0.95, 2^40): price out of range")

    y = y0
    if not (lo < y < hi):
        y = (lo + hi) / 2
    for _ in range(200):
        pv, dpv = f_and_df(y)
        err = pv - target
        if err == 0:
            return y
        if err > 0:            # price too high -> yield too low
            lo = y
        else:
            hi = y
        if dpv != 0:
            nxt = y - err / dpv
        else:
            nxt = (lo + hi) / 2
        if not (lo < nxt < hi):
            nxt = (lo + hi) / 2
        if abs(nxt - y) <= D("1e-26"):
            return nxt
        y = nxt
    return y


def yield_from_dirty_price(bond: Bond, settle: date, dirty: D) -> D:
    return _solve(dec(dirty), lambda y: _pv_and_derivative(bond, settle, y))


def yield_from_clean_price(bond: Bond, settle: date, clean: D) -> D:
    c = dec(clean)
    target = c + accrued_interest(bond, settle)
    return _solve(target, lambda y: _pv_and_derivative(bond, settle, y),
                  _initial_guess(bond, settle, c))
