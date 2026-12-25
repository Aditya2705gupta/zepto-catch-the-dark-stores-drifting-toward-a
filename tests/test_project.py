import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from generate_dataset import simulate, generate  # noqa: E402
from helpers import load, queries, run  # noqa: E402
from model.anomaly import score  # noqa: E402

NEON = pytest.mark.skipif(not os.environ.get("DATABASE_URL") and not (Path(__file__).parent.parent / ".env").exists(),
                          reason="needs DATABASE_URL (Neon)")


def fleet(n=30, **extra):
    """n plain stores at the same rate and volume, plus any store given as store_id=dict(overrides)."""
    stores = [{"store_id": f"S{i:02d}", "city": "Mumbai", "orders_per_day": 2140, "mult": 1.0} for i in range(n)]
    for sid, over in extra.items():
        stores.append({"store_id": sid, "city": "Mumbai", "orders_per_day": 2140, "mult": 1.0, **over})
    return score(*simulate(stores, seed=7))


def test_data_reproduces():
    assert generate().read_text() == generate().read_text()


def test_queries_are_named():
    assert len(queries()) >= 6


# Three scenarios that differ from the main data (PLAN.md).
def test_quiet_fleet_flags_at_most_one_store():
    f = fleet()
    assert f["flag_model"].sum() <= 1
    assert f["flag_rate"].sum() == 0


def test_busy_clean_store_tops_the_count_but_is_not_flagged():
    f = fleet(BIG={"orders_per_day": 6420}).set_index("store_id")
    assert f["quality_4w"].idxmax() == "BIG"
    assert not f.loc["BIG", "flag_model"] and not f.loc["BIG", "flag_rate"]


def test_dairy_only_drift_is_flagged_with_dairy_as_the_cause():
    f = fleet(DRIFT={"drift": (16, {"Dairy": ["Paneer 200 g"]}, 4.0)}).set_index("store_id")
    assert f.loc["DRIFT", "flag_model"]
    assert f.loc["DRIFT", "worst_cat"] == "Dairy"


@NEON
def test_every_query_runs_on_neon():
    generate()
    load()
    for name in queries():
        assert len(run(name)), f"{name} returned no rows"


@NEON
def test_screen_beats_raw_complaint_counts():
    m = run("screen_vs_audit").set_index("method")
    assert m.loc["Model: anomaly flag", "precision_pct"] > m.loc["Most complaints", "precision_pct"]
    assert m.loc["Model: anomaly flag", "flagged"] == m.loc["Most complaints", "flagged"]  # same audit budget
