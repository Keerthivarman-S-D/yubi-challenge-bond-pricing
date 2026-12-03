"""Quote assembly and batch pricing.

A :class:`Quote` is the single object the rest of the system consumes: one
immutable snapshot holding price, yield, accrued and all risk numbers, all
derived from the same cash-flow vector so they can never disagree.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal as D
from typing import Iterable, Sequence

from .bond import Bond
from .curve import ZeroCurve, price_off_curve, z_spread
from .numeric import ValuationError, dec, q_price, q_risk
from .pricing import (accrued_interest, clean_price, dirty_price,
                      yield_from_clean_price, yield_from_dirty_price)
from .risk import RiskMetrics, risk_metrics

__all__ = ["Quote", "PricingEngine"]


@dataclass(frozen=True, slots=True)
class Quote:
    bond_id: str
    settle: date
    yield_to_maturity: D
    clean_price: D
    dirty_price: D
    accrued: D
    macaulay_duration: D
    modified_duration: D
    convexity: D
    dv01: D
    curve_dirty: D | None = None
    z_spread: D | None = None

    def to_dict(self) -> dict[str, object]:
        raw = asdict(self)
        out: dict[str, object] = {}
        for k, v in raw.items():
            if isinstance(v, D):
                out[k] = str(v)
            elif isinstance(v, date):
                out[k] = v.isoformat()
            else:
                out[k] = v
        return out


class PricingEngine:
    """Stateless quote factory, optionally curve-aware."""

    __slots__ = ("curve",)

    def __init__(self, curve: ZeroCurve | None = None) -> None:
        self.curve = curve

    def quote(self, bond: Bond, settle: date, *,
              ytm: D | str | None = None,
              clean: D | str | None = None) -> Quote:
        if (ytm is None) == (clean is None):
            raise ValuationError("pass exactly one of ytm or clean")
        if ytm is not None:
            y = dec(ytm)
            dirty = dirty_price(bond, settle, y)
        else:
            dirty = dec(clean) + accrued_interest(bond, settle)
            y = yield_from_dirty_price(bond, settle, dirty)

        m: RiskMetrics = risk_metrics(bond, settle, y)
        acc = accrued_interest(bond, settle)
        curve_dirty = None
        spread = None
        if self.curve is not None:
            curve_dirty = price_off_curve(bond, settle, self.curve)
            spread = z_spread(bond, settle, self.curve, dirty)
        return Quote(
            bond_id=bond.bond_id,
            settle=settle,
            yield_to_maturity=y,
            clean_price=q_price(dirty - acc),
            dirty_price=q_price(dirty),
            accrued=acc,
            macaulay_duration=q_risk(m.macaulay_duration),
            modified_duration=q_risk(m.modified_duration),
            convexity=q_risk(m.convexity),
            dv01=q_risk(m.dv01),
            curve_dirty=None if curve_dirty is None else q_price(curve_dirty),
            z_spread=None if spread is None else q_risk(spread),
        )

    def quote_many(self, bonds: Iterable[Bond], settle: date, *,
                   ytms: Sequence[D] | None = None) -> list[Quote]:
        if ytms is None:
            return [self.quote(b, settle, clean=D(100)) for b in bonds]
        bonds = list(bonds)
        if len(bonds) != len(ytms):
            raise ValuationError("bond/yield length mismatch")
        return [self.quote(b, settle, ytm=y) for b, y in zip(bonds, ytms)]

    def price_all(self, bonds: Iterable[Bond], settle: date,
                  ytm: D | str) -> list[Quote]:
        y = dec(ytm)
        return [self.quote(b, settle, ytm=y) for b in bonds]
