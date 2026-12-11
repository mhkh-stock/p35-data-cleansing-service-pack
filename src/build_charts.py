"""P35 — the three service-pack charts (matplotlib renders, not screenshots).

  defect_breakdown.png           — the defects by class
  dq_before_after.png            — data-quality score by dimension,
                                   before vs after cleaning
  monthly_revenue_before_after.png — revenue before vs after, by month,
                                   with the % removed on each month

Every number comes from outputs/before_after_summary.json (which
comes from the DB) — nothing is typed here.
Usage:  python3 src/build_charts.py
"""
import calendar
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs"

RED = "#B3261E"
GREEN = "#1F7A3A"
NAVY = "#1F3864"
TEAL = "#2E7D6F"
AMBER = "#C77D00"
GREY = "#6B7280"
LIGHT = "#E8EDF3"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.edgecolor": "#CBD5E1",
    "axes.labelcolor": "#1F2937",
    "axes.titlesize": 12,
    "axes.titleweight": "bold",
    "axes.titlecolor": NAVY,
    "figure.facecolor": "white",
})

CLASS_LABELS = [
    ("exact_duplicate", "Exact duplicates"),
    ("fuzzy_duplicate", "Fuzzy duplicates"),
    ("product_variant", "Product name variants"),
    ("category_variant", "Category variants"),
    ("city_variant", "City variants"),
    ("date_format", "Date format (not ISO)"),
    ("amount_as_text", "Amounts as text"),
    ("qty_as_text", "Quantities as text"),
    ("phone_format", "Phone format"),
    ("email_invalid", "Invalid / missing emails"),
    ("whitespace", "Whitespace padding"),
    ("missing_qty_price", "Missing qty / price"),
    ("negative_qty_return", "Negative qty (returns)"),
    ("unknown_value", "Unknown spelling (quarantined)"),
    ("bad_date", "Unparseable date (quarantined)"),
    ("amount_mismatch", "Amount != qty x price (quarantined)"),
    ("missing_required", "Missing required field (quarantined)"),
    ("duplicate_sale_id", "Duplicate sale_id (quarantined)"),
]


def pkr_m(x, _pos=None):
    if x >= 1_000_000:
        return f"PKR {x / 1_000_000:.1f}M"
    return f"PKR {x / 1_000:.0f}k"


