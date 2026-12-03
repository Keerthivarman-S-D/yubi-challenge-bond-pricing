# Submission Header: Problem 1 — High-Precision Bond Pricing Engine

**Candidate Name:** Keerthivarman S D
**Institution & Roll Identifier:** Madras Insitute of Technology,Chennai | 2023503014
**GitHub Repository Link:** [https://github.com/keerthi-07/yubi-challenge-bond-pricing](https://github.com/Keerthivarman-S-D/yubi-challenge-bond-pricing)
**Target Commit Hash:** [40-character SHA]

## 1. Problem Definition

A bond desk needs one number every system agrees on. The engine prices
fixed-rate government and corporate bonds — schedules, day counts, clean and
dirty price, yield, duration, convexity, DV01, curve bootstrapping, price
elasticity of demand — bit-identical everywhere. High precision means exact
decimal arithmetic.

## 2. Solution Approach with usecase

A manager holds a 60-bond book: clean prices in; yield, accrued, risk and curve
spread out.

1. A bond is issue, maturity, coupon, frequency and day count. Schedules
   generate backward from maturity, so the last period is full and odd periods
   surface as front stubs.
2. Cash flows come from the bond's own day count, stub-aware; a clean price
   solves to yield, and risk follows from the same flows.
3. Flows can be discounted off a bootstrapped curve for z-spread.

**Trade-offs.** Decimal over float: ~100× slower, but reconciliation errors
vanish. Bracketed Newton over pure Newton: one iteration buys a guaranteed root.
Unadjusted coupon dates: consistent time measures; the calendar handles payment
dates.

## 3. User Interface Design

Three surfaces over one engine: a CLI (`make run`, `verify`, `bench`, `serve`), a
FastAPI service (`/v1/quote`, `/v1/batch`, `/v1/curve/bootstrap`,
`/v1/elasticity`), and the library. Decimals cross HTTP as strings.

## 4. System Architecture & Technical Approach

    Dirty = Σ CF_i · (1 + y/f)^-(w + i − 1)

`w` is the fraction of the current coupon period remaining, so time is measured
in coupon periods — which makes a par bond reprice to 100 on a coupon date. Day
counts: ACT/ACT (ISMA, stub-aware), ACT/365F, ACT/360, 30/360, 30E/360.

One `decimal.Context` (34 digits, ROUND_HALF_UP, trapping) is installed at
import, so every surface computes identically. Discount factors are geometric in
the period index: one power plus one multiplication per step, 4× faster with
1e-32 drift.

The curve bootstraps par instruments with a fixed-point correction, because
interior coupon factors depend on the factor being solved. Interpolation is
log-linear on discount factors — piecewise-constant forwards, so a monotone par
curve cannot produce negative forwards.

## 5. Invariants, Concurrency & Edge Conditions

Asserted by `make verify` and 113 tests:

- Par bond reprices to 100.000 ± 1e-25 on a coupon date; every par input reprices off the curve to 1e-32.
- Dirty = clean + accrued to 1e-30; price strictly decreasing in yield over −4%…+16%.
- Analytic duration and convexity match central finite differences to 1e-8 and 1e-6.
- Round trip clean → yield → clean within 1e-12; repeated pricing is bit-identical.
- No `float(`, `math` or `numpy` in the pricing path (enforced by source scan).

Edge cases: settlement on a coupon date, on issue, a day before maturity, and
on/after maturity (rejected); zero-coupon bonds; negative and 35% yields; leap
days; stubs. The engine is stateless — frozen quotes,
caches over pure functions — hence thread-safe.

## 6. Empirical Benchmarks & Performance Metrics

CPython 3.12, single core, 60-bond book, settle 2026-12-03, 34-digit Decimal (median of 3):

| Workload | Throughput | Per bond |
|---|---|---|
| Dirty price, yield given | ~7,000 bonds/s | 143 µs |
| Full quote (price + risk), yield given | ~2,950 bonds/s | 340 µs |
| Full quote from clean price | ~640 bonds/s | 1,560 µs |

Debian 12, x86_64, no GPU. **Validated against real data:** the seven G-Secs in
FBIL's 13-Nov-2026 valuation file reproduce their published YTMs within 0.27bp
(six of seven); the seventh, eight days to maturity, differs 5.4bp purely from
four-decimal price rounding.

## 7. Trade-Off Analysis & Scalability Limits

Decimal costs ~100× float — the price of determinism. Bisection safeguarding
costs two Newton iterations — the price of a guaranteed root. Backward schedules
cost an odd first period — the price of never moving a maturity.

At 10× (600 bonds, 10 ticks/s ≈ 6,000 quotes/s) one core's
~2,950 leaves HTTP queueing. Bottleneck: `Decimal.__mul__`, ~0.4 µs × ~25 flows
× 7 iterations. Remediation: (1) an i128 fixed-point Rust hot path via PyO3, ~50×
faster, Python kept as the testing oracle; (2) process-pool
parallelism across independent bonds; (3) caching per-instrument schedules and
day-count fractions, ~30%.

## 8. AI Assistance Audit Log

Tools: an LLM assistant for scaffolding, docstrings and tests; financial logic
reviewed by hand.

**Flaw 1 — the Decimal context was never installed.** `numeric.py` declared a
34-digit context but never called `setcontext`, so everything ran at 28 digits.
Raising precision to 40 changed nothing; `getcontext().prec` showed 28. Fix:
install at import.

**Flaw 2 — ACT/ACT measured each period against itself.** Days were divided by
each period's own length, so a 4-month stub was charged a full 6-month coupon
(3.00, not 1.99). Fix: notional-period denominators, long stubs split into
whole periods.
