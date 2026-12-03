#!/usr/bin/env python3
"""Validate the engine against FBIL's published G-Sec benchmark.

This is the only check in the repository that compares the engine to numbers it
did not produce. FBIL publishes, for every outstanding G-Sec, both a clean price
and the YTM it considers correct. We take their price, run it through our
pricer, and compare.

    python3 tools/validate_fbil.py            # human-readable
    python3 tools/validate_fbil.py --json     # machine-readable

Exit code is non-zero if any bond misses by more than the tolerance, so this is
usable as a CI gate.
"""

from __future__ import annotations

import csv
import json
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bondengine.bond import Bond                      # noqa: E402
from bondengine.curve import (CurvePoint, bootstrap_zero_curve,            # noqa: E402
                              par_yield_from_curve)
from bondengine.daycount import DayCount             # noqa: E402
from bondengine.pricing import yield_from_clean_price  # noqa: E402
from bondengine.schedule import add_months           # noqa: E402

DATA = ROOT / "data" / "real"
PUBLICATION_DATE = date(2026, 11, 13)
#: FBIL's file is valued T+1. Established empirically: T+0 moves every YTM by
#: 10-80bp, T+1 lands within 0.3bp on six of seven bonds.
SETTLE = date(2026, 11, 16)
#: A G-Sec pays semiannually on its maturity day-of-month, so any issue date on
#: that grid before settlement yields the identical cash-flow vector.
DAY_COUNT = DayCount.ACT_ACT_ISMA

TOLERANCE_BP = D("10")      # 4dp price rounding dominates on very short bonds
TOLERANCE_BP_LIQUID = D("1")  # everything with more than a month to run


@dataclass(frozen=True, slots=True)
class BondCheck:
    isin: str
    maturity: date
    clean_price: D
    fbil_ytm_pct: D
    engine_ytm_pct: D
    diff_bp: D
    days_to_maturity: int


def grid_issue(maturity: date, settle: date) -> date:
    """An issue date on the bond's own coupon grid, before settlement."""
    year = maturity.year
    while True:
        try:
            candidate = maturity.replace(year=year)
        except ValueError:              # 29 Feb
            candidate = maturity.replace(year=year, day=28)
        if candidate < settle:
            return candidate
        year -= 1


def load_bonds(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fh:
        return list(csv.DictReader(fh))


def check_bonds(path: Path = DATA / "fbil_gsec_2026-11-13.csv",
                settle: date = SETTLE) -> list[BondCheck]:
    out: list[BondCheck] = []
    for row in load_bonds(path):
        maturity = date.fromisoformat(row["maturity"])
        bond = Bond(
            bond_id=row["isin"],
            issue=grid_issue(maturity, settle),
            maturity=maturity,
            coupon_rate=D(row["coupon_pct"]) / 100,
            frequency=2,
            day_count=DAY_COUNT,
        )
        engine_ytm = yield_from_clean_price(bond, settle, D(row["clean_price"]))
        fbil = D(row["fbil_ytm_pct"])
        out.append(BondCheck(
            isin=row["isin"],
            maturity=maturity,
            clean_price=D(row["clean_price"]),
            fbil_ytm_pct=fbil,
            engine_ytm_pct=engine_ytm * 100,
            diff_bp=(engine_ytm * 100 - fbil) * 100,
            days_to_maturity=(maturity - settle).days,
        ))
    return out


def build_curve(curve_date: date = PUBLICATION_DATE):
    """Bootstrap FBIL's par curve into a zero curve."""
    points = []
    for row in load_bonds(DATA / "fbil_par_2026-11-13.csv"):
        tenor = D(row["tenor_years"])
        # A par instrument needs whole coupon periods. Under one year FBIL
        # quotes quarter-year steps, so those are quarterly par bonds; at and
        # beyond a year every tenor is a whole number of half-years.
        frequency = 4 if tenor < 1 else 2
        points.append(CurvePoint(add_months(curve_date, int(tenor * 12)),
                                 D(row["par_yield_pct"]) / 100, frequency))
    return points, bootstrap_zero_curve(curve_date, points)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    as_json = "--json" in argv

    checks = check_bonds()
    points, curve = build_curve()
    worst_reprice = max(
        abs(par_yield_from_curve(curve, p.maturity, p.frequency) - p.par_yield)
        for p in points
    )

    if as_json:
        print(json.dumps({
            "settle": SETTLE.isoformat(),
            "bonds": [{"isin": c.isin, "diff_bp": str(c.diff_bp)} for c in checks],
            "worst_reprice_bp": str(worst_reprice * 10000),
        }, indent=2))
    else:
        print(f"FBIL G-Sec valuation {PUBLICATION_DATE}, settled {SETTLE}, "
              f"day count {DAY_COUNT.value}\n")
        print(f"{'ISIN':<14}{'maturity':<12}{'days':>6}{'price':>10}"
              f"{'FBIL %':>9}{'engine %':>10}{'diff bp':>9}")
        for c in checks:
            print(f"{c.isin:<14}{c.maturity.isoformat():<12}{c.days_to_maturity:>6}"
                  f"{float(c.clean_price):>10.4f}{float(c.fbil_ytm_pct):>9.4f}"
                  f"{float(c.engine_ytm_pct):>10.4f}{float(c.diff_bp):>9.2f}")
        print(f"\nPar curve bootstrapped: {len(points)} instruments, "
              f"worst reprice error {float(worst_reprice * 10000):.2e} bp")

    liquid = [c for c in checks if c.days_to_maturity > 30]
    max_liquid = max(abs(c.diff_bp) for c in liquid)
    max_all = max(abs(c.diff_bp) for c in checks)

    ok = max_liquid <= TOLERANCE_BP_LIQUID and max_all <= TOLERANCE_BP
    if not as_json:
        print(f"max error, >30d to maturity : {float(max_liquid):.2f} bp "
              f"(tolerance {TOLERANCE_BP_LIQUID} bp)")
        print(f"max error, all bonds        : {float(max_all):.2f} bp "
              f"(tolerance {TOLERANCE_BP} bp)")
        print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
