-- Every query starts with "-- name: <query_name>". helpers.py runs them by name.
-- Postgres (Neon). helpers.py sets the search_path to this project's schema, so use bare table names.
-- Quality complaints = rotten, expired, damaged packet, bad smell. Missing, wrong and late are left out.
-- Rate = quality complaints per 1,000 fresh orders (orders containing vegetables and fruits, dairy, or meat and eggs).

-- name: kpi_overall
WITH last_wk AS (SELECT MAX(week_start::date) AS w FROM fresh_orders),
o AS (SELECT SUM(fresh_orders) AS fresh_orders FROM fresh_orders, last_wk WHERE week_start::date > w - 28),
c AS (
  SELECT COUNT(*) FILTER (WHERE reason IN ('rotten', 'expired', 'damaged packet', 'bad smell')) AS quality,
         COUNT(*) AS all_complaints
  FROM complaints, last_wk WHERE complaint_date::date >= w - 21
)
SELECT (SELECT COUNT(*) FROM stores) AS stores,
       (SELECT ROUND(AVG(orders_per_day)) FROM stores) AS avg_orders_per_day,
       (SELECT COUNT(*) FROM complaints) AS complaints_26w,
       o.fresh_orders AS fresh_orders_4w, c.quality AS quality_4w,
       ROUND(1000.0 * c.quality / o.fresh_orders, 2) AS fleet_rate_4w,
       ROUND(100.0 * c.quality / c.all_complaints, 1) AS quality_share_pct,
       (SELECT MAX(week_start) FROM fresh_orders) AS last_week
FROM o, c;

-- name: fleet_weekly_trend
WITH q AS (
  SELECT complaint_date::date - (EXTRACT(ISODOW FROM complaint_date::date)::int - 1) AS week_start, COUNT(*) AS quality
  FROM complaints
  WHERE reason IN ('rotten', 'expired', 'damaged packet', 'bad smell')
  GROUP BY 1
),
o AS (SELECT week_start::date AS week_start, SUM(fresh_orders) AS fresh_orders FROM fresh_orders GROUP BY 1)
SELECT o.week_start, o.fresh_orders, q.quality,
       ROUND(1000.0 * q.quality / o.fresh_orders, 2) AS rate,
       ROUND(1000.0 * q.quality / o.fresh_orders - LAG(1000.0 * q.quality / o.fresh_orders) OVER (ORDER BY o.week_start), 2) AS change_vs_last_week
FROM o JOIN q USING (week_start)
ORDER BY o.week_start;

-- name: store_week_series
-- Last 12 weeks per store and category: the prototype recomputes rates, trends and ranks from these rows.
WITH last_wk AS (SELECT MAX(week_start::date) AS w FROM fresh_orders),
q AS (
  SELECT store_id, category, complaint_date::date - (EXTRACT(ISODOW FROM complaint_date::date)::int - 1) AS week_start,
         COUNT(*) AS quality
  FROM complaints
  WHERE reason IN ('rotten', 'expired', 'damaged packet', 'bad smell')
  GROUP BY 1, 2, 3
)
SELECT o.store_id, s.city, o.week_start::date AS week_start, o.category, o.fresh_orders, COALESCE(q.quality, 0) AS quality
FROM fresh_orders o
JOIN stores s USING (store_id)
CROSS JOIN last_wk
LEFT JOIN q ON q.store_id = o.store_id AND q.category = o.category AND q.week_start = o.week_start::date
WHERE o.week_start::date > last_wk.w - 84
ORDER BY o.store_id, o.week_start, o.category;

-- name: store_screen
-- One row per store: last 4 weeks against the prior 4, ranked by rate and by raw count, with the flags and the audit.
WITH last_wk AS (SELECT MAX(week_start::date) AS w FROM fresh_orders),
o AS (
  SELECT store_id,
         SUM(fresh_orders) FILTER (WHERE week_start::date > w - 28) AS orders_4w,
         SUM(fresh_orders) FILTER (WHERE week_start::date <= w - 28 AND week_start::date > w - 56) AS orders_prior
  FROM fresh_orders, last_wk GROUP BY store_id
),
q AS (
  SELECT store_id,
         COUNT(*) FILTER (WHERE complaint_date::date >= w - 21) AS quality_4w,
         COUNT(*) FILTER (WHERE complaint_date::date < w - 21 AND complaint_date::date >= w - 49) AS quality_prior
  FROM complaints, last_wk
  WHERE reason IN ('rotten', 'expired', 'damaged packet', 'bad smell')
  GROUP BY store_id
),
r AS (
  SELECT s.store_id, s.city, s.orders_per_day, q.quality_4w,
         1000.0 * q.quality_4w / o.orders_4w AS rate_4w,
         1000.0 * q.quality_prior / o.orders_prior AS rate_prior
  FROM stores s JOIN o USING (store_id) JOIN q USING (store_id)
)
SELECT r.store_id, r.city, r.orders_per_day, r.quality_4w,
       ROUND(r.rate_4w, 2) AS rate_4w, ROUND(r.rate_prior, 2) AS rate_prior,
       ROUND(100 * (r.rate_4w - r.rate_prior) / r.rate_prior, 1) AS change_pct,
       RANK() OVER (ORDER BY r.rate_4w DESC) AS rank_by_rate,
       RANK() OVER (ORDER BY r.quality_4w DESC) AS rank_by_count,
       f.worst_cat, ROUND(f.worst_cat_ratio::numeric, 2) AS worst_cat_ratio, ROUND(f.anomaly_score::numeric, 3) AS anomaly_score,
       f.flag_model, f.flag_rate, f.flag_count,
       r.orders_per_day * 387 AS gmv_per_closed_day,  -- Rs 387 AOV, FY26
       a.result AS audit_result, a.finding AS audit_finding
