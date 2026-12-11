#!/usr/bin/env python3
"""P35 — build the before/after report PDF (reportlab).

A 3-page before/after report the client can print or forward: the
headline result, the monthly before/after table, the defect classes,
the data-quality scores, the quarantine list and the next steps.
Every number comes from outputs/before_after_summary.json (which
comes from the DB via src/clean.py) — nothing is typed here.

Usage:  python3 src/build_report.py
"""
import calendar
import csv
import json
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (Image, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs" / "data_cleansing_before_after_report_SAMPLE.pdf"

NAVY = colors.HexColor("#1F3864")
TEAL = colors.HexColor("#2E7D6F")
GREY = colors.HexColor("#404040")
LIGHT = colors.HexColor("#E8EDF3")
GREEN_BG = colors.HexColor("#D9EAD3")

def month_abbr(month):
    return calendar.month_abbr[int(month[5:])]


def month_full(month):
    return calendar.month_name[int(month[5:])]
# Small counts read as words in prose ("Eight lines…", not "8 lines").
NUMWORDS = {0: "Zero", 1: "One", 2: "Two", 3: "Three", 4: "Four",
            5: "Five", 6: "Six", 7: "Seven", 8: "Eight", 9: "Nine",
            10: "Ten", 11: "Eleven", 12: "Twelve"}


def money(n):
    return f"PKR {n:,.0f}"


def main():
    needed = [ROOT / "outputs" / "before_after_summary.json",
              ROOT / "outputs" / "cleaned_sales_SAMPLE.csv",
              ROOT / "outputs" / "defect_breakdown.png",
              ROOT / "outputs" / "dq_before_after.png"]
    missing = [str(q) for q in needed if not q.exists()]
    if missing:
        print("FAIL: missing " + ", ".join(missing)
              + " — run load_data, clean and build_charts first")
        return 1
    s = json.loads(needed[0].read_text())
    counts = s["counts"]
    rev = s["revenue"]
    dq = s["data_quality"]
    overall = s["data_quality_overall"]
    monthly = [m for m in s["monthly"] if m["month"] != "TOTAL"]
    worst_m = max(monthly, key=lambda m: m["revenue_removed_pct"])
    best_m = min(monthly, key=lambda m: m["revenue_removed_pct"])
    worst_name = month_full(worst_m["month"])
    best_name = month_full(best_m["month"])
    # The worst-% month is also the month with the most duplicate
    # lines removed (rows_before − rows_after per month) — say so
    # only when that is actually true for this file.
    dup_most = max(monthly,
                   key=lambda m: m["rows_before"] - m["rows_after"])
    worst_note = (" — the month with the most re-typed sales"
                  if dup_most["month"] == worst_m["month"] else "")
    # Returns total is not in the summary JSON — sum the negative
    # amounts in the clean file itself (never typed, never guessed).
    returns_total = 0.0
    returns_n = 0
    with open(ROOT / "outputs" / "cleaned_sales_SAMPLE.csv",
              newline="") as f:
        for r in csv.DictReader(f):
            if float(r["line_amount_pkr"]) < 0:
                returns_total += float(r["line_amount_pkr"])
                returns_n += 1
    # Largest defect class, for the chart caption.
    largest_cls, largest_n = max(
        counts["defects_by_class"].items(), key=lambda kv: kv[1])

    styles = {
        "title": ParagraphStyle("title", fontName="Helvetica-Bold",
                                fontSize=17, leading=20, textColor=NAVY),
        "sub": ParagraphStyle("sub", fontName="Helvetica", fontSize=9.5,
                              leading=12, textColor=GREY),
        "h": ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=11,
                            leading=13, textColor=NAVY, spaceBefore=8,
                            spaceAfter=3),
        "body": ParagraphStyle("body", fontName="Helvetica", fontSize=9.5,
                               leading=13.5, textColor=colors.black,
                               spaceAfter=4),
        "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=9,
                               leading=11),
        "cellb": ParagraphStyle("cellb", fontName="Helvetica-Bold",
                                fontSize=9, leading=11),
        "cellc": ParagraphStyle("cellc", fontName="Helvetica", fontSize=9,
                                leading=11, alignment=1),
        "cellcb": ParagraphStyle("cellcb", fontName="Helvetica-Bold",
                                 fontSize=9, leading=11, alignment=1),
        "foot": ParagraphStyle("foot", fontName="Helvetica", fontSize=8,
                               leading=10, textColor=GREY),
    }

    def header_row(cells):
        return [Paragraph(f"<b>{c}</b>", styles["cellcb"]) for c in cells]

    def row(cells, bold_first=False):
        out = []
        for i, c in enumerate(cells):
            style = styles["cellb"] if (bold_first and i == 0) else styles["cell"]
            out.append(Paragraph(str(c), style))
        return out

    def num_row(cells, bold_first=False):
        out = []
        for i, c in enumerate(cells):
            if i == 0:
                style = styles["cellb"] if bold_first else styles["cell"]
            else:
                style = styles["cellcb"] if not bold_first else styles["cellcb"]
            out.append(Paragraph(str(c), style))
        return out

    story = []
    story.append(Paragraph("Indus Traders — Data Cleansing Service Pack",
                           styles["title"]))
    story.append(Paragraph(
        f"Before / after report &nbsp;·&nbsp; {s['period']} &nbsp;·&nbsp; "
        "SAMPLE delivery on synthetic data — the method is the deliverable",
        styles["sub"]))
    story.append(Spacer(1, 4 * mm))

    story.append(Paragraph("The result, in one paragraph", styles["h"]))
    story.append(Paragraph(
        f"Indus Traders sent one messy sales file of "
        f"<b>{counts['rows_in']} sale lines</b> covering {s['period']}. "
        f"The pack found <b>{counts['total_defects']} defects</b> in "
        f"{len(counts['defects_by_class'])} classes, removed "
        f"<b>{counts['duplicates_removed']} duplicate lines</b> "
        f"({counts['exact_duplicate']} exact copies and "
        f"{counts['fuzzy_duplicate']} same-sale re-typed rows), "
        f"standardised every product, category and city spelling against "
        f"the dictionary, and returned a clean file of "
        f"<b>{counts['rows_clean']} lines</b>. "
        f"<b>{counts['rows_quarantined']} lines are quarantined</b> — "
        f"they cannot be cleaned honestly (missing values, unknown "
        f"spellings or a wrong amount), and the pack never invents "
        f"or guesses. Revenue as stated was "
        f"{money(rev['revenue_before_pkr'])}; "
        f"the clean file totals {money(rev['revenue_after_pkr'])} — "
        f"{money(rev['duplicate_revenue_pkr'])} ({rev['revenue_removed_pct']:.2f}%) "
        f"was the same sales counted twice. The data-quality score rose "
        f"from {overall['before_pct']:.2f}% to {overall['after_pct']:.2f}%.",
        styles["body"]))
    story.append(Paragraph(
        "What this is and is not: Indus Traders, the customers and the "
        f"{counts['rows_in']} sale lines are synthetic SAMPLE data, "
        "generated with a fixed "
        "seed — not a real shop's books. What is real is the service: the "
        "same intake spec, the same dedupe rules, the same dictionary and "
        "the same before/after report run unchanged on the client's real "
        f"file. The {counts['total_defects']} defects in the sample were "
        "planted on purpose so "
        "the cleaner could be proven against them — it re-found exactly "
        f"those {counts['total_defects']}, no more, no fewer.",
        styles["body"]))

    story.append(Paragraph("Before vs after, by month", styles["h"]))
    rows = [["Month", "Rows before", "Rows after", "Revenue before",
             "Revenue after", "Removed", "Removed %"]]
    for m in s["monthly"]:
        label = ("TOTAL" if m["month"] == "TOTAL"
                 else month_abbr(m["month"]) + " " + m["month"][:4])
        rows.append(num_row([
            label, f"{m['rows_before']:,}", f"{m['rows_after']:,}",
            money(m["revenue_before_pkr"]), money(m["revenue_after_pkr"]),
            money(m["revenue_removed_pkr"]),
            f"{m['revenue_removed_pct']:.2f}%"],
            bold_first=(m["month"] == "TOTAL")))
    t = Table(rows, colWidths=[62, 62, 58, 82, 82, 72, 62])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, -1), (-1, -1), LIGHT),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#B0B8C8")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(t)
    story.append(Paragraph(
        "The bridge closes to the rupee: revenue before "
        f"{money(rev['revenue_before_pkr'])} − duplicates "
        f"{money(rev['duplicate_revenue_pkr'])} = revenue after "
        f"{money(rev['revenue_after_pkr'])}. {worst_name} lost the most "
        f"({worst_m['revenue_removed_pct']:.2f}%{worst_note}); "
        f"{best_name} the "
        f"least ({best_m['revenue_removed_pct']:.2f}%). Note on the row "
        "counts: monthly “rows before” counts every row received "
        "that month, including quarantined rows; revenue removed is "
        "duplicate revenue plus any quarantined revenue held back "
        f"({money(rev.get('quarantined_revenue_pkr', 0))} here).",
        styles["body"]))

    story.append(Paragraph(
        f"What was wrong — the {counts['total_defects']} defects by class",
        styles["h"]))
    drows = [["Defect class", "Count", "What the cleaner did"]]
    actions = {
        "amount_as_text": "parsed to a plain number (value unchanged)",
        "category_variant": "rewritten to the canonical category",
        "city_variant": "rewritten to the canonical city",
        "date_format": "re-stored as ISO YYYY-MM-DD",
        "email_invalid": "blanked — an email is never invented",
        "exact_duplicate": "removed — first occurrence kept",
        "fuzzy_duplicate": "removed — first occurrence kept",
        "missing_qty_price": "quarantined — never invented",
        "negative_qty_return": "kept as a return (return_flag = 1)",
        "phone_format": "re-stored as 03XX-XXXXXXX",
        "product_variant": "rewritten to the canonical product",
        "qty_as_text": "parsed to a plain number (value unchanged)",
        "whitespace": "trimmed (leading / trailing spaces)",
        "unknown_value": "quarantined — spelling not in the dictionary",
        "bad_date": "quarantined — date in no accepted form",
        "amount_mismatch": "quarantined — amount != qty x price",
        "missing_required": "quarantined — required field blank",
        "duplicate_sale_id": "quarantined — sale_id already kept",
    }
    for cls, n in sorted(counts["defects_by_class"].items(),
                         key=lambda kv: -kv[1]):
        drows.append(row([cls, f"{n:,}", actions.get(cls, "")]))
    t = Table(drows, colWidths=[130, 50, 300])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#B0B8C8")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(t)
    story.append(Paragraph(
        "Every defect is named by sale_id in outputs/defects.csv and in "
        "the workbook's Defect Register sheet — the client can check any "
        "one of them against the file they sent.",
        styles["body"]))
    story.append(Image(str(ROOT / "outputs" / "defect_breakdown.png"),
                       width=440, height=220))
    largest_label = {
        "product_variant": "product spellings",
        "amount_as_text": "amounts as text",
        "phone_format": "phone formats",
    }.get(largest_cls, largest_cls.replace("_", " "))
    story.append(Paragraph(
        f"Defects by class — {largest_label} are the largest class "
        f"({largest_n}), duplicates the most expensive "
        f"({money(rev['duplicate_revenue_pkr'])}).", styles["foot"]))

    story.append(Paragraph("Data-quality score, before and after", styles["h"]))
    qrows = [["Dimension", "Before", "After", "What it means"]]
    meanings = {
        "completeness": f"fields filled in (the "
                        f"{counts.get('blank_emails', 0)} blank emails "
                        f"stay blank)",
        "validity": "values in a valid format (dates, amounts, emails)",
        "consistency": "same thing spelled the same way (products, cities)",
        "uniqueness": "no sale counted twice",
    }
    for dim in ["completeness", "validity", "consistency", "uniqueness"]:
        qrows.append(num_row([
            dim.capitalize(),
            f"{dq[dim]['before_pct']:.2f}%",
            f"{dq[dim]['after_pct']:.2f}%",
            meanings[dim]]))
    qrows.append(num_row(["Overall",
                          f"{overall['before_pct']:.2f}%",
                          f"{overall['after_pct']:.2f}%",
                          "mean of the four dimensions"]))
    t = Table(qrows, colWidths=[100, 60, 60, 260])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, -1), (-1, -1), GREEN_BG),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#B0B8C8")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(t)
    story.append(Image(str(ROOT / "outputs" / "dq_before_after.png"),
                       width=440, height=220))
    story.append(Paragraph(
        f"Completeness stops at {dq['completeness']['after_pct']:.2f}% "
        f"on purpose: the {counts.get('blank_emails', 0)} blank emails "
        "are left blank — the pack never invents a customer's email.",
        styles["body"]))

    story.append(Paragraph("Quarantine and returns — what was NOT fixed", styles["h"]))
    story.append(Paragraph(
        f"<b>{counts['rows_quarantined']} rows quarantined.</b> Each one "
        "cannot be cleaned honestly. The pack lists them in the "
        "workbook's Quarantine sheet with the reason each one is held, "
        "and never fills the gap — a made-up quantity would be a made-up "
        "sale. Confirm them against the paper bills and send the missing "
        "values; the pack re-cleans them.",
        styles["body"]))
    story.append(Paragraph(
        f"<b>{counts['returns_kept']} returns kept.</b> "
        f"{NUMWORDS.get(counts['returns_kept'], counts['returns_kept'])} "
        "lines have "
        "a negative quantity — a customer sent goods back. They stay in "
        "the clean file with return_flag = 1 and a negative amount "
        f"({money(returns_total).replace('-', '−')} in total), never "
        "deleted: deleting a return would overstate revenue.",
        styles["body"]))
    story.append(Paragraph(
        f"The dictionary is the reusable part: "
        f"{counts['dictionary_rows']} rows mapping every "
        "messy spelling the file contained to its canonical value "
        "(data/standardisation_dictionary.csv). Next month's file runs "
        "through the same dictionary unchanged — new spellings get added "
        "to it, never guessed.",
        styles["body"]))

    story.append(Paragraph("Next steps", styles["h"]))
    for step in s["next_steps"]:
        story.append(Paragraph(f"• &nbsp;{step}", styles["body"]))
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph(
        "P35 — Data Cleansing Service Pack · Indus Traders (SAMPLE) · "
        f"{s['period']} · Seed 35 · Reproducible: python3 "
        "src/generate_data.py → src/load_data.py → src/clean.py → "
        "src/build_charts.py → src/build_workbook.py → src/build_report.py "
        "→ src/checks.py",
        styles["foot"]))

    doc = SimpleDocTemplate(str(OUT), pagesize=A4,
                            leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm,
                            title="P35 — Data Cleansing Before/After Report (SAMPLE)",
                            author="Muhammad Hashir")
    doc.build(story)
    print(f"wrote {OUT.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