def main():
    summary_path = ROOT / "outputs" / "before_after_summary.json"
    if not summary_path.exists():
        print("FAIL: outputs/before_after_summary.json not found — "
              "run load_data and clean first")
        return 1
    s = json.loads(summary_path.read_text())
    monthly = [m for m in s["monthly"] if m["month"] != "TOTAL"]
    total = [m for m in s["monthly"] if m["month"] == "TOTAL"][0]
    if not monthly:
        print("FAIL: summary has no monthly rows to chart")
        return 1
    labels = [calendar.month_abbr[int(m["month"][5:])] for m in monthly]
    short = [m["month"][5:] + "/" + m["month"][2:4] for m in monthly]
    period = s.get("period", "")
    dq = s["data_quality"]
    counts = s["counts"]

    # ---- 1. defect breakdown (classes present in this file) ----
    import numpy as np
    by_class = s["counts"]["defects_by_class"]
    present = [(k, label) for k, label in CLASS_LABELS
               if by_class.get(k)]
    present += [(k, k.replace("_", " ").title()) for k in by_class
                if k not in dict(CLASS_LABELS)]
    names = [label for _k, label in present]
    vals = [by_class.get(k, 0) for k, _l in present]
    fig, ax = plt.subplots(figsize=(10, 5.6))
    y = range(len(names))
    ax.barh(list(y), vals, color=TEAL, height=0.55)
    ax.set_yticks(list(y))
    ax.set_yticklabels(names)
    ax.invert_yaxis()
    ax.set_xlabel("Defects found")
    ax.set_xlim(0, max(max(vals) * 1.25, 1))
    ax.set_title(f"{counts['total_defects']} defects found — every one "
                 f"named by sale_id (SAMPLE, {period})")
    ax.grid(axis="x", color=LIGHT, lw=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for i, n in enumerate(vals):
        ax.text(n + 0.7, i, str(n), va="center", fontsize=10,
                fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT / "defect_breakdown.png", dpi=150)
    plt.close(fig)

    # ---- 2. data-quality score by dimension, before vs after ----
    dims = [("completeness", "Completeness"),
            ("validity", "Validity"),
            ("consistency", "Consistency"),
            ("uniqueness", "Uniqueness")]
    before = [dq[d]["before_pct"] for d, _l in dims]
    after = [dq[d]["after_pct"] for d, _l in dims]
    x = np.arange(len(dims))
    w = 0.38
    fig, ax = plt.subplots(figsize=(10, 4.4))
    ax.bar(x - w / 2, before, w, color=RED, label="Before (as received)")
    ax.bar(x + w / 2, after, w, color=GREEN, label="After (clean file)")
    ax.set_xticks(x)
    ax.set_xticklabels([l for _d, l in dims])
    ax.set_ylabel("Score %")
    ax.set_ylim(max(0, min(before + after) - 3), 101)
    ax.set_title(f"Data-quality score: {s['data_quality_overall']['before_pct']}% "
                 f"→ {s['data_quality_overall']['after_pct']}% "
                 f"(SAMPLE, Indus Traders)")
    ax.grid(axis="y", color=LIGHT, lw=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for i, (b, a) in enumerate(zip(before, after)):
        ax.text(i - w / 2, b + 0.25, f"{b:.2f}%", ha="center", fontsize=9,
                color=RED, fontweight="bold")
        ax.text(i + w / 2, a + 0.25, f"{a:.2f}%", ha="center", fontsize=9,
                color=GREEN, fontweight="bold")
    ax.legend(frameon=False, loc="upper center",
              bbox_to_anchor=(0.5, -0.12), ncol=2)
    fig.tight_layout()
    fig.savefig(OUT / "dq_before_after.png", dpi=150)
    plt.close(fig)

    # ---- 3. monthly revenue before vs after ----
    before_rev = [m["revenue_before_pkr"] for m in monthly]
    after_rev = [m["revenue_after_pkr"] for m in monthly]
    removed_pct = [m["revenue_removed_pct"] for m in monthly]
    x = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(10, 4.4))
    ax.bar(x - w / 2, before_rev, w, color=NAVY, label="Before (as received)")
    ax.bar(x + w / 2, after_rev, w, color=TEAL, label="After (clean file)")
    ax.set_xticks(x)
    ax.set_xticklabels([f"{a}\n{b}" for a, b in zip(labels, short)])
    ax.yaxis.set_major_formatter(FuncFormatter(pkr_m))
    ax.set_ylabel("Revenue")
    ax.set_ylim(0, max(before_rev) * 1.18)
    ax.set_title("Indus Traders — revenue before vs after cleaning, by month "
                 f"(SAMPLE, {period})")
    ax.grid(axis="y", color=LIGHT, lw=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for i, v in enumerate(removed_pct):
        ax.text(i, max(before_rev[i], after_rev[i]) + 45_000,
                f"−{v:.2f}%", ha="center", fontsize=9, color=RED,
                fontweight="bold")
    worst = max(monthly, key=lambda m: m["revenue_removed_pct"])
    worst_label = calendar.month_abbr[int(worst["month"][5:])]
    ax.text(0.01, 0.94,
            f"{worst_label} is worst: −{worst['revenue_removed_pct']:.2f}% "
            f"(PKR {worst['revenue_removed_pkr']:,.0f} counted twice). "
            f"Total removed: PKR {total['revenue_removed_pkr']:,.0f}.",
            transform=ax.transAxes, fontsize=9, color=RED, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.4", fc="#F4CCCC", ec="none"))
    ax.legend(frameon=False, loc="upper center",
              bbox_to_anchor=(0.5, -0.12), ncol=2)
    fig.tight_layout()
    fig.savefig(OUT / "monthly_revenue_before_after.png", dpi=150)
    plt.close(fig)

    for name in ("defect_breakdown.png", "dq_before_after.png",
                 "monthly_revenue_before_after.png"):
        print(f"wrote {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
