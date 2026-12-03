"""Business-day calendars and rolling conventions.

Pricing in this engine is done on *unadjusted* coupon dates (see
``docs/DESIGN.md``); the calendar exists so payment dates, settlement
validation and ops reporting are correct.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum

__all__ = ["BusinessDayConvention", "Calendar", "WEEKEND_SAT_SUN"]


class BusinessDayConvention(str, Enum):
    UNADJUSTED = "UNADJUSTED"
    FOLLOWING = "FOLLOWING"
    MODIFIED_FOLLOWING = "MODIFIED_FOLLOWING"
    PRECEDING = "PRECEDING"
    MODIFIED_PRECEDING = "MODIFIED_PRECEDING"


WEEKEND_SAT_SUN: frozenset[int] = frozenset({5, 6})


@dataclass(frozen=True, slots=True)
class Calendar:
    """Holiday set + weekend mask. Immutable and hashable, so it can be a
    cache key."""

    holidays: frozenset[date] = field(default_factory=frozenset)
    weekend: frozenset[int] = WEEKEND_SAT_SUN
    name: str = "WEEKEND"

    def is_business_day(self, d: date) -> bool:
        return d.weekday() not in self.weekend and d not in self.holidays

    def roll(self, d: date, convention: BusinessDayConvention) -> date:
        if convention is BusinessDayConvention.UNADJUSTED:
            return d
        if self.is_business_day(d):
            return d
        if convention in (BusinessDayConvention.FOLLOWING,
                          BusinessDayConvention.MODIFIED_FOLLOWING):
            out = d
            while not self.is_business_day(out):
                out += timedelta(days=1)
            if convention is BusinessDayConvention.MODIFIED_FOLLOWING \
                    and out.month != d.month:
                return self.roll(d, BusinessDayConvention.PRECEDING)
            return out
        out = d
        while not self.is_business_day(out):
            out -= timedelta(days=1)
        if convention is BusinessDayConvention.MODIFIED_PRECEDING \
                and out.month != d.month:
            return self.roll(d, BusinessDayConvention.FOLLOWING)
        return out

    def advance(self, d: date, n: int,
                convention: BusinessDayConvention) -> date:
        return self.roll(d + timedelta(days=n), convention)
