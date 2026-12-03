"""Zero-coupon curve: par bootstrapping, interpolation, spread and key rates.

Bootstrapping solves each par instrument for its own discount factor, taking
the earlier (already solved) factors as given:

    100 = c * sum_{i<n} DF(t_i) + (100 + c) * DF(t_n)
    =>  DF(t_n) = (100 - c * sum_{i<n} DF(t_i)) / (100 + c)

with ``c`` the par coupon per period. Interpolation defaults to log-linear on
discount factors, which is equivalent to piecewise-constant instantaneous
forward rates and therefore cannot produce negative forwards on a monotone
par curve.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from datetime import date
from decimal import Decimal as D
from typing import Sequence

from .bond import Bond
from .numeric import BP, HUNDRED, ONE, ValuationError, dec, years_act365
from .schedule import coupon_dates

__all__ = [
    "CurvePoint",
    "ZeroCurve",
    "bootstrap_zero_curve",
    "price_off_curve",
    "z_spread",
    "key_rate_durations",
    "par_yield_from_curve",
]


@dataclass(frozen=True, slots=True)
class CurvePoint:
    """A par (coupon-bearing) instrument used as a bootstrap input."""

    maturity: date
    par_yield: D
    frequency: int = 2

    def __post_init__(self) -> None:
        object.__setattr__(self, "par_yield", dec(self.par_yield))


class ZeroCurve:
    """Continuously-held set of (date, annually-compounded zero rate) anchors."""

    __slots__ = ("curve_date", "_dates", "_times", "_rates", "_ln_df", "interp")

    def __init__(self, curve_date: date, anchor_dates: Sequence[date],
                 zero_rates: Sequence[D], interp: str = "loglinear_df") -> None:
        if len(anchor_dates) != len(zero_rates):
            raise ValuationError("anchor dates and rates differ in length")
        if interp not in ("loglinear_df", "linear_zero"):
            raise ValuationError(f"unknown interpolation {interp!r}")
        self.curve_date = curve_date
        self._dates = tuple(anchor_dates)
        self._times = tuple(years_act365(curve_date, d) for d in self._dates)
        self._rates = tuple(dec(r) for r in zero_rates)
        self.interp = interp
        ln = []
        for t, z in zip(self._times, self._rates):
            ln.append(D(0) if t == 0 else (ONE + z).ln() * (-t))
        self._ln_df = tuple(ln)

    # -- accessors ------------------------------------------------------
    @property
    def tenors(self) -> tuple[date, ...]:
        return self._dates

    @property
    def zero_rates(self) -> tuple[D, ...]:
        return self._rates

    def _time(self, d: date) -> D:
        return years_act365(self.curve_date, d)

    def df(self, d: date) -> D:
        """Discount factor to ``d``.

        Inside the anchor grid the curve interpolates (log-linear in DF by
        default). Beyond the last anchor it extrapolates flat in DF, i.e. zero
        instantaneous forward rate: the conservative choice, and the only one
        that cannot manufacture a positive return from nothing.
        """
        t = self._time(d)
        if t <= 0:
            return ONE
        n = len(self._times)
        idx = bisect_right(self._times, t) - 1
        if idx < 0:
            return ONE
        if idx >= n - 1:
            last_t, last_z = self._times[-1], self._rates[-1]
            if self.interp == "linear_zero":
                return (ONE + last_z) ** (-t)
            return (ONE + last_z) ** (-last_t)
        t0, t1 = self._times[idx], self._times[idx + 1]
        w = (t - t0) / (t1 - t0)
        if self.interp == "linear_zero":
            z = self._rates[idx] + w * (self._rates[idx + 1] - self._rates[idx])
            return (ONE + z) ** (-t)
        ln = self._ln_df[idx] + w * (self._ln_df[idx + 1] - self._ln_df[idx])
        return ln.exp()

    def zero_rate(self, d: date) -> D:
        t = self._time(d)
        if t <= 0:
            return D(0)
        return self.df(d) ** (-ONE / t) - ONE

    def forward_rate(self, start: date, end: date) -> D:
        t1, t2 = self._time(start), self._time(end)
        if t2 <= t1:
            raise ValuationError("forward window must be positive")
        return (self.df(start) / self.df(end)) ** (ONE / (t2 - t1)) - ONE

    def describe(self) -> dict[str, object]:
        return {
            "curve_date": self.curve_date.isoformat(),
            "interp": self.interp,
            "points": [
                {"date": d.isoformat(), "zero_rate": str(r)}
                for d, r in zip(self._dates, self._rates)
            ],
        }


def bootstrap_zero_curve(curve_date: date,
                         instruments: Sequence[CurvePoint],
                         interp: str = "loglinear_df") -> ZeroCurve:
    """Bootstrap a zero curve from par instruments, shortest first."""
    if not instruments:
        raise ValuationError("no instruments to bootstrap")
    ordered = sorted(instruments, key=lambda p: p.maturity)
    dates: list[date] = [curve_date]
    rates: list[D] = [D(0)]
    for inst in ordered:
        if inst.maturity <= curve_date:
            raise ValuationError("instrument maturity precedes the curve date")
        if inst.maturity in dates:
            continue
        sched = coupon_dates(curve_date, inst.maturity, inst.frequency)
        c = HUNDRED * inst.par_yield / D(inst.frequency)
        t = years_act365(curve_date, inst.maturity)

        # Coupon dates strictly inside the instrument are discounted off the
        # *same* curve we are about to extend, so their discount factors are
        # themselves functions of the factor we are solving for. Solve that
        # fixed point (a contraction: the interior dates carry a small share
        # of the value) so every input reprices to par exactly, rather than
        # only to first order.
        partial = ZeroCurve(curve_date, dates, rates, interp)
        pv_intermediate = D(0)
        for d in sched[1:-1]:
            pv_intermediate += c * partial.df(d)
        df_n = (HUNDRED - pv_intermediate) / (HUNDRED + c)
        for _ in range(120):
            if df_n <= 0:
                break
            z = df_n ** (-ONE / t) - ONE
            probe = ZeroCurve(curve_date, dates + [inst.maturity],
                              rates + [z], interp)
            pv_intermediate = D(0)
            for d in sched[1:-1]:
                pv_intermediate += c * probe.df(d)
            nxt = (HUNDRED - pv_intermediate) / (HUNDRED + c)
            if abs(nxt - df_n) <= D("1e-30"):
                df_n = nxt
                break
            df_n = nxt
        if df_n <= 0:
            raise ValuationError(
                f"par input at {inst.maturity} implies a non-positive "
                f"discount factor; check the par curve for arbitrage")
        dates.append(inst.maturity)
        rates.append(df_n ** (-ONE / t) - ONE)
    return ZeroCurve(curve_date, dates, rates, interp)


def price_off_curve(bond: Bond, settle: date, curve: ZeroCurve) -> D:
    """Discount every cash flow with the curve. ``settle`` must be the curve date."""
    if settle != curve.curve_date:
        raise ValuationError(
            "curve discounting requires settlement == curve_date; "
            "use a forward curve otherwise")
    pv = D(0)
    for cf in bond.cashflows:
        if cf.period_end > settle:
            pv += cf.amount * curve.df(cf.period_end)
    return pv


def z_spread(bond: Bond, settle: date, curve: ZeroCurve, dirty: D) -> D:
    """Constant parallel spread over the zero curve that reprices ``dirty``."""
    flows = [(cf.amount, years_act365(settle, cf.period_end), curve.df(cf.period_end))
             for cf in bond.cashflows if cf.period_end > settle]
    if not flows:
        raise ValuationError("no cash flows after settlement")

    def pv(s: D) -> D:
        out = D(0)
        for amt, t, dfv in flows:
            out += amt * dfv * (-s * t).exp()
        return out

    def pv_and_slope(s: D) -> tuple[D, D]:
        total = D(0)
        slope = D(0)
        for amt, t, dfv in flows:
            v = amt * dfv * (-s * t).exp()
            total += v
            slope -= t * v
        return total, slope

    lo, hi = D("-0.5"), D("0.5")
    if not (pv(lo) >= dirty >= pv(hi)):
        raise ValuationError("z-spread outside (-50%, +50%)")

    # Safeguarded Newton: the PV is strictly decreasing and convex in the
    # spread, so this converges in a handful of iterations instead of the ~75
    # a pure bisection would need at 1e-22 tolerance.
    s = D(0)
    for _ in range(100):
        total, slope = pv_and_slope(s)
        err = total - dirty
        if err == 0:
            return s
        if err > 0:
            lo = s
        else:
            hi = s
        nxt = s - err / slope if slope != 0 else (lo + hi) / 2
        if not (lo < nxt < hi):
            nxt = (lo + hi) / 2
        if abs(nxt - s) <= D("1e-24"):
            return nxt
        s = nxt
    return s


def par_yield_from_curve(curve: ZeroCurve, maturity: date,
                         frequency: int = 2) -> D:
    """Par coupon that prices a new bond at 100 off this curve."""
    sched = coupon_dates(curve.curve_date, maturity, frequency)
    annuity = D(0)
    for d in sched[1:-1]:
        annuity += curve.df(d)
    df_n = curve.df(sched[-1])
    if annuity + df_n == 0:
        raise ValuationError("degenerate annuity in par yield")
    # 100 = c * sum_{i<n} DF_i + (100 + c) * DF_n  =>  c = 100 (1 - DF_n) / (A + DF_n)
    coupon_per_period = HUNDRED * (ONE - df_n) / (annuity + df_n)
    return coupon_per_period * D(frequency) / HUNDRED


def key_rate_durations(bond: Bond, settle: date, curve: ZeroCurve,
                       bump: D = BP) -> list[tuple[date, D]]:
    """Sensitivity of the dirty price to a 1bp bump at each curve anchor.

    Triangular (linear) attribution: a 1bp move at one anchor is interpolated
    across the neighbouring buckets, so the sum of key rates equals the
    parallel-shift duration to first order.
    """
    base = price_off_curve(bond, settle, curve)
    out: list[tuple[date, D]] = []
    for i, tenor in enumerate(curve.tenors):
        if i == 0:
            continue
        up = list(curve.zero_rates)
        up[i] += bump
        dn = list(curve.zero_rates)
        dn[i] -= bump
        p_up = price_off_curve(bond, settle,
                               ZeroCurve(curve.curve_date, curve.tenors, up,
                                         curve.interp))
        p_dn = price_off_curve(bond, settle,
                               ZeroCurve(curve.curve_date, curve.tenors, dn,
                                         curve.interp))
        out.append((tenor, -(p_up - p_dn) / (2 * base * bump)))
    return out
