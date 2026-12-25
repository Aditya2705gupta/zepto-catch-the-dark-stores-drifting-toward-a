"""Synthetic fresh-order and complaint data for 60 Maharashtra dark stores, 26 weeks (1 Jun to 29 Nov 2026).
Fixed seed, so it reproduces exactly. Synthetic: not Zepto data.

Shaped to public facts (RESEARCH.md):
- ~2,140 orders per dark store per day, Q4 FY26 (Times of India / Angel One, from Zepto's UDRHP)
- the Nov 2026 Maharashtra FDA action: live cockroaches and expired/damaged food stored with sale stock
  (The Statesman), and reviews naming rotten vegetables/chicken, expired items and damaged packets (Trustpilot)
Everything else (fresh shares, complaint rates, which stores drift) is my assumption, listed below.
"""
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
DATA = Path(__file__).parent / "data"
START = date(2026, 6, 1)          # a Monday
WEEKS = 26                        # last week starts 23 Nov 2026
AUDIT_DATE = date(2026, 12, 2)    # synthetic audit sweep, first week of Dec 2026

# Assumptions: share of orders that contain each fresh category, and the normal quality-complaint rate per
# 1,000 orders containing it.
SHARE = {"Vegetables and fruits": 0.22, "Dairy": 0.18, "Meat and eggs": 0.05}
BASE_RATE = {"Vegetables and fruits": 3.0, "Dairy": 1.4, "Meat and eggs": 3.5}
SKUS = {
    "Vegetables and fruits": ["Tomato 1 kg", "Onion 1 kg", "Potato 1 kg", "Spinach bunch", "Banana 6 pcs", "Coriander bunch"],
    "Dairy": ["Toned milk 500 ml", "Curd 400 g", "Paneer 200 g", "Butter 100 g"],
    "Meat and eggs": ["Chicken curry cut 500 g", "Chicken breast 450 g", "Eggs 6 pcs", "Rohu fish 500 g"],
}
# Normal reason mix per category, and the mix of the extra complaints when a store drifts (more expired stock).
REASONS = {
    "Vegetables and fruits": {"rotten": .55, "damaged packet": .20, "expired": .05, "bad smell": .20},
    "Dairy": {"rotten": .10, "damaged packet": .40, "expired": .35, "bad smell": .15},
    "Meat and eggs": {"rotten": .30, "damaged packet": .25, "expired": .10, "bad smell": .35},
}
DRIFT_REASONS = {"expired": .45, "rotten": .35, "damaged packet": .10, "bad smell": .10}
OTHER_REASONS = {"missing item": .6, "wrong item": .25, "late delivery": .15}
OTHER_RATE = 1.2                  # non-quality complaints per 1,000 fresh orders (noise the SQL must filter out)
CITIES = {"Mumbai": ("MUM", 30, 2300), "Pune": ("PUN", 15, 2100), "Thane": ("THN", 10, 2000), "Nagpur": ("NAG", 5, 1700)}

# Planted patterns: what the screen should find (and what it should not be fooled by).
DRIFT = {  # store: (first week index, {category: [driving SKUs]}, rate multiple reached in the last week)
    "MUM-07": (6, {"Vegetables and fruits": ["Tomato 1 kg"], "Dairy": ["Paneer 200 g"]}, 3.0),
    "MUM-19": (14, {"Meat and eggs": ["Chicken curry cut 500 g"]}, 4.0),
    "PUN-04": (16, {"Dairy": ["Paneer 200 g", "Curd 400 g"]}, 4.0),
    "THN-03": (17, {"Vegetables and fruits": ["Spinach bunch", "Coriander bunch"]}, 3.5),
    "NAG-02": (18, {"Vegetables and fruits": ["Banana 6 pcs", "Onion 1 kg"]}, 3.5),
    "MUM-24": (19, {"Vegetables and fruits": ["Tomato 1 kg"], "Meat and eggs": ["Eggs 6 pcs"]}, 4.0),
}
BUSY = {"MUM-02": 1.8, "MUM-11": 1.8, "PUN-01": 1.8}     # very busy, normal rate: top by raw count
CHRONIC = {"PUN-09": 1.7, "MUM-28": 1.6}                  # high but stable (customer mix)
SPIKE = {"THN-07": (21, "Dairy", "Toned milk 500 ml", 6.0)}  # one bad batch, one week
SILENT = {"NAG-04", "PUN-12"}                             # at risk, but nothing customers would notice
FINDINGS = {
    "MUM-07": "Pests; expired stock kept with sale stock", "MUM-19": "Cold room above 4 C for meat",
    "PUN-04": "Dairy chiller failing; expired curd on shelf", "THN-03": "Leafy greens past rotation date",
    "NAG-02": "Expired stock kept with sale stock", "MUM-24": "Pests near produce racks",
    "PUN-09": "Cold room door seal broken", "NAG-04": "Pest activity in back store", "PUN-12": "Pest activity in back store",
}


