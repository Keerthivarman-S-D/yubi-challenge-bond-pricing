# Design notes

## Why Decimal, and why 34 digits

A bond desk's disagreements are almost never about the formula. They are about
the last two digits: a settlement amount off by 0.01, a P&L attribution that
does not tie out, two systems that price the same bond 3 paise apart. Binary
floating point makes those disagreements structural — `0.1 + 0.2 != 0.3` is not
a curiosity, it is a reconciliation ticket.

So the engine is Decimal end to end. `numeric.py` builds one `Context`
(precision 34, `ROUND_HALF_UP`, traps on invalid/divide-by-zero/overflow) and
installs it at import, so the library, the CLI, the HTTP handler and the tests
all compute identically. 34 significant digits is 18 orders of magnitude finer
than a double, and leaves headroom for the ~60 sequential multiplications in a
30-year discounting loop: measured drift is ~1e-32 relative, twenty-four orders
below the 1e-8 price tick.

The cost is speed. `Decimal` is roughly two orders of magnitude slower than
`float`. That trade is stated, measured and paid deliberately — see
"Scalability limits" below.

## Pricing convention

Dirty price at annual yield *y*, frequency *f*:

    Dirty = Σ CF_i · (1 + y/f)^-(w + i - 1)

`w` is the fraction of the current coupon period still to run, so `t` is
measured in coupon periods. `CF_i` comes from the instrument's own day count,
so a 4-month front stub is charged ~2.00 of coupon, not the 3.00 a naive
"one full coupon per period" rule would produce.

Coupon dates are **unadjusted** for pricing and accrual; the business-day
calendar is used for payment dates and settlement validation. This is a real
convention split, not an oversight: adjusting the cash-flow dates would move
`w`, `t` and every risk number for reasons unrelated to the trade. It is
documented, tested (`tests/test_schedule.py`) and reversible.

A consequence worth stating at the defence: a par bond reprices to exactly
100.000 on a coupon date, and to slightly less between coupon dates, because
accrued interest is linear while discounting is compound. That is market
behaviour, not a defect — it is asserted in
`tests/test_pricing.py::test_par_bond_prices_to_exactly_100_on_coupon_date`
for the three conventions where a period is exactly 1/frequency of a year.

## Curve construction

Par bootstrap with a fixed-point correction. Each instrument is solved for its
own discount factor:

    DF(t_n) = (100 − c·Σ_{i<n} DF(t_i)) / (100 + c)

The interior coupon dates are discounted off the curve that is being extended,
so their factors are themselves functions of the unknown. A single-pass solve
is therefore only first-order correct: it reprices its own inputs ~1.5% off in
par yield. The engine iterates that relation to convergence (a contraction),
which brings every par input back to within 1e-32. `make verify` asserts it.

Interpolation is log-linear on discount factors by default, equivalent to
piecewise-constant instantaneous forwards, which cannot produce a negative
forward rate from a monotone par curve. Beyond the last anchor the curve holds
the discount factor flat: no rate information exists out there, and inventing
a slope would manufacture a return.

## Scalability limits at 10×

The bottleneck is `decimal.Decimal.__mul__`: ~0.4 µs per operation at 34
digits, times ~25 cash flows times 7 Newton iterations for a yield solve. At
10× the book (600 bonds, or a 60-bond book at 10× the tick rate) the engine
saturates one core at roughly 1,400 full quotes/second, and the HTTP layer
starts queueing.

Remediation, in the order it would be applied:

1. **Fixed-point hot path in Rust.** i128 with a 1e-18 scale gives 18 decimal
   places — more than any settlement convention needs — and runs ~50× faster
   than Decimal. Exposed via PyO3, with the Python implementation retained as
   the differential-testing oracle: every CI run prices the same book on both
   paths and asserts bit-level agreement.
2. **Vectorise across bonds, not within one.** Cash flows across a book share
   nothing; a batch of 600 is embarrassingly parallel. A process pool sized to
   physical cores scales linearly before any algorithm change is needed.
3. **Precompute per-bond static data.** Schedules, day-count fractions and
   period indices depend only on the instrument, not on the market. Today they
   are rebuilt per quote; a per-instrument cache removes ~30% of the work.

The order matters: measure, then parallelise the cheap axis, then rewrite the
inner loop only where the profile says it pays.

## Rejected alternatives

- **Float with Kahan summation.** Faster, still not exact, and the rounding
  behaviour is platform-dependent. Rejected: determinism is the requirement.
- **Newton alone for the yield solve.** Faster (5 iterations), but can diverge
  or oscillate on deep-discount and long-dated bonds. Rejected in favour of
  Newton *bracketed* by bisection: speed where it is safe, a guaranteed answer
  where it is not.
- **Linear interpolation on zero rates as the default.** Simplest to explain,
  but produces negative forwards on steep curves. Kept as an option
  (`interp="linear_zero"`), not as the default.
