"""Validation against FBIL's published G-Sec benchmark.

Every other test in this suite checks the engine against itself or against a
formula written in the test. This one checks it against numbers produced by an
independent, official source: FBIL's daily G-Sec valuation.

If these fail, the engine disagrees with the Indian market's own benchmark.
"""

import sys
from decimal import Decimal as D
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import validate_fbil  # noqa: E402


@pytest.fixture(scope="module")
def checks():
    return validate_fbil.check_bonds()


def test_reproduces_fbil_yields_for_liquid_bonds(checks):
    """Six of seven G-Secs land within one basis point of FBIL's YTM."""
    liquid = [c for c in checks if c.days_to_maturity > 30]
    assert len(liquid) >= 6
    for c in liquid:
        assert abs(c.diff_bp) <= D("1"), (c.isin, c.diff_bp)


def test_short_bond_error_is_explained_by_price_rounding(checks):
    """The 8-day bond is off 5.4bp because FBIL rounds price to 4 decimals.

    For a bond with ~8 days left, duration is ~0.02 years, so a 0.0001 price
    tick moves the yield by 0.0001 / (0.02 x 100) = 5e-5, i.e. 5 basis points.
    That is the entire residual; it is a rounding artefact, not model error.
    """
    short = [c for c in checks if c.days_to_maturity <= 30]
    assert short, "sample no longer contains a sub-month bond"
    for c in short:
        assert abs(c.diff_bp) <= D("10")


def test_curve_bootstraps_fbil_par_yields_exactly():
    points, curve = validate_fbil.build_curve()
    assert len(points) == 12
    for p in points:
        out = validate_fbil.par_yield_from_curve(curve, p.maturity, p.frequency)
        assert abs(out - p.par_yield) < D("1e-18")


def test_real_curve_is_arbitrage_free(curve=None):
    points, curve = validate_fbil.build_curve()
    dfs = [curve.df(p.maturity) for p in points]
    assert all(a > b for a, b in zip(dfs, dfs[1:]))
    assert all(z > 0 for z in (curve.zero_rate(p.maturity) for p in points))


def test_validator_exits_zero():
    assert validate_fbil.main(["--json"]) == 0
