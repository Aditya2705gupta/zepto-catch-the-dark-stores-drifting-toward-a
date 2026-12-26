# Flag the dark stores going stale weeks before a food inspector does

An independent project on **Zepto**, built with public information by Aditya Gupta, B.Tech, NSUT.
It is not affiliated with or endorsed by Zepto.

**Live prototype:** https://zepto-catch-the-dark-stores-driftin.vercel.app  ·  **Report:** [report/report.pdf](report/report.pdf)

> Synthetic data, generated to match public facts. Findings are illustrative, not the company's real numbers.

![MUM-07's weekly quality-complaint rate climbs from about 3 to 8 per 1,000 fresh orders while the fleet stays near 2.5](report/chart_drift.png)

## Problem

In November 2026 the Maharashtra FDA suspended the food licence of Zepto's Sakinaka dark store after finding live
cockroaches and expired or damaged food stored with sale stock
([The Statesman](https://www.thestatesman.com/india/maharashtra-fda-fines-blinkit-rs-11-lakh-suspends-zepto-and-bigbasket-food-licences-1503667647.html/amp),
[Outlook Business](https://www.outlookbusiness.com/news/fda-suspends-105-food-business-licences-blinkit-and-zepto-among-them-orders-closure-of-7-outlets)).
For months before, reviews had named rotten vegetables, expired products and damaged packets
([Trustpilot](https://nz.trustpilot.com/review/www.zepto.com?page=6)). Each of those complaints ends in a chat
reply and maybe a refund; nobody counts them against the store they came from.

## The customer

A customer orders vegetables, milk and chicken for dinner from the nearest dark store.

1. The order arrives in minutes. The tomatoes are rotten, or the paneer is past its date.
2. They open order help and report it. A bot answers; at best a refund lands in Zepto Cash.
3. The ticket closes. Nothing tells the store, so the next order from the same shelf is just as bad.
4. They stop ordering fresh food from Zepto, or write a review.

> "They send rotten and smelly vegetables and chicken and the customer chat support does nothing."
> ([Trustpilot, 15 Jul 2026](https://nz.trustpilot.com/review/www.zepto.com?page=6))

Where it hurts: step 3. The customer did their part by reporting it; the signal dies in a refund.

## Product thinking

- **Why this first:** a suspension closes a store outright (about Rs 8.7 lakh of orders a day at the sample's
  2,240 orders a day and Zepto's Rs 387 FY26 order value) and makes national news. The complaints are already
  collected; adding them up costs almost nothing.
- **Success metric:** the share of flagged stores a physical audit confirms as at risk.
  **Guardrail:** flags in stores that pass, per week. A flag is a reason to audit, never an automatic penalty,
  because complaint rates also move with customer mix.
- **Smallest version worth shipping:** three fresh categories (vegetables and fruits, dairy, meat and eggs), one
  state, one table every Monday.
- **Trade-off:** rates, not counts, so a busy store is not punished for being busy. The cost: a small store's rate
  is noisier, so the model only flags a store when its excess is statistically clear (a Poisson z-score). That
  misses a store that runs steadily a little high (PUN-09).
- **Next to test:** whether tagging complaint reasons from free-text chats is accurate enough, on 200
  hand-labelled real tickets, before trusting the rate.

## Business questions

- Which dark stores have the highest quality complaints per 1,000 fresh orders, and which are rising?
- Does ranking by rate pick better audit targets than ranking by raw complaint count?
- Which SKUs and reasons drive each flagged store, so the audit knows what to check first?
- How many weeks of warning would the screen have given before the audit?
- What does a closed store-day cost in orders, against a week of audits?

## Findings

1. **6 of 7 flagged stores fail the audit, against 2 of 7 for "most complaints".** Same audit budget. The model
   finds 6 of the 9 at-risk stores; the 1.5-times rate rule finds 4 (4 of 5 flagged confirmed).
2. **Counts point at busy stores.** 3 of the top 8 stores by raw complaints are the busiest stores with normal rates
   (MUM-02 is 3rd by count, 18th by rate).
3. **A median of 4 weeks of warning.** MUM-07 was flagged on 10 Aug, 16 weeks before the audit; customers filed 615
   more quality complaints there from that week to the end of November. The audit found pests and expired stock
   kept with sale stock.
4. **Small categories hide.** MUM-19's chicken complaints are 2.8 times the fleet's meat rate, but its all-fresh
   rate (2.89) is average. Only the per-category feature catches it.
5. **One or two SKUs drive each flag, mostly "expired".** At MUM-24, Tomato 1 kg is 55% of quality complaints.
6. **What complaints cannot see:** 3 at-risk stores are not flagged, including 2 with pests customers never notice.

![The model picks 7 stores and 6 fail the audit; the rate rule 4 of 5; most complaints 2 of 7](report/chart_methods.png)

## Recommendations

1. **Tag every fresh complaint with store, SKU and reason** and compute the weekly rate. Owner: customer support
   ops with quality analytics. Test: one month of tags against 200 hand-labelled tickets.
2. **Run the screen every Monday in Maharashtra; audit flagged stores within the week using the brief.** Owner:
   quality and food-safety team. Expected: about 6 of 7 audits find a real problem (sample). Test: 8 weeks in shadow
   mode, auditing flagged stores and an equal random sample, and compare hit rates.
3. **Screen each fresh category, not just the total.** Owner: quality analytics. Test: count category-only flags
   the audit confirms.
4. **Keep routine audits.** Owner: dark-store operations. The screen misses problems customers cannot see.

## SQL queries

| Query | Purpose | Rows |
|---|---|---|
| `kpi_overall` | Store count, average orders a day, fleet rate for the last 4 weeks, quality share of complaints | 1 |
| `fleet_weekly_trend` | Fleet rate per week with week-on-week change (LAG) | 26 |
| `store_week_series` | Store × week × category for the last 12 weeks; the prototype recomputes from it | 2,160 |
| `store_screen` | Last 4 weeks vs prior 4 per store, RANK by rate and by count, flags, audit, rupees per closed day | 60 |
| `driving_skus` | Top 2 SKUs per store with share and main reason (ROW_NUMBER, ARRAY_AGG) | 120 |
| `screen_vs_audit` | Precision and recall of each way of picking stores | 3 |
| `lead_time` | Weeks of warning per confirmed store (gaps and islands) | 10 |
| `worst_store_story` | Weekly complaints and running total at the longest-flagged confirmed store | 26 |

## Walkthrough

1. **Customer view** (default): tap "Report an issue" in the phone, pick "Tomato 1 kg" and "Rotten", then "Submit
   report". The timeline beside the phone shows the report counted in MUM-07's rate and the store flagged since 10 Aug.
2. Tap "Today's app" and report again: a bot refund, and the store never hears about it.
3. Flip the switch to the **Zepto team view**: stores ranked by rate with a 12-week sparkline, trend, driving SKUs,
   the flag and the December audit result.
4. Change "Rank by" to raw complaint count: the busy stores rise and "In the top 7 that failed the audit" drops from 6 to 2.
5. Pick "Meat and eggs": MUM-19 moves up. Tap any store for its audit brief, and drag "Days closed" to see the orders a
   suspension would cost against a week of audits.
6. "Check the numbers" links each number to its SQL lines and CSV files. "Guide me" walks through all of this.

## Tested with

| Scenario (PLAN.md) | Expected | Result |
|---|---|---|
| Quiet fleet: 30 stores at the same rate | At most 1 store flagged; rate rule flags none | Pass |
| A busy, clean store at 3× volume | Top by raw count, not flagged | Pass |
| One store drifting in dairy only | Flagged, dairy named as the worst category | Pass |

Plus: data reproduces from the seed, every query returns rows on Neon, and the model beats "most complaints" with the
same number of audits (`tests/test_project.py`).

## How I used AI

Claude wrote the generator, the SQL, the model, the prototype and the first drafts of this README and the report. I
checked the 4-week windows by hand (MUM-07: 205 quality complaints over 28,631 fresh orders = 7.16 per 1,000, the same
in the SQL, the model file and the prototype) and read each flagged store's SKUs against the planted drift. One
correction: the first model gated each category on a 1.2-times rate ratio and flagged 4 stores in a test fleet where
nothing was wrong, because meat counts are small and noisy. I changed the gate to Poisson z-scores, and the quiet-fleet
test passes. The audit brief in the prototype is drafted by rules from the complaint reasons, not by a language model.

## Decisions

- **One state, 60 stores, 26 weeks.** The idea's first version is one state; Maharashtra is where the FDA acted. 60
  stores keeps the table readable and the data small enough to serve as JSON.
- **Rate per 1,000 orders containing the category.** An order with vegetables and dairy counts once in each, so
  "fresh orders" for all categories is a sum of category orders. Simpler than tracking order baskets.
- **A synthetic audit of every store** as ground truth, so the screen can be scored on precision and recall. In real
  use only flagged stores (plus a random sample) would be audited.
- **"Most complaints" gets the same number of picks as the model,** so the comparison is at equal audit cost.
- **Rules, not an LLM, for the audit brief.** The build has no internet and no AI outputs were fetched; a rule per
  complaint reason is transparent and checkable.
- **Store IDs, not neighbourhood names,** so no synthetic store reads as a real Zepto location.
- **Font:** Figtree, the design master's default. I could not check Zepto's website font without web access. The
  accent purple is taken from the logo file.
- **Audit cost (Rs 10,000) and suspension length (7 days)** are my assumptions, shown as sliders.

## Limitations

- Synthetic data: the drifts and the audit results are my assumptions; only store count, throughput, order value and
  the FDA findings come from public sources. Real precision will differ.
- Real complaint reasons come from free-text chats and would need tagging, which adds errors the sample does not have.
- Complaints cannot see everything: 3 of 9 at-risk stores are not flagged.
- There was no phone walk-through for this project; the customer journey comes from reviews in Muse's research
  (Trustpilot, Play Store via AppBrain).
- The weekly refresh job in `.github/workflows` expects a live scraper; this project has no live source, so the data
  only changes when `generate_dataset.py` is re-run.

## Reproduce

Needs a Postgres connection string in `.env` as `DATABASE_URL` (a free Neon database works).

```bash
pip install -r requirements.txt
python generate_dataset.py      # writes data/*.csv (fixed seed) and runs the model (data/store_flags.csv)
python helpers.py               # loads the CSVs into Postgres and runs every query in sql/queries.sql
python -m pytest -q
```

`python report/make_charts.py` redraws the two charts from the queries.
