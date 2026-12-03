"""bondengine - deterministic, high-precision fixed-rate bond pricing.

Public surface:

    from bondengine import Bond, PricingEngine, DayCount
    from bondengine.curve import CurvePoint, bootstrap_zero_curve
"""

from __future__ import annotations

from .bond import Bond, CashFlow
from .calendar import BusinessDayConvention, Calendar
from .curve import (CurvePoint, ZeroCurve, bootstrap_zero_curve,
                    key_rate_durations, par_yield_from_curve, price_off_curve,
                    z_spread)
from .daycount import DayCount, year_fraction
from .elasticity import (LinearDemand, LogLinearDemand, clearing_price,
                         elasticity)
from .engine import PricingEngine, Quote
from .numeric import PRECISION, ValuationError
from .pricing import (accrued_interest, clean_price, dirty_price,
                      yield_from_clean_price, yield_from_dirty_price)
from .risk import RiskMetrics, price_shift_estimate, risk_metrics
from .schedule import coupon_dates

__version__ = "1.0.0"
__all__ = [
    "Bond", "CashFlow", "BusinessDayConvention", "Calendar", "CurvePoint",
    "ZeroCurve", "bootstrap_zero_curve", "key_rate_durations",
    "par_yield_from_curve", "price_off_curve", "z_spread", "DayCount",
    "year_fraction", "LinearDemand", "LogLinearDemand", "clearing_price",
    "elasticity", "PricingEngine", "Quote", "PRECISION", "ValuationError",
    "accrued_interest", "clean_price", "dirty_price",
    "yield_from_clean_price", "yield_from_dirty_price", "RiskMetrics",
    "price_shift_estimate", "risk_metrics", "coupon_dates", "__version__",
]
