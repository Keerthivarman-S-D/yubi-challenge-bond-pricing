"""Command line entry point.

    python -m bondengine demo     # full end-to-end run on the sample book
    python -m bondengine verify   # invariant checks, exit code 0/1
    python -m bondengine bench    # throughput measurement
    python -m bondengine serve    # uvicorn
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from datetime import date
from decimal import Decimal as D
from pathlib import Path

from . import __version__
from .bond import Bond
from .curve import CurvePoint, bootstrap_zero_curve, par_yield_from_curve, price_off_curve
from .daycount import DayCount
from .elasticity import LinearDemand, LogLinearDemand, clearing_price, elasticity
from .engine import PricingEngine
from .numeric import PRECISION
from .pricing import accrued_interest, clean_price, dirty_price, yield_from_clean_price
from .risk import risk_metrics

BUILD = "2026-12-03b"
ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"


def banner() -> None:
    print(f"bondengine {__version__} (build {BUILD}) | Decimal precision {PRECISION}")


def load_bonds(path: Path) -> list[Bond]:
    out: list[Bond] = []
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh):
            out.append(Bond(
                bond_id=row["bond_id"],
                issue=date.fromisoformat(row["issue"]),
                maturity=date.fromisoformat(row["maturity"]),
                coupon_rate=D(row["coupon_rate"]),
                frequency=int(row["frequency"]),
                day_count=DayCount(row["day_count"]),
            ))
    return out


def load_curve(path: Path) -> tuple[date, list[CurvePoint]]:
    pts: list[CurvePoint] = []
    curve_date: date | None = None
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh):
            pts.append(CurvePoint(date.fromisoformat(row["maturity"]),
                                  D(row["par_yield"]), int(row["frequency"])))
    curve_date = date(2026, 12, 3)
    return curve_date, pts


def cmd_demo(_: argparse.Namespace) -> int:
    banner()
    curve_date, pts = load_curve(DATA / "par_curve.csv")
    curve = bootstrap_zero_curve(curve_date, pts)
    engine = PricingEngine(curve=curve)
    bonds = load_bonds(DATA / "sample_bonds.csv")
    settle = curve_date

    print(f"\n== Zero curve bootstrapped at {curve_date} (par -> zero) ==")
    print(f"{'tenor':<12}{'par %':>9}{'zero %':>9}{'DF':>10}{'reprice err':>16}")
    for p in pts:
        out = par_yield_from_curve(curve, p.maturity, p.frequency)
        print(f"{p.maturity.isoformat():<12}{p.par_yield*100:>9.4f}"
              f"{curve.zero_rate(p.maturity)*100:>9.4f}"
              f"{float(curve.df(p.maturity)):>10.5f}"
              f"{float(out - p.par_yield):>16.2e}")

    print(f"\n== {len(bonds)} bonds priced at their quoted clean price ==")
    hdr = ("bond", "mat", "cpn%", "clean", "dirty", "accrued", "ytm%",
           "modDur", "conv", "DV01", "z(bp)")
    print("{:<8}{:<12}{:>6}{:>10}{:>10}{:>9}{:>8}{:>8}{:>8}{:>8}{:>8}".format(*hdr))
    t0 = time.perf_counter()
    quotes = []
    with (DATA / "sample_bonds.csv").open(newline="") as fh:
        for row in csv.DictReader(fh):
            b = Bond(row["bond_id"], date.fromisoformat(row["issue"]),
                     date.fromisoformat(row["maturity"]), D(row["coupon_rate"]),
                     int(row["frequency"]), DayCount(row["day_count"]))
            quotes.append(engine.quote(b, settle, clean=D(row["clean_price"])))
    elapsed = time.perf_counter() - t0
    for q in quotes[:12]:
        b = next(x for x in bonds if x.bond_id == q.bond_id)
        print(f"{q.bond_id:<8}{b.maturity.isoformat():<12}"
              f"{float(b.coupon_rate*100):>6.3f}{float(q.clean_price):>10.4f}"
              f"{float(q.dirty_price):>10.4f}{float(q.accrued):>9.4f}"
              f"{float(q.yield_to_maturity*100):>8.4f}"
              f"{float(q.modified_duration):>8.3f}{float(q.convexity):>8.2f}"
              f"{float(q.dv01):>8.4f}"
              f"{float(q.z_spread*10000) if q.z_spread is not None else 0:>8.1f}")
    print(f"... {len(quotes)-12} more rows omitted")

    # ---- price elasticity of demand -----------------------------------
    dem = LogLinearDemand(D(500_000), D(1.8))
    px = D("98.75")
    print(f"\n== Demand elasticity at clean price {px} ==")
    print(f"  log-linear, e=1.8   : quantity {dem.quantity(px):.2f}, "
          f"elasticity {elasticity(dem, px):.6f}")
    lin = LinearDemand(D(900_000), D(8000))
    print(f"  linear a=900k b=8k  : quantity {lin.quantity(px):.2f}, "
          f"elasticity {elasticity(lin, px):.6f}")
    print(f"  clearing price for a 120-unit book: {clearing_price(dem, D(120)):.6f}")

    print(f"\nPriced {len(quotes)} bonds in {elapsed*1000:.1f} ms "
          f"({len(quotes)/elapsed:,.0f} bonds/s, curve-aware)")
    return 0


def cmd_verify(_: argparse.Namespace) -> int:
    banner()
    checks: list[tuple[str, bool, str]] = []

    # 1. par bond prices to exactly 100 on a coupon date
    b = Bond("PAR", date(2024, 1, 15), date(2034, 1, 15), D("0.07"), 2)
    got = clean_price(b, date(2026, 1, 15), D("0.07"))
    checks.append(("par bond at coupon date == 100", abs(got - 100) < D("1e-25"), str(got)))

    # 2. price -> yield -> price round trip
    b2 = Bond("RT", date(2020, 3, 31), date(2035, 3, 31), D("0.0725"), 2)
    s = date(2026, 12, 3)
    y = yield_from_clean_price(b2, s, D("104.375"))
    back = clean_price(b2, s, y)
    checks.append(("clean->ytm->clean round trip", abs(back - D("104.375")) < D("1e-12"),
                   str(back)))

    # 3. dirty = clean + accrued
    d = dirty_price(b2, s, y)
    ok = abs(d - (back + accrued_interest(b2, s))) < D("1e-20")
    checks.append(("dirty == clean + accrued", ok, str(d - back - accrued_interest(b2, s))))

    # 4. duration matches finite difference
    m = risk_metrics(b2, s, y)
    h = D("1e-6")
    fd = (dirty_price(b2, s, y - h) - dirty_price(b2, s, y + h)) / (2 * h) / m.dirty
    checks.append(("modified duration == -dP/dy/P",
                   abs(fd - m.modified_duration) < D("1e-8"),
                   f"{fd} vs {m.modified_duration}"))

    # 5. curve reprices its own inputs
    curve_date, pts = load_curve(DATA / "par_curve.csv")
    curve = bootstrap_zero_curve(curve_date, pts)
    worst = max(abs(par_yield_from_curve(curve, p.maturity, p.frequency) - p.par_yield)
                for p in pts)
    checks.append(("curve reprices every par input", worst < D("1e-20"), f"max err {worst:.2e}"))

    # 6. discount factors strictly decreasing
    dfs = [curve.df(p.maturity) for p in sorted(pts, key=lambda x: x.maturity)]
    checks.append(("discount factors strictly decreasing",
                   all(a > b for a, b in zip(dfs, dfs[1:])), f"{len(dfs)} points"))

    width = max(len(c[0]) for c in checks)
    failed = 0
    for name, ok, detail in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name:<{width}}  {detail}")
        failed += 0 if ok else 1
    print(f"\n{len(checks)-failed}/{len(checks)} invariants hold")
    return 0 if failed == 0 else 1


def cmd_bench(ns: argparse.Namespace) -> int:
    """Three throughput tiers, because they answer different questions."""
    banner()
    bonds = load_bonds(DATA / "sample_bonds.csv")
    engine = PricingEngine()
    settle = date(2026, 12, 3)
    y = D("0.0715")
    rounds = ns.rounds

    def timeit(label: str, fn, unit: str) -> None:
        fn()  # warm caches and page in code paths
        t0 = time.perf_counter()
        for _ in range(rounds):
            fn()
        dt = time.perf_counter() - t0
        n = len(bonds) * rounds
        print(f"  {label:<34}{n/dt:>12,.0f} {unit:<12}{dt/n*1e6:>9.1f} us/bond")

    print(f"  {len(bonds)} bonds, {rounds} rounds, settle {settle}")
    timeit("dirty price only (yield given)", lambda: [dirty_price(b, settle, y) for b in bonds], "bonds/s")
    timeit("full quote (yield given)", lambda: engine.price_all(bonds, settle, y), "bonds/s")
    timeit("full quote from clean price", lambda: [
        engine.quote(b, settle, clean=D("100")) for b in bonds], "bonds/s")
    return 0


def cmd_validate(_: argparse.Namespace) -> int:
    """Check the engine against FBIL's published G-Sec benchmark."""
    sys.path.insert(0, str(ROOT / "tools"))
    import validate_fbil  # noqa: PLC0415
    return validate_fbil.main([])


def cmd_serve(ns: argparse.Namespace) -> int:
    import uvicorn
    uvicorn.run("bondengine.api:app", host=ns.host, port=ns.port)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="bondengine", description=__doc__)
    p.add_argument("--version", action="version",
                   version=f"bondengine {__version__} (build {BUILD})")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo", help="end-to-end run on the sample book").set_defaults(
        func=cmd_demo)
    sub.add_parser("verify", help="run system invariants").set_defaults(func=cmd_verify)
    vp = sub.add_parser("validate",
                        help="compare against FBIL's published G-Sec YTMs")
    vp.set_defaults(func=cmd_validate)
    bp = sub.add_parser("bench", help="throughput benchmark")
    bp.add_argument("--rounds", type=int, default=200)
    bp.set_defaults(func=cmd_bench)
    sp = sub.add_parser("serve", help="run the HTTP API")
    sp.add_argument("--host", default="0.0.0.0")
    sp.add_argument("--port", type=int, default=8000)
    sp.set_defaults(func=cmd_serve)
    ns = p.parse_args(argv)
    return ns.func(ns)


if __name__ == "__main__":
    sys.exit(main())
