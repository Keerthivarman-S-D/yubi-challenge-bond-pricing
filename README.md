# bondengine — Problem 1: High-Precision Bond Pricing Engine

A deterministic, Decimal-only pricing engine for fixed-rate government and
corporate bonds: coupon schedules, five day-count conventions, clean/dirty
price, yield, duration, convexity, DV01, zero-curve bootstrapping and price
elasticity of demand.

Every number is computed with `decimal.Decimal` at 34 significant digits inside
a pinned context. No binary float exists anywhere on the pricing path, so the
same inputs produce the same digits on every machine, every run.

---

## Python version

**CPython 3.12** is the supported, tested interpreter and what the Dockerfile
pins. The pricing engine needs nothing else — no packages at all.

- **Python 3.12+:** `pip install -r requirements.lock` (exact pins, verified to
  resolve from scratch and to pass all 118 tests).
- **Python 3.14:** `pydantic_core` 2.27.2 has no 3.14 wheel, so the 3.12 lock
  cannot install there. Use `requirements-py314.lock` (resolved for 3.14, every
  package has a wheel, but not executed by the author), or install Python 3.12.

Either way, `python3 run.py`, `run.py verify` and `run.py validate` work with no
installations at all.

## One-command execution

```bash
python3 run.py
```

No install, no build, no `PYTHONPATH`, no `make` required — `run.py` puts `src/`
on the path and runs the whole pipeline end to end in **~1.1 seconds** (measured,
budget 3 minutes): bootstraps a zero curve from six par instruments, prices 60
bonds from their quoted clean prices, and prints the risk ladder plus a
demand-elasticity example.

Equivalents:

```bash
./run.sh                                   # POSIX shell
make run                                   # if make is installed
PYTHONPATH=src python3 -m bondengine demo  # if src/ is already on the path
docker build -t bondengine:1.0.0 . && docker run --rm bondengine:1.0.0 demo
```

## Other entry points

| Command | What it does |
|---|---|
| `python3 run.py` | end-to-end demo on `data/` |
| `python3 run.py verify` | the six system invariants; exits non-zero on violation |
| `make test` / `pytest` | 113 automated tests (unit, edge, invariant, API) |
| `python3 run.py validate` | compare against FBIL's published G-Sec YTMs |
| `python3 run.py bench` | three-tier throughput measurement |
| `python3 run.py serve` | HTTP API on `:8000` (`/docs` for OpenAPI) |

## Execution flow

```
data/sample_bonds.csv ──► Bond(issue, maturity, coupon, frequency, day count)
                              │
                              ├─► schedule.coupon_dates()      backward from maturity
                              ├─► daycount.year_fraction()     per period, stub-aware
                              └─► CashFlow[]                   coupon + principal
                                        │
  yield ──► pricing.dirty_price() ──────┤
            base = 1 + y/f              │   dirty = Σ CF_i · base^-(w+i-1)
            incremental discounting    │
                                        ▼
  clean = dirty − accrued ◄──── accrued_interest()
                                        │
                                        ├─► risk.risk_metrics()   MacDur, ModDur, convexity, DV01
                                        ├─► curve.price_off_curve() + z_spread()
                                        └─► engine.Quote          one immutable snapshot
```

Curve path: `data/par_curve.csv` → `bootstrap_zero_curve()` → `ZeroCurve` →
discount factors → `z_spread()`, `key_rate_durations()`.

## Repository layout

```
yubi-challenge-bond-pricing/
├── README.md
├── SUBMISSION.md
├── Dockerfile
├── Makefile
├── run.py                     # zero-setup entry point
├── run.sh
├── pyproject.toml
├── requirements.lock          # exact pins, CPython 3.12 (tested)
├── requirements-py314.lock    # exact pins, CPython 3.14 (resolved only)
├── data/
│   ├── sample_bonds.csv       # 60-bond evaluation book (synthetic)
│   ├── par_curve.csv          # 6-instrument par curve (synthetic)
│   └── real/                  # FBIL G-Sec valuation, 13-Nov-2026
│       ├── fbil_gsec_2026-11-13.csv
│       ├── fbil_par_2026-11-13.csv
│       └── SOURCE.md          # provenance + loading conventions
├── tools/validate_fbil.py     # engine vs. the official Indian benchmark
├── docs/DESIGN.md             # conventions, decisions, rejected alternatives
├── src/bondengine/
│   ├── numeric.py             # Decimal context, quantisation, day arithmetic
│   ├── daycount.py            # ACT/ACT ISMA, ACT/365F, ACT/360, 30/360, 30E/360
│   ├── calendar.py            # holidays, business-day rolling
│   ├── schedule.py            # backward coupon generation, EOM, stubs
│   ├── bond.py                # instrument + cash-flow construction
│   ├── pricing.py             # price ↔ yield, accrued interest
│   ├── risk.py                # duration, convexity, DV01
│   ├── curve.py               # bootstrap, interpolation, z-spread, key rates
│   ├── elasticity.py          # price elasticity of demand
│   ├── engine.py              # Quote assembly, batch pricing
│   ├── api.py                 # FastAPI surface
│   └── __main__.py            # CLI: demo / verify / bench / serve
└── tests/                     # 113 tests
```