FROM r
JOIN store_flags f USING (store_id)
JOIN audits a USING (store_id)
ORDER BY r.rate_4w DESC;

-- name: driving_skus
-- The two SKUs with the most quality complaints per store in the last 4 weeks, and their most common reason.
WITH last_wk AS (SELECT MAX(week_start::date) AS w FROM fresh_orders),
q AS (
  SELECT store_id, category, sku, reason, COUNT(*) AS n
  FROM complaints, last_wk
  WHERE reason IN ('rotten', 'expired', 'damaged packet', 'bad smell') AND complaint_date::date >= w - 21
  GROUP BY 1, 2, 3, 4
),
by_sku AS (
  SELECT store_id, category, sku, SUM(n) AS complaints,
         (ARRAY_AGG(reason ORDER BY n DESC, reason))[1] AS main_reason,
         ROUND(100.0 * SUM(n) / SUM(SUM(n)) OVER (PARTITION BY store_id), 1) AS share_pct
  FROM q GROUP BY 1, 2, 3
),
ranked AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY store_id ORDER BY complaints DESC, sku) AS rn FROM by_sku
)
SELECT store_id, rn, category, sku, complaints, main_reason, share_pct
FROM ranked WHERE rn <= 2
ORDER BY store_id, rn;

-- name: screen_vs_audit
-- How many of the stores each method picks does the audit confirm (precision), and how many at-risk stores it finds (recall).
WITH m AS (
  SELECT 'Model: anomaly flag' AS method, store_id FROM store_flags WHERE flag_model
  UNION ALL SELECT 'Rate rule: 1.5x the fleet', store_id FROM store_flags WHERE flag_rate
  UNION ALL SELECT 'Most complaints', store_id FROM store_flags WHERE flag_count
),
total AS (SELECT COUNT(*) AS at_risk FROM audits WHERE result = 'at risk')
SELECT m.method, COUNT(*) AS flagged,
       COUNT(*) FILTER (WHERE a.result = 'at risk') AS confirmed,
       ROUND(100.0 * COUNT(*) FILTER (WHERE a.result = 'at risk') / COUNT(*), 1) AS precision_pct,
       total.at_risk,
       ROUND(100.0 * COUNT(*) FILTER (WHERE a.result = 'at risk') / total.at_risk, 1) AS recall_pct
FROM m JOIN audits a USING (store_id) CROSS JOIN total
GROUP BY m.method, total.at_risk
ORDER BY precision_pct DESC;

-- name: lead_time
-- Weeks of warning: for each audit-confirmed store still flagged in the last week, the start of its unbroken run of
-- flagged weeks (gaps and islands), per method.
WITH h AS (
  SELECT store_id, week_start::date AS week_start, 'model' AS method, flag_model AS flagged FROM flag_history
  UNION ALL SELECT store_id, week_start::date, 'rate', flag_rate FROM flag_history
),
islands AS (  -- consecutive flagged weeks share the same week number minus row number
  SELECT store_id, method, week_start,
         (week_start - DATE '2026-06-01') / 7 - ROW_NUMBER() OVER (PARTITION BY store_id, method ORDER BY week_start) AS island
  FROM h WHERE flagged
),
runs AS (
  SELECT store_id, method, MIN(week_start) AS first_week, MAX(week_start) AS last_week, COUNT(*) AS weeks
  FROM islands GROUP BY store_id, method, island
)
SELECT r.store_id, r.method, r.first_week AS flagged_since, r.weeks AS weeks_of_warning, a.finding
FROM runs r
JOIN audits a USING (store_id)
WHERE a.result = 'at risk' AND r.last_week = (SELECT MAX(week_start::date) FROM flag_history)
ORDER BY r.method, r.weeks DESC, r.store_id;

-- name: worst_store_story
-- The audit-confirmed store the model flagged for the most weeks: complaints per week and the running total
-- customers had filed, week by week, with the weeks it was flagged.
WITH top AS (
  SELECT h.store_id FROM flag_history h JOIN audits a USING (store_id)
  WHERE a.result = 'at risk' AND h.flag_model
  GROUP BY h.store_id ORDER BY COUNT(*) DESC, h.store_id LIMIT 1
),
q AS (
  SELECT complaint_date::date - (EXTRACT(ISODOW FROM complaint_date::date)::int - 1) AS week_start, COUNT(*) AS quality
  FROM complaints JOIN top USING (store_id)
  WHERE reason IN ('rotten', 'expired', 'damaged packet', 'bad smell')
  GROUP BY 1
),
o AS (SELECT week_start::date AS week_start, SUM(fresh_orders) AS fresh_orders FROM fresh_orders JOIN top USING (store_id) GROUP BY 1)
SELECT (SELECT store_id FROM top) AS store_id, o.week_start, q.quality,
       ROUND(1000.0 * q.quality / o.fresh_orders, 2) AS rate,
       SUM(q.quality) OVER (ORDER BY o.week_start) AS running_complaints,
       COALESCE(h.flag_model, FALSE) AS flagged
FROM o JOIN q USING (week_start)
LEFT JOIN flag_history h ON h.store_id = (SELECT store_id FROM top) AND h.week_start::date = o.week_start
ORDER BY o.week_start;
