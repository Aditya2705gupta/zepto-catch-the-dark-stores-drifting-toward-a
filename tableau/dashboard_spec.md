# Tableau dashboard spec: fresh-quality screen

Aditya publishes this on Tableau Public from the extracts in `data/`. Until then the README shows
`report/chart_drift.png` and `report/chart_methods.png`.

## Data source
- `data/fresh_orders.csv` (store_id, week_start, category, fresh_orders)
- `data/complaints.csv` (complaint_id, store_id, complaint_date, category, sku, reason)
- `data/stores.csv`, `data/store_flags.csv`, `data/audits.csv` (one row per store)

Relationships: fresh_orders ↔ complaints on store_id and category; stores, store_flags and audits on store_id.
Calculated fields:
- `Quality` = `IF [reason] IN ("rotten", "expired", "damaged packet", "bad smell") THEN 1 ELSE 0 END`
- `Week` = `DATETRUNC('week', [complaint_date], 'monday')`
- `Last 4 weeks` = `[Week] >= DATE("2026-11-02")` (on both tables)
- `Rate per 1,000` = `SUM([Quality]) / SUM([fresh_orders]) * 1000`

## Sheets
1. **Store screen** (table): rows store_id, city; columns Rate per 1,000 (bar), change vs prior 4 weeks, SUM(Quality),
   flag_model, audit result. Filter: Last 4 weeks. Colour: flag_model (amber flagged, grey not). Sort: rate descending.
2. **Trend** (line): Week on columns, Rate per 1,000 on rows, one line per store; highlight action from sheet 1.
3. **Driving SKUs** (bar): sku on rows, SUM(Quality) on columns, colour by reason; filtered by the selected store.
4. **Screen vs audit** (bar): method on rows (from `sql/queries.sql` → `screen_vs_audit`, exported as CSV), flagged and
   confirmed side by side.

## Dashboard layout
- Top: one number, "6 of 7 flagged stores failed the audit" (from screen_vs_audit), and the fleet rate.
- Left two thirds: Store screen. Right third: Trend above Driving SKUs.
- Bottom: Screen vs audit.
- Filters on the right: City, Category, Rank by (parameter: rate or count).

## Click steps
1. Connect to Text file → add the five CSVs and draw the relationships above.
2. Create the four calculated fields.
3. Build the four sheets as listed; add a parameter "Rank by" and use it in the sort of sheet 1.
4. New dashboard 1366×900, place sheets as in the layout, add a filter action from sheet 1 to sheets 2 and 3.
5. Publish to Tableau Public and paste the link below.

## Published link
Not published yet.
