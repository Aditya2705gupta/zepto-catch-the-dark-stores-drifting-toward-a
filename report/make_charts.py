"""Charts for the report and README, drawn from the named SQL queries on Neon. Run: .venv/bin/python report/make_charts.py"""
import sys
from pathlib import Path

import matplotlib
import matplotlib.dates
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from helpers import run  # noqa: E402

INK, GREY, ACCENT, AMBER = "#0a1317", "#a4b0bc", "#8a0ccb", "#e9af08"
plt.rcParams.update({"font.family": "Helvetica", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#ccd3db", "xtick.color": "#445564", "ytick.color": "#445564"})


def drift_chart():
    story, fleet = run("worst_store_story"), run("fleet_weekly_trend")
    sid = story["store_id"][0]
    x = pd.to_datetime(story["week_start"])
    fig, ax = plt.subplots(figsize=(6.6, 2.6), dpi=200)
    for d, f in zip(x, story["flagged"]):
        if f:
            ax.axvspan(d, d + pd.Timedelta(days=7), color=AMBER, alpha=.18, lw=0)
    ax.plot(pd.to_datetime(fleet["week_start"]), fleet["rate"], color=GREY, lw=1.6, label="All 60 stores")
    ax.plot(x, story["rate"], color=ACCENT, lw=2, label=sid)
    ax.set_ylabel("Quality complaints\nper 1,000 fresh orders")
    ax.set_ylim(0, None)
    first = x[story["flagged"].astype(bool)].min()
    ax.annotate(f"Flagged from {first:%d %b}", (first, story["rate"].max() * .95), fontsize=8, color="#753f07")
    ax.legend(frameon=False, loc="upper left")
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%b"))
    fig.tight_layout()
    fig.savefig(ROOT / "report" / "chart_drift.png")


def method_chart():
    m = run("screen_vs_audit").iloc[::-1]
    fig, ax = plt.subplots(figsize=(6.6, 1.8), dpi=200)
    ax.barh(m["method"], m["flagged"], color="#e1e6eb", label="Picked for audit")
    ax.barh(m["method"], m["confirmed"], color=[ACCENT if s.startswith("Model") else GREY for s in m["method"]], label="Failed the audit")
    for i, (f, c) in enumerate(zip(m["flagged"], m["confirmed"])):
        ax.text(f + .1, i, f"{c} of {f} failed the audit", va="center", fontsize=8, color=INK)
    ax.set_xlim(0, m["flagged"].max() + 3.2)
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    fig.tight_layout()
    fig.savefig(ROOT / "report" / "chart_methods.png")


if __name__ == "__main__":
    drift_chart()
    method_chart()
    print("wrote report/chart_drift.png and report/chart_methods.png")
