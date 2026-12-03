"""HTTP surface (FastAPI).

The API is a thin adapter: it parses, validates, delegates to the engine and
serialises Decimals as strings so no precision is lost between client and
server. No business logic lives here.

Run:  uvicorn bondengine.api:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal as D
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator

from . import __version__
from .bond import Bond
from .curve import CurvePoint, bootstrap_zero_curve, par_yield_from_curve
from .daycount import DayCount
from .elasticity import LinearDemand, LogLinearDemand, elasticity
from .engine import PricingEngine
from .numeric import PRECISION, ValuationError

app = FastAPI(
    title="bondengine",
    version=__version__,
    description="Deterministic fixed-rate bond pricing, risk and curve bootstrap. "
                "Send Decimals as JSON strings to preserve precision.",
)


class BondIn(BaseModel):
    bond_id: str
    issue: date
    maturity: date
    coupon_rate: D
    frequency: int = 2
    day_count: DayCount = DayCount.ACT_ACT_ISMA
    face: D = D(100)
    eom_rule: bool = False

    def to_bond(self) -> Bond:
        return Bond(bond_id=self.bond_id, issue=self.issue, maturity=self.maturity,
                    coupon_rate=self.coupon_rate, frequency=self.frequency,
                    day_count=self.day_count, face=self.face, eom_rule=self.eom_rule)


class QuoteRequest(BaseModel):
    bond: BondIn
    settle: date
    ytm: D | None = None
    clean_price: D | None = None

    @field_validator("ytm", "clean_price")
    @classmethod
    def _one_of(cls, v: D | None) -> D | None:
        return v


class BatchRequest(BaseModel):
    bonds: list[BondIn] = Field(min_length=1, max_length=10_000)
    settle: date
    ytm: D | None = None


class CurvePointIn(BaseModel):
    maturity: date
    par_yield: D
    frequency: int = 2


class CurveRequest(BaseModel):
    curve_date: date
    points: list[CurvePointIn] = Field(min_length=1, max_length=64)
    interp: Literal["loglinear_df", "linear_zero"] = "loglinear_df"


class ElasticityRequest(BaseModel):
    kind: Literal["linear", "loglinear"] = "loglinear"
    scale: D = D(1000)
    elasticity: D = D(1.5)
    price: D


@app.get("/health")
def health() -> dict[str, object]:
    return {"status": "ok", "version": __version__, "decimal_precision": PRECISION}


@app.post("/v1/quote")
def quote(req: QuoteRequest) -> dict[str, object]:
    engine = PricingEngine()
    try:
        q = engine.quote(req.bond.to_bond(), req.settle,
                         ytm=req.ytm, clean=req.clean_price)
    except ValuationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return q.to_dict()


@app.post("/v1/batch")
def batch(req: BatchRequest) -> dict[str, object]:
    engine = PricingEngine()
    out = []
    try:
        for b in req.bonds:
            bond = b.to_bond()
            q = engine.quote(bond, req.settle, ytm=req.ytm) if req.ytm is not None \
                else engine.quote(bond, req.settle, clean=D(100))
            out.append(q.to_dict())
    except ValuationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"count": len(out), "quotes": out}


@app.post("/v1/curve/bootstrap")
def curve_bootstrap(req: CurveRequest) -> dict[str, object]:
    try:
        curve = bootstrap_zero_curve(
            req.curve_date,
            [CurvePoint(p.maturity, p.par_yield, p.frequency) for p in req.points],
            req.interp,
        )
    except ValuationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    checks = [
        {"maturity": p.maturity.isoformat(),
         "par_yield_in": str(p.par_yield),
         "par_yield_out": str(par_yield_from_curve(curve, p.maturity, p.frequency))}
        for p in sorted(req.points, key=lambda x: x.maturity)
    ]
    return {"curve": curve.describe(), "reprice_checks": checks}


@app.post("/v1/elasticity")
def demand_elasticity(req: ElasticityRequest) -> dict[str, object]:
    curve = (LogLinearDemand(req.scale, req.elasticity) if req.kind == "loglinear"
             else LinearDemand(req.scale, req.elasticity))
    try:
        return {"price": str(req.price),
                "quantity": str(curve.quantity(req.price)),
                "elasticity": str(elasticity(curve, req.price))}
    except ValuationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
