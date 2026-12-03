from decimal import Decimal as D

import pytest

from bondengine.elasticity import (LinearDemand, LogLinearDemand,
                                   clearing_price, elasticity)
from bondengine.numeric import ValuationError


def test_loglinear_elasticity_is_constant():
    d = LogLinearDemand(D(1000), D("1.8"))
    for p in ["50", "98.75", "150"]:
        assert abs(elasticity(d, D(p)) + D("1.8")) < D("1e-30")


def test_linear_elasticity_matches_analytic_formula():
    d = LinearDemand(D(900_000), D(8000))
    p = D("98.75")
    q = d.quantity(p)
    assert abs(elasticity(d, p) - (-D(8000) * p / q)) < D("1e-20")


def test_elasticity_sign_is_negative():
    assert elasticity(LinearDemand(D(1000), D(3)), D(100)) < 0


def test_clearing_price_solves_supply():
    d = LogLinearDemand(D(500_000), D("1.8"))
    p = clearing_price(d, D(120))
    assert abs(d.quantity(p) - D(120)) < D("1e-15")


def test_zero_quantity_elasticity_raises():
    with pytest.raises(ValuationError):
        elasticity(LinearDemand(D(100), D(2)), D(60))


def test_unbracketed_supply_raises():
    with pytest.raises(ValuationError):
        clearing_price(LinearDemand(D(100), D(2)), D(500))
