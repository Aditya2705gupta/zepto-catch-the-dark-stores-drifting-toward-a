# Plan: a weekly fresh-quality screen for dark stores

## Who uses it at Zepto
The quality and food-safety team, and dark-store operations leads for one state (Maharashtra first). They run it
every Monday and pick which stores get a physical audit that week.

## The one question
Which dark stores are drifting toward a food-safety failure, judged by quality complaints per 1,000 fresh
orders, and are they worth an audit before an inspector finds the problem?

Why this question: in Nov 2026 the Maharashtra FDA suspended the food licence of Zepto's Sakinaka dark store
(live cockroaches, expired and damaged food stored with sale stock), while reviews had been reporting rotten
vegetables, expired products and damaged packets for months (RESEARCH.md, sections 1 and 2).

## Data model (synthetic, fixed seed, shaped to public facts)
- `stores.csv`: 60 Maharashtra dark stores (store_id, city, orders_per_day). Volume centred on ~2,140 orders per
  store per day (Q4 FY26, RESEARCH.md).
- `fresh_orders.csv`: store × week × category (vegetables and fruits, dairy, meat and eggs): orders that
  contained that category. 26 weeks, 1 Jun to 29 Nov 2026.
- `complaints.csv`: one row per complaint: store, date, category, SKU, reason. Quality reasons: rotten, expired,
  damaged packet, bad smell. Non-quality reasons (missing item, wrong item, late) are in the log too, so the SQL
  must filter them out.
- `audits.csv`: a synthetic audit sweep of all 60 stores in the first week of Dec 2026: at risk or pass, and the
  main finding. This is the ground truth the screen is scored against.
- `store_flags.csv`, `flag_history.csv`: written by the model (below).

Planted patterns (my assumptions, there to check the screen finds them): 6 stores whose fresh complaint rate
drifts up from different weeks and is driven by one or two SKUs; 3 very busy stores with normal rates (top by raw
count, a trap); 2 stores that run high but stable; 1 store with a one-week bad batch; 2 at-risk stores that
complaints cannot see (pests customers never notice).

## Analysis
- SQL (Postgres on Neon, 8 named queries): weekly fleet trend with LAG, the store screen (last 4 weeks vs prior
  4, RANK by rate and by count), driving SKUs (ROW_NUMBER), the store-week series for the prototype, the
  screen against the audit (precision and recall per method), lead time (first flagged week), revenue at risk per
  suspended store-day, running total of complaints at the worst store.
- Python (`model/anomaly.py`): per store features at an as-of week: 4-week rate against the fleet, change on the
  prior 4 weeks, Poisson z-score against the store's own earlier baseline, expired share. Three methods scored
  against the audit: (1) top stores by raw complaint count, (2) a rate rule (1.5× the fleet), (3) an
  IsolationForest anomaly flag gated to stores above the fleet rate. Backtest from week 9 to 26 gives the lead
  time: how many weeks before the audit each confirmed store was first flagged.
- Business: orders and GMV at risk per suspended store-day = the store's orders per day × ₹387 AOV (FY26),
  against an assumed audit cost. Suspension length and audit cost are assumptions the user can change.

## Prototype screen
Top: the Today / Fix flowchart. One switch: Customer view (a Zepto-style phone: report rotten tomatoes, today's
dead end vs the fix where the report counts toward the store's rate) and Zepto team view (stores ranked by
quality-complaint rate with a 12-week sparkline, trend arrow, driving SKUs, flag badge; filters for city,
category and rank-by; a rules-drafted audit brief for the selected store; sliders for suspension days and audit
cost; screen-vs-audit KPIs; Check the numbers).

## Three test scenarios (different from the main data)
1. Quiet fleet: every store at the same rate. The screen should flag at most one store.
2. A busy but clean store at 3× volume and the fleet rate: top by raw count, not flagged by the screen.
3. One store drifting in dairy only: flagged, with dairy as its driving category.

## Headline number
Of the stores the screen flags in the last week of Nov 2026, the share the audit confirms as at risk, against
the share for "most complaints" ranking; plus the median weeks of warning before the audit.
