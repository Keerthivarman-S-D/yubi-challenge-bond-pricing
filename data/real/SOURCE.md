# Where this data came from

**Files**

- `fbil_gsec_2026-11-13.csv` — an excerpt of FBIL's published G-Sec valuation
  for 13-Nov-2026: ISIN, coupon, maturity, clean price and YTM. The published
  table has one row per outstanding G-Sec; this is the first seven rows.
- `fbil_par_2026-11-13.csv` — FBIL's par yield curve for the same date, sampled
  at twelve tenors. FBIL publishes both a semiannual and an annualised column;
  this file keeps the **semiannual** one, because a par bond's coupon rate and
  its semiannual-compounded yield are the same number only in that column.

**Publisher:** Financial Benchmarks India Pvt Ltd (FBIL), which has administered
G-Sec valuation since 31 March 2018, taking over from FIMMDA.
<https://www.fbil.org.in/>

**How to get more:** FBIL publishes a daily file per Mumbai business day,
free of charge with a 7-day lag, viewable on their site. The download endpoint
takes the date directly:

    https://www.fbil.org.in/wasdm/gsec/downloadPublished?date=YYYY-MM-DD

Each file carries two tables: per-ISIN price/YTM, and the par yield curve at
quarter-year steps out to 50 years. Live rates (no lag) are subscription-only.

**Conventions assumed when loading this data** (each is asserted in
`tests/test_real_data.py`):

- **Settlement** is the next business day after the publication date, i.e. T+1.
  The file for Friday 13-Nov-2026 is valued as of Monday 16-Nov-2026. Using the
  publication date itself moves every YTM by 10-80bp, so this is not cosmetic.
- **Day count** is ACT/ACT. FBIL's own methodology uses a cubic-spline curve,
  not a single-bond formula, so the day count has to be inferred; ACT/ACT
  reproduces their published YTMs to 0.27bp where 30/360 leaves 2.6bp mean error.
- **Prices are clean** (per Rs 100 face). Feeding them as dirty prices misses
  every YTM by hundreds of basis points.
- **Issue dates are not published in this file.** G-Secs pay on the maturity
  day-of-month, semiannually, so any issue date on that grid before settlement
  produces an identical cash-flow vector. The loader derives one and the
  resulting schedule is exact — no approximation is made to the coupons.