## HTTP API

```bash
python3 run.py serve
curl -s localhost:8000/v1/quote -H 'content-type: application/json' -d '{
  "bond": {"bond_id":"X","issue":"2024-01-15","maturity":"2034-01-15",
           "coupon_rate":"0.06","frequency":2,"day_count":"ACT/ACT"},
  "settle":"2026-12-03","ytm":"0.0685"}'
```

Decimals travel as JSON **strings** so no precision is lost in transport.

## Checked against real market data

`data/real/` holds an excerpt of **FBIL's** published G-Sec valuation for
13-Nov-2026 — the benchmark India's own market uses. FBIL publishes both a clean
price and a YTM for every outstanding G-Sec, so the check is independent of this
codebase: take their price, run it through the engine, compare the yield.

```bash
python3 run.py validate
```

```
ISIN          maturity      days     price   FBIL %  engine %  diff bp
IN0020140060  2026-11-24       8  100.0534   5.6037    5.5495    -5.42
IN0020060078  2027-02-15      91  100.4977   6.1166    6.1173     0.07
IN0020170026  2027-05-15     180   99.9619   6.8687    6.8686    -0.01
IN0020240043  2027-05-27     192  100.0041   7.0052    7.0053     0.01
IN0020220037  2027-06-20     216  100.3031   6.8344    6.8332    -0.12
IN0020070036  2027-08-02     259  100.8996   6.9168    6.9182     0.14
IN0020070069  2027-09-21     309  100.9666   7.0657    7.0630    -0.27

Par curve bootstrapped: 12 instruments, worst reprice error 2.34e-28 bp
max error, >30d to maturity : 0.27 bp (tolerance 1 bp)
max error, all bonds        : 5.42 bp (tolerance 10 bp)
PASS
```

Six of seven bonds agree to **under 0.3 basis points**. The eight-day bond is
off 5.4bp for a reason that can be shown arithmetically rather than waved away:
its duration is ~0.02 years, so one tick of a four-decimal price moves its yield
by `0.0001 / (0.02 x 100)` = 5 bp. That is the entire residual.
`tests/test_real_data.py` asserts both facts, so the tolerance cannot be quietly
widened.

Loading conventions — T+1 settlement, ACT/ACT, clean prices, derived issue dates
— are in `data/real/SOURCE.md`, along with how to pull any other day's file from
FBIL (free, 7-day lag).

## Measured performance

60-bond book, settle 2026-12-03, CPython 3.12, single core:

| Workload | Throughput | Per bond |
|---|---|---|
| Dirty price, yield given | ~7,000 bonds/s | 143 µs |
| Full quote (price + all risk), yield given | ~2,950 bonds/s | 340 µs |
| Full quote from clean price (yield solve) | ~640 bonds/s | 1,560 µs |

Median of three runs; run-to-run spread is ±15% on a shared CPU. Reproduce with
`python3 run.py bench`. These are the honest numbers for pure-Python
`Decimal`; `docs/DESIGN.md` sets out the fixed-point fast path that removes the
bottleneck at 10× scale.

## Conventions supported

- **Day count**: ACT/ACT (ISMA, stub-aware), ACT/365F, ACT/360, 30/360 (bond
  basis), 30E/360 (Eurobond).
- **Frequency**: annual, semiannual, quarterly, monthly.
- **Schedules**: backward from maturity, end-of-month rule, short and long
  front stubs.
- **Pricing**: street convention on unadjusted coupon dates; clean, dirty and
  accrued reported separately.
- **Curve**: par bootstrap with a fixed-point correction, log-linear discount
  factors (default) or linear zero rates, z-spread, key-rate durations.

## Licence

Submitted for the Yubi Engineering Campus Challenge.
#   y u b i - c h a l l e n g e - b o n d - p r i c i n g  
 