"""Weekly store screen: which dark stores' fresh quality-complaint rate looks anomalous.

Three ways to pick stores for an audit, scored against the synthetic audit sweep:
  count  - the stores with the most quality complaints in the last 4 weeks (what a raw complaint report shows)
  rate   - 4-week rate per 1,000 fresh orders at least 1.5x the fleet rate
  model  - IsolationForest on five rate features, kept only when the store, or one fresh category, is clearly above
           the fleet (a Poisson z-score, so a small category's noise does not count)
Writes data/store_flags.csv (the last week) and data/flag_history.csv (every as-of week, for the lead time).
"""
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

DATA = Path(__file__).resolve().parent.parent / "data"
QUALITY = ("rotten", "expired", "damaged packet", "bad smell")
FEATURES = ["rate_ratio", "worst_cat_z", "change", "own_z", "expired_share"]
RATE_RULE = 1.5     # rate rule: 1.5x the fleet
# The model only flags stores clearly above the fleet (an outlier on the low side is good news):
FLEET_Z, CAT_Z = 2.5, 3.0   # z vs the fleet rate for the whole store, or for its worst category (3 tests per store)


def weekly(orders: pd.DataFrame, complaints: pd.DataFrame) -> pd.DataFrame:
    """Store x week x category: fresh orders, quality complaints, expired complaints. Week index 0 = first week."""
    o = orders.copy()
    q = complaints[complaints["reason"].isin(QUALITY)].copy()
    d = pd.to_datetime(q["complaint_date"])
    q["week_start"] = (d - pd.to_timedelta(d.dt.dayofweek, unit="D")).dt.date.astype(str)
    q["expired"] = q["reason"].eq("expired")
    keys = ["store_id", "week_start", "category"]
    c = q.groupby(keys).agg(quality=("reason", "size"), expired=("expired", "sum")).reset_index()
    o["week_start"] = o["week_start"].astype(str)
    w = o.merge(c, on=keys, how="left").fillna({"quality": 0, "expired": 0})
    w["week"] = w["week_start"].rank(method="dense").astype(int) - 1
    return w


def features(w: pd.DataFrame, asof: int) -> pd.DataFrame:
    """Per store at as-of week: last 4 weeks against the fleet, the prior 4 weeks and the store's own baseline."""
    def win(lo, hi, by=("store_id",)):
        return w[(w["week"] >= lo) & (w["week"] <= hi)].groupby(list(by))[["fresh_orders", "quality", "expired"]].sum()
    last, prior, base = win(asof - 3, asof), win(asof - 7, asof - 4), win(0, asof - 8)
    f = pd.DataFrame(index=last.index)
    f["orders_4w"], f["quality_4w"] = last["fresh_orders"], last["quality"]
    f["rate_4w"] = 1000 * last["quality"] / last["fresh_orders"]
    f["rate_prior"] = 1000 * prior["quality"] / prior["fresh_orders"]
    fleet = 1000 * last["quality"].sum() / last["fresh_orders"].sum()
    f["rate_ratio"] = f["rate_4w"] / fleet
    exp_fleet = last["fresh_orders"] * fleet / 1000
    f["fleet_z"] = (last["quality"] - exp_fleet) / np.sqrt(exp_fleet)
    cat = win(asof - 3, asof, ("store_id", "category"))   # a small category (meat) can drift unseen in the total
    cat_fleet = cat.groupby(level="category")["quality"].sum() / cat.groupby(level="category")["fresh_orders"].sum()
    exp_cat = cat["fresh_orders"].mul(cat_fleet, level="category")
    cat_z = (cat["quality"] - exp_cat) / np.sqrt(exp_cat.clip(lower=1))
    f["worst_cat_z"] = cat_z.groupby(level="store_id").max()
    f["worst_cat"] = cat_z.groupby(level="store_id").idxmax().str[1]
    f["worst_cat_ratio"] = [cat["quality"][(sid, c)] / exp_cat[(sid, c)] for sid, c in zip(f.index, f["worst_cat"])]
    f["change"] = (f["rate_4w"] - f["rate_prior"]) / f["rate_prior"].clip(lower=.1)
    expected = last["fresh_orders"] * base["quality"] / base["fresh_orders"]   # at the store's own old rate
    f["own_z"] = (last["quality"] - expected) / np.sqrt(expected.clip(lower=1))
    f["expired_share"] = last["expired"] / last["quality"].clip(lower=1)
    return f.reset_index()


def flag(f: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    f = f.copy()
    x = f[FEATURES].to_numpy()
    x = (x - x.mean(0)) / x.std(0).clip(min=1e-9)
    iso = IsolationForest(n_estimators=300, contamination=.15, random_state=seed).fit(x)
    f["anomaly_score"] = -iso.score_samples(x)  # higher = more unusual
    f["flag_model"] = (iso.predict(x) == -1) & ((f["fleet_z"] >= FLEET_Z) | (f["worst_cat_z"] >= CAT_Z))
    f["flag_rate"] = f["rate_ratio"] >= RATE_RULE
    k = int(f["flag_model"].sum())  # same number of audits as the model, for a fair comparison
    f["flag_count"] = f["quality_4w"].rank(method="first", ascending=False) <= k
    return f


def score(orders: pd.DataFrame, complaints: pd.DataFrame, asof: int | None = None) -> pd.DataFrame:
    w = weekly(orders, complaints)
    return flag(features(w, w["week"].max() if asof is None else asof))


def history(orders: pd.DataFrame, complaints: pd.DataFrame, first: int = 8) -> pd.DataFrame:
    w = weekly(orders, complaints)
    weeks = dict(zip(w["week"], w["week_start"]))
    out = []
    for a in range(first, w["week"].max() + 1):
        f = flag(features(w, a))
        f.insert(1, "week_start", weeks[a])
        out.append(f[["store_id", "week_start", "rate_4w", "rate_ratio", "flag_model", "flag_rate"]])
    return pd.concat(out, ignore_index=True)


def main() -> None:
    orders, complaints = pd.read_csv(DATA / "fresh_orders.csv"), pd.read_csv(DATA / "complaints.csv")
    cols = ["store_id", "orders_4w", "quality_4w", "rate_4w", "rate_prior", *FEATURES, "fleet_z", "worst_cat", "worst_cat_ratio", "anomaly_score", "flag_model", "flag_rate", "flag_count"]
    score(orders, complaints)[cols].round(4).to_csv(DATA / "store_flags.csv", index=False)
    history(orders, complaints).round(4).to_csv(DATA / "flag_history.csv", index=False)
    print(f"wrote {DATA / 'store_flags.csv'} and {DATA / 'flag_history.csv'}")


if __name__ == "__main__":
    main()
