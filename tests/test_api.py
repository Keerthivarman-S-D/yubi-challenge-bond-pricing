from decimal import Decimal as D

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from bondengine.api import app  # noqa: E402

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_quote_endpoint():
    body = {
        "bond": {"bond_id": "API1", "issue": "2024-01-15", "maturity": "2034-01-15",
                 "coupon_rate": "0.06", "frequency": 2, "day_count": "ACT/ACT"},
        "settle": "2026-12-03",
        "ytm": "0.0685",
    }
    r = client.post("/v1/quote", json=body)
    assert r.status_code == 200
    q = r.json()
    assert abs(D(q["dirty_price"]) - D(q["clean_price"]) - D(q["accrued"])) < D("1e-6")
    assert D(q["modified_duration"]) > 0


def test_quote_rejects_both_inputs():
    body = {
        "bond": {"bond_id": "API1", "issue": "2024-01-15", "maturity": "2034-01-15",
                 "coupon_rate": "0.06"},
        "settle": "2026-12-03", "ytm": "0.07", "clean_price": "101",
    }
    assert client.post("/v1/quote", json=body).status_code == 422


def test_curve_endpoint_reprices():
    body = {"curve_date": "2026-12-03",
            "points": [{"maturity": "2029-12-03", "par_yield": "0.07"},
                       {"maturity": "2036-12-03", "par_yield": "0.0725"}]}
    r = client.post("/v1/curve/bootstrap", json=body)
    assert r.status_code == 200
    for chk in r.json()["reprice_checks"]:
        assert abs(D(chk["par_yield_in"]) - D(chk["par_yield_out"])) < D("1e-18")


def test_batch_endpoint():
    bond = {"bond_id": "B", "issue": "2024-01-15", "maturity": "2034-01-15",
            "coupon_rate": "0.06"}
    r = client.post("/v1/batch", json={"bonds": [bond, bond],
                                       "settle": "2026-12-03", "ytm": "0.07"})
    assert r.status_code == 200
    assert r.json()["count"] == 2


def test_elasticity_endpoint():
    r = client.post("/v1/elasticity", json={"kind": "loglinear", "scale": "1000",
                                            "elasticity": "1.8", "price": "98.75"})
    assert r.status_code == 200
    assert abs(D(r.json()["elasticity"]) + D("1.8")) < D("1e-20")
