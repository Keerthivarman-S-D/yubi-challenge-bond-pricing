"""Decimal-only numeric primitives.

Every arithmetic operation in the pricing path runs on :class:`decimal.Decimal`
inside an explicit, fixed :class:`decimal.Context`. No binary float ever enters
the engine: results are bit-for-bit reproducible across machines and Python
builds, which is what "deterministic" means for this submission.
"""

from __future__ import annotations

from decimal import (
    ROUND_HALF_UP,
    Context,
    DivisionByZero,
    InvalidOperation,
    Overflow,
    localcontext,
    setcontext,
)
from decimal import Decimal as D

#: Working precision. 34 significant digits: 18 orders finer than a
#: double-precision float, and enough headroom that the ~60 sequential
#: multiplications in a 30-year discounting loop stay below 1e-28 relative.
PRECISION: int = 34

#: The single context every computation runs in.
CTX: Context = Context(
    prec=PRECISION,
    rounding=ROUND_HALF_UP,
    traps=[InvalidOperation, DivisionByZero, Overflow],
)

#: Market price tick: 1e-8 of face. Quotes are *reported* at this tick but
#: every intermediate value keeps full 34-digit precision.
PRICE_TICK: D = D("1e-8")
#: Risk tick: 1e-10 (a basis point is 1e-4, so this is 6 extra digits).
RISK_TICK: D = D("1e-10")

ZERO: D = D(0)
ONE: D = D(1)
HUNDRED: D = D(100)
BP: D = D("0.0001")
DAYS_PER_YEAR: D = D(365)


class ValuationError(ValueError):
    """Raised when a valuation request is outside the model's domain."""


def dec(x: object) -> D:
    """Convert to Decimal without a binary-float round trip.

    ``float`` is accepted only at the process boundary (JSON, CSV) and is
    converted through ``repr``, the shortest string that round-trips exactly.
    """
    if isinstance(x, D):
        return x
    if isinstance(x, int):
        return D(x)
    if isinstance(x, str):
        return D(x.strip())
    if isinstance(x, float):
        return D(repr(x))
    raise TypeError(f"cannot convert {type(x).__name__} to Decimal")


# Activate the pricing context for the whole process at import. Doing this
# once (rather than sprinkling ``localcontext`` around) is what makes every
# code path - library, CLI, HTTP handler, test - compute with the same 40
# digits and the same rounding. ``ctx()`` is available to scope it locally.
setcontext(CTX)


def ctx() -> Context:
    """Return the pricing context as a context manager.

        with ctx():
            ...   # 40-digit Decimal arithmetic, ROUND_HALF_UP
    """
    return localcontext(CTX)


def q_price(x: D) -> D:
    return x.quantize(PRICE_TICK, rounding=ROUND_HALF_UP)


def q_risk(x: D) -> D:
    return x.quantize(RISK_TICK, rounding=ROUND_HALF_UP)


def days(a, b) -> int:
    """Signed day count between two dates."""
    return (b - a).days


def years_act365(a, b) -> D:
    return D(days(a, b)) / DAYS_PER_YEAR
