"""Analytic interest-rate risk: duration, convexity, DV01, key-rate buckets.

All sensitivities are closed-form derivatives of the same price function used
by :mod:`bondengine.pricing`, so duration and convexity are guaranteed to be
consistent with the price they are reported alongside. The test suite proves
that by finite differencing the price function.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal as D

from .bond import Bond
from .numeric import BP, dec
from .pricing import dirty_price, flows_from_settlement

__all__ = ["RiskMetrics", "risk_metrics", "price_shift_estimate"]


@dataclass(frozen=True, slots=True)
class RiskMetrics:
    dirty: D
    macaulay_duration: D     # years
    modified_duration: D     # years
    convexity: D             # years^2
    dv01: D                  # currency per 1bp on ``face`` units


def risk_metrics(bond: Bond, settle: date, ytm: D | str | float) -> RiskMetrics:
    y = dec(ytm)
    flows, w = flows_from_settlement(bond, settle)
    f = D(bond.frequency)
    base = D(1) + y / f
    if base <= 0:
        raise ValueError("yield below the model domain")

    # Same incremental discounting as the pricer: one power, then multiply.
    disc = base ** (-w)
    step = D(1) / base
    pv = D(0)
    t1 = D(0)   # sum t_i * PV_i
    t2 = D(0)   # sum t_i (t_i + 1) * PV_i
    t = w
    for cf in flows:
        v = cf.amount * disc
        pv += v
        t1 += t * v
        t2 += t * (t + 1) * v
        disc *= step
        t += 1

    mac = t1 / pv / f
    mod = mac / base
    convexity = t2 / (pv * f * f * base * base)
    return RiskMetrics(
        dirty=pv,
        macaulay_duration=mac,
        modified_duration=mod,
        convexity=convexity,
        dv01=mod * pv * BP,
    )


def price_shift_estimate(m: RiskMetrics, dy: D) -> D:
    """Second-order price change for a parallel yield shift ``dy``."""
    return -(m.modified_duration * m.dirty * dy) + D("0.5") * m.convexity * m.dirty * dy * dy
