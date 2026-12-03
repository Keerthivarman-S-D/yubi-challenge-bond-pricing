"""Price elasticity of demand.

The problem statement calls out price elasticity of demand alongside pricing.
A bond's own price elasticity answers: *if this issuer must move its quoted
price by 1%, how much demand does it gain or lose?* It matters when sizing a
primary issue against a book of price-sensitive bidders.

    elasticity(P) = (dQ/dP) * (P / Q)

Two demand shapes are provided, both Decimal-only and both differentiable in
closed form so elasticity is analytic rather than finite-differenced.
"""

from __future__ import annotations

from decimal import Decimal as D
from typing import Protocol, runtime_checkable

from .numeric import ONE, ValuationError, dec

__all__ = [
    "DemandCurve",
    "LinearDemand",
    "LogLinearDemand",
    "elasticity",
    "clearing_price",
]


@runtime_checkable
class DemandCurve(Protocol):
    def quantity(self, price: D) -> D: ...
    def slope(self, price: D) -> D: ...


class LinearDemand:
    """Q = a - b*P. Elasticity rises in magnitude with price."""

    __slots__ = ("intercept", "sensitivity")

    def __init__(self, intercept: D | str | float, sensitivity: D | str | float):
        self.intercept = dec(intercept)
        self.sensitivity = dec(sensitivity)
        if self.sensitivity < 0:
            raise ValuationError("linear demand needs a non-negative sensitivity")

    def quantity(self, price: D) -> D:
        q = self.intercept - self.sensitivity * dec(price)
        return q if q > 0 else D(0)

    def slope(self, price: D) -> D:
        return -self.sensitivity


class LogLinearDemand:
    """Q = A * P^(-e). Constant elasticity ``-e`` by construction."""

    __slots__ = ("scale", "elasticity")

    def __init__(self, scale: D | str | float, elasticity: D | str | float):
        self.scale = dec(scale)
        self.elasticity = dec(elasticity)
        if self.scale <= 0 or self.elasticity <= 0:
            raise ValuationError("log-linear demand needs scale > 0 and e > 0")

    def quantity(self, price: D) -> D:
        p = dec(price)
        if p <= 0:
            raise ValuationError("price must be positive")
        return self.scale * p ** (-self.elasticity)

    def slope(self, price: D) -> D:
        p = dec(price)
        return -self.elasticity * self.quantity(p) / p


def elasticity(curve: DemandCurve, price: D | str | float) -> D:
    p = dec(price)
    q = curve.quantity(p)
    if q <= 0:
        raise ValuationError("elasticity undefined at zero quantity")
    return curve.slope(p) * p / q


def clearing_price(curve: DemandCurve, supply: D | str | float, *,
                   lo: D = D("0.01"), hi: D = D("100000")) -> D:
    """Price at which demand exactly absorbs ``supply`` (excess demand = 0)."""
    s = dec(supply)
    flo = curve.quantity(lo) - s
    fhi = curve.quantity(hi) - s
    if flo * fhi > 0:
        raise ValuationError("supply not bracketed by the search range")
    for _ in range(200):
        mid = (lo + hi) / 2
        fm = curve.quantity(mid) - s
        if fm == 0:
            return mid
        if (flo > 0) != (fm > 0):
            hi = mid
        else:
            lo, flo = mid, fm
        if hi - lo <= D("1e-24"):
            break
    return (lo + hi) / 2
