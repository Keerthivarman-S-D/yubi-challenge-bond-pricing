"""Bond instrument definition and cash-flow construction."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal as D

from .calendar import BusinessDayConvention, Calendar
from .daycount import DayCount, year_fraction
from .numeric import ValuationError, dec
from .schedule import coupon_dates

__all__ = ["Bond", "CashFlow"]


@dataclass(frozen=True, slots=True)
class CashFlow:
    """One cash flow on the unadjusted schedule."""

    index: int              # position of payment_date inside bond.schedule
    period_start: date
    period_end: date
    coupon: D
    principal: D

    @property
    def payment_date(self) -> date:
        return self.period_end

    @property
    def amount(self) -> D:
        return self.coupon + self.principal

    @property
    def is_final(self) -> bool:
        return self.principal != 0


@dataclass(frozen=True, slots=True)
class Bond:
    """A fixed-rate bullet bond.

    ``coupon_rate`` is an annualised decimal fraction (0.0725 = 7.25%).
    ``face`` defaults to 100, the market quoting convention.
    """

    bond_id: str
    issue: date
    maturity: date
    coupon_rate: D
    frequency: int = 2
    day_count: DayCount = DayCount.ACT_ACT_ISMA
    face: D = D(100)
    eom_rule: bool = False
    calendar: Calendar = Calendar()
    bdc: BusinessDayConvention = BusinessDayConvention.MODIFIED_FOLLOWING
    _schedule: tuple[date, ...] = field(init=False, default=(), repr=False,
                                        compare=False)
    _cashflows: tuple[CashFlow, ...] = field(init=False, default=(), repr=False,
                                             compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "coupon_rate", dec(self.coupon_rate))
        object.__setattr__(self, "face", dec(self.face))
        object.__setattr__(self, "day_count", DayCount(self.day_count))
        object.__setattr__(self, "bdc", BusinessDayConvention(self.bdc))
        if self.maturity <= self.issue:
            raise ValuationError(f"{self.bond_id}: maturity must be after issue")
        if self.frequency not in (1, 2, 4, 12):
            raise ValuationError(f"{self.bond_id}: bad frequency {self.frequency}")
        if self.face <= 0:
            raise ValuationError(f"{self.bond_id}: face must be positive")
        if self.coupon_rate < 0:
            raise ValuationError(f"{self.bond_id}: coupon must be non-negative")
        object.__setattr__(self, "_schedule",
                           coupon_dates(self.issue, self.maturity,
                                        self.frequency, eom=self.eom_rule))
        object.__setattr__(self, "_cashflows", self._build_cashflows())

    # -- schedule -------------------------------------------------------
    @property
    def schedule(self) -> tuple[date, ...]:
        return self._schedule

    def _build_cashflows(self) -> tuple[CashFlow, ...]:
        dates = self._schedule
        flows: list[CashFlow] = []
        for i in range(1, len(dates)):
            ps, pe = dates[i - 1], dates[i]
            yf = year_fraction(self.day_count, ps, pe,
                               coupon_dates=dates, frequency=self.frequency)
            coupon = self.face * self.coupon_rate * yf
            principal = self.face if i == len(dates) - 1 else D(0)
            flows.append(CashFlow(i, ps, pe, coupon, principal))
        return tuple(flows)

    @property
    def cashflows(self) -> tuple[CashFlow, ...]:
        return self._cashflows

    # -- ops helpers ----------------------------------------------------
    def payment_date(self, d: date) -> date:
        return self.calendar.roll(d, self.bdc)

    def describe(self) -> dict[str, object]:
        return {
            "bond_id": self.bond_id,
            "issue": self.issue.isoformat(),
            "maturity": self.maturity.isoformat(),
            "coupon_rate": str(self.coupon_rate),
            "frequency": self.frequency,
            "day_count": self.day_count.value,
            "face": str(self.face),
            "n_cashflows": len(self._cashflows),
            "eom_rule": self.eom_rule,
        }