def default_stores(rng) -> list[dict]:
    stores = []
    for city, (code, n, opd) in CITIES.items():
        for i in range(1, n + 1):
            sid = f"{code}-{i:02d}"
            stores.append({"store_id": sid, "city": city,
                           "orders_per_day": round(opd * BUSY.get(sid, 1) * float(np.exp(rng.normal(0, .12)))),
                           "mult": CHRONIC.get(sid, float(np.clip(np.exp(rng.normal(0, .15)), .75, 1.3))),
                           "drift": DRIFT.get(sid), "spike": SPIKE.get(sid)})
    return stores


def simulate(stores: list[dict], seed: int = SEED, weeks: int = WEEKS):
    """Weekly fresh orders and a row per complaint for the given stores. Returns (orders, complaints) frames.
    A store dict has store_id, city, orders_per_day, mult, and optional drift / spike as in DRIFT / SPIKE."""
    rng = np.random.default_rng(seed + 1)
    orders, rows = [], []
    for s in stores:
        for w in range(weeks):
            wk = START + timedelta(weeks=w)
            for cat, share in SHARE.items():
                n = int(round(s["orders_per_day"] * 7 * share * rng.normal(1, .04)))
                orders.append((s["store_id"], wk, cat, n))
                lam = n / 1000 * BASE_RATE[cat] * s["mult"]
                picks = [(SKUS[cat], REASONS[cat], rng.poisson(lam))]
                d = s.get("drift")
                if d and w >= d[0] and cat in d[1]:  # rate climbs linearly to d[2]× by the last week
                    m = 1 + (d[2] - 1) * (w - d[0] + 1) / (weeks - d[0])
                    picks.append((d[1][cat], DRIFT_REASONS, rng.poisson(lam * (m - 1))))
                sp = s.get("spike")
                if sp and w == sp[0] and cat == sp[1]:
                    picks.append(([sp[2]], DRIFT_REASONS, rng.poisson(lam * (sp[3] - 1))))
                picks.append((SKUS[cat], OTHER_REASONS, rng.poisson(n / 1000 * OTHER_RATE)))
                for skus, reasons, k in picks:
                    for _ in range(k):
                        rows.append((s["store_id"], wk + timedelta(days=int(rng.integers(7))), cat,
                                     skus[rng.integers(len(skus))], rng.choice(list(reasons), p=list(reasons.values()))))
    o = pd.DataFrame(orders, columns=["store_id", "week_start", "category", "fresh_orders"])
    c = pd.DataFrame(rows, columns=["store_id", "complaint_date", "category", "sku", "reason"])
    c = c.sort_values(["complaint_date", "store_id", "category", "sku", "reason"], kind="stable").reset_index(drop=True)
    c.insert(0, "complaint_id", range(1, len(c) + 1))
    return o, c


def generate() -> Path:
    rng = np.random.default_rng(SEED)
    DATA.mkdir(exist_ok=True)
    stores = default_stores(rng)
    orders, complaints = simulate(stores)
    pd.DataFrame([{k: s[k] for k in ("store_id", "city", "orders_per_day")} for s in stores]).to_csv(DATA / "stores.csv", index=False)
    orders.to_csv(DATA / "fresh_orders.csv", index=False)
    complaints.to_csv(DATA / "complaints.csv", index=False)
    pd.DataFrame([{"store_id": s["store_id"], "audit_date": AUDIT_DATE,
                   "result": "at risk" if s["store_id"] in FINDINGS else "pass",
                   "finding": FINDINGS.get(s["store_id"], "None")} for s in stores]).to_csv(DATA / "audits.csv", index=False)
    return DATA / "complaints.csv"


if __name__ == "__main__":
    print(f"wrote {generate()}")
    from model.anomaly import main  # the model's flags are part of the data the SQL reads
    main()
