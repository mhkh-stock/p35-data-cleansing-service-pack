"""P35 — build the Data Cleansing Service workbook (openpyxl, live formulas).

Sheets:
  Summary             — the cover page: headline KPIs (all live formulas
                        on the other sheets), defects by class
                        (COUNTIF/SUMIF on the Defect Register), the
                        next steps, the two headline charts embedded.
                        Best/worst month removed % via _xlfn.MINIFS /
                        _xlfn.MAXIFS, average via _xlfn.AGGREGATE.
  Before vs After     — monthly rows + revenue before vs after (live
                        derived columns) + the data-quality score table
  Defect Register     — the full defect register (one row per
                        defect, named by sale_id; impact column sums
                        to the revenue removed with the duplicates)
  Dictionary          — the standardisation dictionary
  Quarantine          — the quarantined rows + the reason each one
                        is held (never invented)
  Data Dictionary     — every column, every KPI, the cleaning rules

The best/worst/average lookups use the post-2007 functions MINIFS,
MAXIFS and AGGREGATE, written with the _xlfn. prefix so LibreOffice
recalculates them (openpyxl writes the prefix verbatim; Excel reads
the same form). src/checks.py recalculates the workbook in
LibreOffice and compares every one of those values with an
independent recompute.
Usage:  python3 src/build_workbook.py
"""
import calendar
import json
import math
import sys
import sqlite3
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "processed" / "indus.db"
OUT = ROOT / "outputs" / "data_cleansing_service_workbook_SAMPLE.xlsx"

NAVY = "1F3864"
TEAL = "2E7D6F"
NAVY_FILL = PatternFill("solid", fgColor=NAVY)
TEAL_FILL = PatternFill("solid", fgColor=TEAL)
LIGHT_FILL = PatternFill("solid", fgColor="E8EDF3")
GREEN_FILL = PatternFill("solid", fgColor="D9EAD3")
WHITE_FONT = Font(color="FFFFFF", bold=True, size=12)
TITLE_FONT = Font(color=NAVY, bold=True, size=18)
SUB_FONT = Font(color="404040", size=11)
HEAD_FONT = Font(color="FFFFFF", bold=True, size=11)
BODY_FONT = Font(size=11)
SMALL_FONT = Font(size=10, color="404040")
GREEN_FONT = Font(color="1F7A3A", bold=True, size=14)
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
PKR_FMT = '#,##0'
PCT_FMT = '0.00%'

def month_label(month):
    return f"{calendar.month_abbr[int(month[5:])]} {month[:4]}"
DIM_LABELS = [("completeness", "Completeness"),
              ("validity", "Validity"),
              ("consistency", "Consistency"),
              ("uniqueness", "Uniqueness")]
CLASS_ROWS = [
    ("exact_duplicate", "Exact duplicates — whole row copied"),
    ("fuzzy_duplicate", "Fuzzy duplicates — same sale re-typed"),
    ("product_variant", "Product name variants"),
    ("category_variant", "Category variants"),
    ("city_variant", "City variants"),
    ("date_format", "Date format — not ISO"),
    ("amount_as_text", "Amounts as text"),
    ("qty_as_text", "Quantities as text"),
    ("phone_format", "Phone format"),
    ("email_invalid", "Invalid / missing emails"),
    ("whitespace", "Whitespace padding"),
    ("missing_qty_price", "Missing qty / price — quarantined"),
    ("negative_qty_return", "Negative qty — returns kept"),
    ("unknown_value", "Unknown spelling — quarantined"),
    ("bad_date", "Unparseable date — quarantined"),
    ("amount_mismatch", "Amount != qty x price — quarantined"),
    ("missing_required", "Missing required field — quarantined"),
    ("duplicate_sale_id", "Duplicate sale_id — quarantined"),
]


def quarantine_month(raw):
    """Month label for a quarantined row, from its raw sale date.

    The raw date may be in any of the three accepted forms (ISO,
    DD/MM/YYYY, "12 Jan 2026") — slicing [5:7]/[:4] only works for
    ISO, and the old fallback [:7] printed "02/01/2" for a
    DD/MM/YYYY date. Parse properly; fall back to the raw string
    only when no accepted form parses.
    """
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d %b %Y"):
        try:
            d = datetime.strptime((raw or "").strip(), fmt)
            return f"{calendar.month_abbr[d.month]} {d.year}"
        except ValueError:
            continue
    return raw or ""


def money(n):
    return f"PKR {n:,.0f}"


def style_header(ws, row, ncols):
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = NAVY_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center",
                                   wrap_text=True)
        cell.border = BOX


def section_head(ws, row, text, ncols=6):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=ncols)
    cell = ws.cell(row=row, column=1, value=text)
    cell.font = Font(color="FFFFFF", bold=True, size=11)
    cell.fill = NAVY_FILL
    cell.alignment = Alignment(horizontal="left", vertical="center")


def main():
    needed = [DB, ROOT / "outputs" / "before_after_summary.json",
              ROOT / "outputs" / "monthly_revenue_before_after.png",
              ROOT / "outputs" / "dq_before_after.png"]
    missing = [str(q) for q in needed if not q.exists()]
    if missing:
        print("FAIL: missing " + ", ".join(missing)
              + " — run load_data, clean and build_charts first")
        return 1
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    monthly = [dict(r) for r in conn.execute(
        "SELECT * FROM before_after_summary WHERE month != 'TOTAL' "
        "ORDER BY month")]
    dq = {r["dimension"]: dict(r) for r in conn.execute(
        "SELECT * FROM dq_scores")}
    defects = [dict(r) for r in conn.execute(
        "SELECT * FROM cleaning_decisions ORDER BY month, defect_type, "
        "sale_id")]
    dictionary = [dict(r) for r in conn.execute(
        "SELECT * FROM std_dictionary ORDER BY field, canonical_value, "
        "raw_variant")]
    quarantine = [dict(r) for r in conn.execute(
        "SELECT * FROM quarantine ORDER BY sale_id")]
    facts = {
        "products": [r[0] for r in conn.execute(
            "SELECT DISTINCT product FROM clean_sales ORDER BY product")],
        "categories": [r[0] for r in conn.execute(
            "SELECT DISTINCT category FROM clean_sales ORDER BY category")],
        "cities": [r[0] for r in conn.execute(
            "SELECT DISTINCT city FROM clean_sales ORDER BY city")],
        "channels": [r[0] for r in conn.execute(
            "SELECT DISTINCT channel FROM clean_sales ORDER BY channel")],
        "customers": conn.execute(
            "SELECT COUNT(DISTINCT customer_id) FROM staging_messy"
        ).fetchone()[0],
    }
    conn.close()
    summary = json.loads((ROOT / "outputs" / "before_after_summary.json").read_text())
    n_defects = len(defects)
    defect_last = 2 + n_defects          # last data row in Defect Register
    defect_total_row = defect_last + 1
    n_dict = len(dictionary)
    dict_last = 2 + n_dict
    n_quar = len(quarantine)
    quar_last = 2 + n_quar
    quar_total_row = quar_last + 1

    wb = Workbook()

    # ================= Before vs After =================
    ws = wb.active
    ws.title = "Before vs After"
    headers = ["Month", "Rows before", "Rows after", "Rows removed",
               "Revenue before (PKR)", "Revenue after (PKR)",
               "Revenue removed (PKR)", "Removed %"]
    ws.append(headers)
    style_header(ws, 1, len(headers))
    for i, m in enumerate(monthly):
        r = i + 2
        ws.cell(row=r, column=1,
               value=month_label(m["month"]))
        ws.cell(row=r, column=2, value=m["rows_before"])
        ws.cell(row=r, column=3, value=m["rows_after"])
        ws.cell(row=r, column=4, value=f"=B{r}-C{r}")
        ws.cell(row=r, column=5, value=m["revenue_before_pkr"])
        ws.cell(row=r, column=6, value=m["revenue_after_pkr"])
        ws.cell(row=r, column=7, value=f"=E{r}-F{r}")
        ws.cell(row=r, column=8, value=f"=IF(E{r}=0,\"\",G{r}/E{r})")
        for c in (2, 3, 4):
            ws.cell(row=r, column=c).number_format = '#,##0'
        for c in (5, 6, 7):
            ws.cell(row=r, column=c).number_format = PKR_FMT
        ws.cell(row=r, column=8).number_format = PCT_FMT
        for c in range(1, len(headers) + 1):
            ws.cell(row=r, column=c).border = BOX
            ws.cell(row=r, column=c).font = BODY_FONT
    r = 2 + len(monthly)
    monthly_total_row = r
    last_month_row = r - 1
    ws.cell(row=r, column=1, value="TOTAL").font = Font(bold=True, size=11)
    # Monthly rows_before counts every row received that month
    # (duplicates + quarantined included), so TOTAL is their sum.
    # Rows removed = rows_before - rows_after per month.
    for c, f in ((2, f"=SUM(B2:B{last_month_row})"),
                 (3, f"=SUM(C2:C{last_month_row})"),
                 (4, f"=SUM(D2:D{last_month_row})"),
                 (5, f"=SUM(E2:E{last_month_row})"),
                 (6, f"=SUM(F2:F{last_month_row})"),
                 (7, f"=E{r}-F{r}")):
        ws.cell(row=r, column=c, value=f).font = Font(bold=True, size=11)
        ws.cell(row=r, column=c).number_format = '#,##0' if c <= 4 else PKR_FMT
    ws.cell(row=r, column=8,
            value=f"=IF(E{r}=0,\"\",G{r}/E{r})").number_format = PCT_FMT
    ws.cell(row=r, column=8).font = Font(bold=True, size=11)
    for c in range(1, len(headers) + 1):
        ws.cell(row=r, column=c).border = BOX
        ws.cell(row=r, column=c).fill = LIGHT_FILL
    note_row = r + 1
    ws.merge_cells(f"A{note_row}:H{note_row}")
    ws.cell(row=note_row, column=1, value=(
        f"Note: rows before counts every row received that month, "
        f"including the {summary['counts']['rows_quarantined']} "
        f"quarantined rows (listed on the Quarantine sheet). Rows "
        f"removed = duplicates removed + quarantined rows. Revenue "
        f"removed = duplicate revenue "
        f"{money(summary['revenue']['duplicate_revenue_pkr'])} + "
        f"quarantined revenue held back "
        f"{money(summary['revenue'].get('quarantined_revenue_pkr', 0))}."
    )).font = SMALL_FONT
    ws.cell(row=note_row, column=1).alignment = Alignment(
        wrap_text=True, vertical="top")
    ws.row_dimensions[note_row].height = 28
    for i, w in enumerate([14, 13, 13, 13, 20, 20, 20, 12], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1

    # ---- data-quality block on the same sheet ----
    dq_head_row = monthly_total_row + 3
    section_head(ws, dq_head_row, "DATA-QUALITY SCORE BY DIMENSION", ncols=4)
    for c, h in enumerate(["Dimension", "Before %", "After %", "Change (pp)"],
                          start=1):
        cell = ws.cell(row=dq_head_row + 1, column=c, value=h)
        cell.fill = NAVY_FILL
        cell.font = HEAD_FONT
        cell.border = BOX
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for i, (dim, label) in enumerate(DIM_LABELS):
        r = dq_head_row + 2 + i
        ws.cell(row=r, column=1, value=label).font = BODY_FONT
        ws.cell(row=r, column=1).border = BOX
        ws.cell(row=r, column=2, value=dq[dim]["before_pct"] / 100)
        ws.cell(row=r, column=2).number_format = PCT_FMT
        ws.cell(row=r, column=2).font = BODY_FONT
        ws.cell(row=r, column=2).border = BOX
        ws.cell(row=r, column=3, value=dq[dim]["after_pct"] / 100)
        ws.cell(row=r, column=3).number_format = PCT_FMT
        ws.cell(row=r, column=3).font = BODY_FONT
        ws.cell(row=r, column=3).border = BOX
        ws.cell(row=r, column=4, value=f"=C{r}-B{r}")
        ws.cell(row=r, column=4).number_format = PCT_FMT
        ws.cell(row=r, column=4).font = BODY_FONT
        ws.cell(row=r, column=4).border = BOX
    r = dq_head_row + 6
    dq_overall_row = r
    ws.cell(row=r, column=1, value="Overall").font = Font(bold=True, size=11)
    ws.cell(row=r, column=1).border = BOX
    ws.cell(row=r, column=1).fill = LIGHT_FILL
    for c, f in ((2, f"=AVERAGE(B{dq_head_row + 2}:B{r - 1})"),
                 (3, f"=AVERAGE(C{dq_head_row + 2}:C{r - 1})"),
                 (4, f"=C{r}-B{r}")):
        ws.cell(row=r, column=c, value=f).font = Font(bold=True, size=11)
        ws.cell(row=r, column=c).number_format = PCT_FMT
        ws.cell(row=r, column=c).border = BOX
        ws.cell(row=r, column=c).fill = LIGHT_FILL
    def_row = dq_overall_row + 2
    ws.merge_cells(f"A{def_row}:D{def_row}")
    ws.cell(row=def_row, column=1, value=(
        "Definitions: completeness = 1 − blank fields / all fields; "
        "validity = 1 − values failing their strict format / values "
        "checked; consistency = 1 − values differing from canonical / "
        "values checked; uniqueness = 1 − duplicate rows / all rows. "
        "Overall = the mean of the four. After-scores are measured on "
        f"the clean file ({summary['counts']['rows_clean']} rows): "
        "completeness stays under 100% because the "
        f"{summary['counts'].get('blank_emails', 0)} blank emails are "
        "never invented.")).font = SMALL_FONT
    ws.cell(row=def_row, column=1).alignment = Alignment(
        wrap_text=True, vertical="top")
    ws.row_dimensions[def_row].height = 45

    # ================= Defect Register =================
    wd = wb.create_sheet("Defect Register")
    wd.merge_cells("A1:H1")
    wd["A1"] = (f"DEFECT REGISTER — every defect found "
                f"({n_defects} rows, one per defect, named by sale_id)")
    wd["A1"].font = Font(color="FFFFFF", bold=True, size=11)
    wd["A1"].fill = NAVY_FILL
    dheaders = ["Defect type", "Sale ID", "Month", "Field", "Raw value",
                "Clean value", "Action", "Revenue impact (PKR)"]
    for c, h in enumerate(dheaders, start=1):
        cell = wd.cell(row=2, column=c, value=h)
        cell.fill = NAVY_FILL
        cell.font = HEAD_FONT
        cell.border = BOX
        cell.alignment = Alignment(horizontal="center", vertical="center",
                                   wrap_text=True)
    for i, d in enumerate(defects):
        r = i + 3
        wd.cell(row=r, column=1, value=d["defect_type"])
        wd.cell(row=r, column=2, value=d["sale_id"])
        wd.cell(row=r, column=3,
               value=month_label(d["month"]) if d["month"] else "(no month)")
        wd.cell(row=r, column=4, value=d["field_name"])
        wd.cell(row=r, column=5, value=d["raw_value"])
        wd.cell(row=r, column=6, value=d["clean_value"])
        wd.cell(row=r, column=7, value=d["action"])
        wd.cell(row=r, column=8, value=d["revenue_impact_pkr"])
        wd.cell(row=r, column=8).number_format = PKR_FMT
        for c in range(1, 9):
            wd.cell(row=r, column=c).border = BOX
            wd.cell(row=r, column=c).font = BODY_FONT
            wd.cell(row=r, column=c).alignment = Alignment(
                wrap_text=True, vertical="top")
    r = defect_total_row
    wd.cell(row=r, column=1, value="TOTAL").font = Font(bold=True, size=11)
    wd.cell(row=r, column=8,
           value=f"=SUM(H3:H{defect_last})" if n_defects else 0
           ).font = Font(bold=True, size=11)
    wd.cell(row=r, column=8).number_format = PKR_FMT
    wd.cell(row=r, column=7,
           value="Revenue impact = money removed with duplicate rows; "
                 "all other defects change the value, not the amount.")
    wd.cell(row=r, column=7).font = BODY_FONT
    for c in range(1, 9):
        wd.cell(row=r, column=c).border = BOX
        wd.cell(row=r, column=c).fill = LIGHT_FILL
    for i, w in enumerate([20, 12, 12, 20, 34, 22, 44, 19], start=1):
        wd.column_dimensions[get_column_letter(i)].width = w
    wd.freeze_panes = "A3"
    wd.sheet_properties.pageSetUpPr.fitToPage = True
    wd.page_setup.orientation = "landscape"
    wd.page_setup.fitToWidth = 1
    wd.page_setup.fitToHeight = 0

    # ================= Dictionary =================
    wdict = wb.create_sheet("Dictionary")
    wdict.merge_cells("A1:C1")
    wdict["A1"] = ("STANDARDISATION DICTIONARY — every canonical value "
                   f"and its accepted variants ({n_dict} rows)")
    wdict["A1"].font = Font(color="FFFFFF", bold=True, size=11)
    wdict["A1"].fill = NAVY_FILL
    for c, h in enumerate(["Field", "Raw variant", "Canonical value"],
                          start=1):
        cell = wdict.cell(row=2, column=c, value=h)
        cell.fill = NAVY_FILL
        cell.font = HEAD_FONT
        cell.border = BOX
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for i, d in enumerate(dictionary):
        r = i + 3
        wdict.cell(row=r, column=1, value=d["field"])
        wdict.cell(row=r, column=2, value=d["raw_variant"])
        wdict.cell(row=r, column=3, value=d["canonical_value"])
        for c in range(1, 4):
            wdict.cell(row=r, column=c).border = BOX
            wdict.cell(row=r, column=c).font = BODY_FONT
    for i, w in enumerate([12, 32, 28], start=1):
        wdict.column_dimensions[get_column_letter(i)].width = w
    wdict.freeze_panes = "A3"
    wdict.sheet_properties.pageSetUpPr.fitToPage = True
    wdict.page_setup.orientation = "portrait"
    wdict.page_setup.fitToWidth = 1
    wdict.page_setup.fitToHeight = 0

    # ================= Quarantine =================
    wq = wb.create_sheet("Quarantine")
    wq.merge_cells("A1:G1")
    wq["A1"] = (f"QUARANTINE — rows held back because they cannot be "
                f"cleaned honestly ({n_quar} rows). Nothing here is "
                f"invented; send the corrected values and the pack "
                f"re-cleans them.")
    wq["A1"].font = Font(color="FFFFFF", bold=True, size=11)
    wq["A1"].fill = NAVY_FILL
    qheaders = ["Sale ID", "Month", "Reason", "Product (as stored)",
                "Qty (as stored)", "Unit price (PKR)", "Amount (as stored)"]
    for c, h in enumerate(qheaders, start=1):
        cell = wq.cell(row=2, column=c, value=h)
        cell.fill = NAVY_FILL
        cell.font = HEAD_FONT
        cell.border = BOX
        cell.alignment = Alignment(horizontal="center", vertical="center",
                                   wrap_text=True)
    for i, q in enumerate(quarantine):
        r = i + 3
        wq.cell(row=r, column=1, value=q["sale_id"])
        wq.cell(row=r, column=2, value=quarantine_month(q["sale_date_raw"]))
        wq.cell(row=r, column=3, value=q["reason"])
        wq.cell(row=r, column=4, value=q["product_raw"])
        wq.cell(row=r, column=5, value=q["qty_raw"])
        wq.cell(row=r, column=6, value=q["unit_price_raw"])
        wq.cell(row=r, column=7, value=q["amount_raw"])
        for c in range(1, 8):
            wq.cell(row=r, column=c).border = BOX
            wq.cell(row=r, column=c).font = BODY_FONT
            wq.cell(row=r, column=c).alignment = Alignment(
                wrap_text=True, vertical="top")
    r = quar_total_row
    wq.cell(row=r, column=1, value="TOTAL QUARANTINED").font = Font(
        bold=True, size=11)
    wq.cell(row=r, column=2,
           value=f"=COUNTA(A3:A{quar_last})" if n_quar else 0
           ).font = Font(bold=True, size=11)
    wq.cell(row=r, column=3,
           value="confirm against the paper bills").font = BODY_FONT
    for c in range(1, 8):
        wq.cell(row=r, column=c).border = BOX
        wq.cell(row=r, column=c).fill = LIGHT_FILL
    for i, w in enumerate([12, 12, 44, 26, 14, 16, 18], start=1):
        wq.column_dimensions[get_column_letter(i)].width = w
    wq.freeze_panes = "A3"
    wq.sheet_properties.pageSetUpPr.fitToPage = True
    wq.page_setup.orientation = "landscape"
    wq.page_setup.fitToWidth = 1
    wq.page_setup.fitToHeight = 1

    # ================= Data Dictionary =================
    wdd = wb.create_sheet("Data Dictionary")
    wdd.column_dimensions["A"].width = 30
    wdd.column_dimensions["B"].width = 22
    wdd.column_dimensions["C"].width = 78
    wdd.merge_cells("A1:C1")
    wdd["A1"] = "Data dictionary — Indus Traders SAMPLE data"
    wdd["A1"].font = TITLE_FONT
    counts_dd = summary["counts"]
    rev_dd = summary["revenue"]
    dq_dd = summary["data_quality"]
    monthly_only = [m for m in summary["monthly"]
                    if m["month"] != "TOTAL"]
    worst_m = max(monthly_only, key=lambda m: m["revenue_removed_pct"])
    best_m = min(monthly_only, key=lambda m: m["revenue_removed_pct"])
    rows = [
        ("FILE / TABLE", "COLUMN", "MEANING"),
        ("data/raw/messy_sales_SAMPLE.csv", "sale_id",
         f"Sale-line key ({counts_dd['rows_in']} lines in the file as "
         f"received, {summary['period']}). "
         f"{counts_dd['exact_duplicate']} exact copies share a sale_id "
         f"with their original; {counts_dd['fuzzy_duplicate']} fuzzy "
         f"copies carry a new sale_id."),
        ("data/raw/messy_sales_SAMPLE.csv", "sale_date",
         "Date of the sale — in the file as ISO YYYY-MM-DD, DD/MM/YYYY "
         "or '12 Jan 2026'. All three parse to the same day; a date in "
         "no accepted form is quarantined."),
        ("data/raw/messy_sales_SAMPLE.csv", "order_id / customer_id",
         f"Order number and customer code "
         f"({facts['customers']} customers in the file)."),
        ("data/raw/messy_sales_SAMPLE.csv", "customer_name / phone / email",
         "Customer name (may carry leading/trailing spaces), phone in "
         f"mixed formats, email ({counts_dd.get('blank_emails', 0)} "
         "blank in the clean file — never invented)."),
        ("data/raw/messy_sales_SAMPLE.csv", "channel",
         f"{', '.join(facts['channels'])}."),
        ("data/raw/messy_sales_SAMPLE.csv", "product / category / city",
         f"{len(facts['products'])} products in "
         f"{len(facts['categories'])} categories; "
         f"{len(facts['cities'])} cities "
         f"({', '.join(facts['cities'])}). Spellings vary — see the "
         "Dictionary sheet for every accepted variant."),
        ("data/raw/messy_sales_SAMPLE.csv", "qty / unit_price_pkr",
         "Quantity (may be '2 pcs' text, or negative for a return) and "
         "selling price per unit."),
        ("data/raw/messy_sales_SAMPLE.csv", "line_amount_pkr",
         "qty x unit_price — in the file as 'Rs. 1,500', '1,500' or a "
         f"plain number. Blank or wrong on quarantined rows "
         f"({counts_dd['rows_quarantined']} held back)."),
        ("data/raw/data_manifest.json", "planted_defects",
         "The planted-defect list (counts + sale_ids) the checks verify "
         f"against: {counts_dd['total_defects']} defects in "
         f"{len(counts_dd['defects_by_class'])} classes."),
        ("data/standardisation_dictionary.csv", "field / raw_variant / "
         "canonical_value",
         f"{counts_dd['dictionary_rows']} rows: every canonical value "
         "and every messy spelling the cleaner accepts. A value in "
         "none of the lists is quarantined, never guessed."),
        ("KPI — rows", "before_after_summary",
         f"{counts_dd['rows_in']} rows in, {counts_dd['rows_clean']} "
         f"clean, {counts_dd['rows_quarantined']} quarantined, "
         f"{counts_dd['duplicates_removed']} duplicates removed."),
        ("KPI — revenue", "before_after_summary",
         f"Before {money(rev_dd['revenue_before_pkr'])}, after "
         f"{money(rev_dd['revenue_after_pkr'])} — "
         f"{money(rev_dd['duplicate_revenue_pkr'])} removed with the "
         f"duplicates ({rev_dd['revenue_removed_pct']:.2f}%) and "
         f"{money(rev_dd.get('quarantined_revenue_pkr', 0))} held in "
         "quarantine. The bridge closes to the rupee."),
        ("KPI — DQ score", "dq_scores",
         f"Overall {summary['data_quality_overall']['before_pct']:.2f}% "
         f"before, {summary['data_quality_overall']['after_pct']:.2f}% "
         f"after. Completeness {dq_dd['completeness']['before_pct']:.2f}% "
         f"→ {dq_dd['completeness']['after_pct']:.2f}%; validity "
         f"{dq_dd['validity']['before_pct']:.2f}% → "
         f"{dq_dd['validity']['after_pct']:.2f}%; consistency "
         f"{dq_dd['consistency']['before_pct']:.2f}% → "
         f"{dq_dd['consistency']['after_pct']:.2f}%; uniqueness "
         f"{dq_dd['uniqueness']['before_pct']:.2f}% → "
         f"{dq_dd['uniqueness']['after_pct']:.2f}%."),
        ("KPI — worst / best month", "Summary C16 / C17",
         "MINIFS (best, C16) / MAXIFS (worst, C17) over the monthly "
         "removed-% column, written with the _xlfn. prefix so "
         "LibreOffice recalculates them. "
         f"Worst: {month_label(worst_m['month'])}, "
         f"{worst_m['revenue_removed_pct']:.2f}%. Best: "
         f"{month_label(best_m['month'])}, "
         f"{best_m['revenue_removed_pct']:.2f}%."),
        ("KPI — average removed %", "Summary C18",
         "AGGREGATE(1, 6, …) — average ignoring errors — also "
         "_xlfn.-prefixed."),
        ("Cleaning rule — dedupe", "src/clean.py",
         "Exact copies first (all 14 columns identical), then fuzzy "
         "copies (same order + canonical product + qty + price + "
         "amount + customer). First occurrence kept, rest removed."),
        ("Cleaning rule — quarantine", "src/clean.py",
         "A row that cannot be cleaned honestly (blank/unparseable "
         "qty, price or amount; unparseable date; unknown spelling; "
         "amount != qty x price) is quarantined, never filled in or "
         "guessed. A blank or invalid email stays blank in the clean "
         "file — an email is never invented."),
        ("Cleaning rule — returns", "src/clean.py",
         "Negative qty is a return: kept in the clean file with "
         "return_flag = 1 and a negative amount, never deleted. "
         f"{counts_dd['returns_kept']} returns in this file, "
         f"{money(counts_dd.get('returns_total_pkr', 0))}."),
        ("DATABASE", "data/processed/indus.db",
         "SQLite (staging_messy, messy_sales, std_dictionary, "
         "clean_sales, quarantine, cleaning_decisions, dq_scores, "
         "duplicate_candidates_*, standardisation_audit, completeness, "
         "before_after_summary). Rebuilds from the scripts; never uploaded."),
    ]
    r = 3
    for a, b, c in rows:
        wdd.cell(row=r, column=1, value=a)
        wdd.cell(row=r, column=2, value=b)
        wdd.cell(row=r, column=3, value=c)
        for col in range(1, 4):
            cell = wdd.cell(row=r, column=col)
            cell.border = BOX
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            if r == 3:
                cell.fill = NAVY_FILL
                cell.font = HEAD_FONT
            else:
                cell.font = BODY_FONT
        wdd.row_dimensions[r].height = 30 if r > 3 else 18
        r += 1

    # ================= Summary (cover) =================
    cov = wb.create_sheet("Summary", 0)
    cov.sheet_properties.pageSetUpPr.fitToPage = True
    cov.page_setup.orientation = "portrait"
    cov.page_setup.paperSize = cov.PAPERSIZE_A4
    cov.page_setup.fitToWidth = 1
    cov.page_setup.fitToHeight = 0
    for col, w in zip("ABCDEF", (36, 20, 20, 15, 15, 16)):
        cov.column_dimensions[col].width = w

    cov.merge_cells("A1:F1")
    cov["A1"] = "Indus Traders — Data Cleansing Service Pack"
    cov["A1"].font = TITLE_FONT
    cov.merge_cells("A2:F2")
    cov["A2"] = (f"{summary['period']}  ·  Send us your messy file, get "
                 "a clean one back  ·  SAMPLE data — fictional general "
                 "store, Multan")
    cov["A2"].font = SUB_FONT
    cov.merge_cells("A3:F3")
    cov["A3"] = ("The KPI values below are live formulas on the Before "
                 "vs After, Defect Register and Quarantine sheets")
    cov["A3"].font = SMALL_FONT

    section_head(cov, 4, "THE RESULT — ONE MESSY FILE, CLEANED")
    rev = summary["revenue"]
    counts = summary["counts"]
    dq_overall = summary["data_quality_overall"]
    cards = [
        ("Rows received", f"='Before vs After'!B{monthly_total_row}",
         "num", f"{counts['rows_in']} lines in the file as sent"),
        ("Rows clean", f"='Before vs After'!C{monthly_total_row}",
         "num", "the file the client receives"),
        ("Rows quarantined", f"='Quarantine'!B{quar_total_row}",
         "num", "cannot clean honestly — never invented"),
        ("Duplicates removed",
         f"=COUNTIF('Defect Register'!A3:A{defect_last},"
         f"\"exact_duplicate\")+COUNTIF('Defect Register'!A3:A{defect_last},"
         f"\"fuzzy_duplicate\")" if n_defects else 0, "num",
         f"{counts['exact_duplicate']} exact copies + "
         f"{counts['fuzzy_duplicate']} same-sale re-typed"),
        ("Revenue before (PKR)",
         f"='Before vs After'!E{monthly_total_row}", "PKR",
         "as the file states it, duplicates included"),
        ("Revenue after (PKR)",
         f"='Before vs After'!F{monthly_total_row}", "PKR",
         "the clean file — no sale counted twice"),
        ("Revenue removed (PKR)",
         f"='Before vs After'!G{monthly_total_row}", "PKR",
         f"{rev['revenue_removed_pct']:.2f}% of revenue before was "
         "duplicates"),
        ("DQ score before", f"='Before vs After'!B{dq_overall_row}",
         "pct", "measured on the file as received"),
        ("DQ score after", f"='Before vs After'!C{dq_overall_row}",
         "pct", "measured on the clean file"),
        ("Best month removed % (MINIFS)",
         f"=_xlfn.MINIFS('Before vs After'!H2:H{last_month_row},"
         f"'Before vs After'!H2:H{last_month_row},\">-100\")", "pct",
         f"=\"Best month: \"&INDEX('Before vs After'!A2:A{last_month_row},"
         f"MATCH(_xlfn.MINIFS('Before vs After'!H2:H{last_month_row},"
         f"'Before vs After'!H2:H{last_month_row},\">-100\"),"
         f"'Before vs After'!H2:H{last_month_row},0))"),
        ("Worst month removed % (MAXIFS)",
         f"=_xlfn.MAXIFS('Before vs After'!H2:H{last_month_row},"
         f"'Before vs After'!H2:H{last_month_row},\">-100\")", "pct",
         f"=\"Worst month: \"&INDEX('Before vs After'!A2:A{last_month_row},"
         f"MATCH(_xlfn.MAXIFS('Before vs After'!H2:H{last_month_row},"
         f"'Before vs After'!H2:H{last_month_row},\">-100\"),"
         f"'Before vs After'!H2:H{last_month_row},0))"),
        ("Average monthly removed % (AGGREGATE)",
         f"=_xlfn.AGGREGATE(1,6,'Before vs After'!H2:H{last_month_row})",
         "pct",
         f"average of the {len(monthly)} monthly removed % values"),
    ]
    cov.merge_cells("A6:B6") if False else None
    # header row for the KPI block
    cov.merge_cells("A6:B6")
    cov["A6"] = "KPI"
    cov.merge_cells("C6:D6")
    cov["C6"] = "Value"
    cov.merge_cells("E6:F6")
    cov["E6"] = "Note"
    for col in ("A6", "C6", "E6"):
        cov[col].fill = NAVY_FILL
        cov[col].font = HEAD_FONT
        cov[col].alignment = Alignment(horizontal="center", vertical="center")
        cov[col].border = BOX
    # NOTE: the KPI cards start at row 5 in the original plan; the
    # header above occupies row 6, so cards run rows 7–18.
    for i, (label, formula, kind, note) in enumerate(cards):
        r = 7 + i
        cov.merge_cells(f"A{r}:B{r}")
        cov.cell(row=r, column=1, value=label).font = BODY_FONT
        cov.cell(row=r, column=1).border = BOX
        cov.merge_cells(f"C{r}:D{r}")
        v = cov.cell(row=r, column=3, value=formula)
        v.border = BOX
        v.font = Font(bold=True, size=11)
        if kind == "PKR":
            v.number_format = PKR_FMT
        elif kind == "pct":
            v.number_format = PCT_FMT
        else:
            v.number_format = '#,##0'
        cov.merge_cells(f"E{r}:F{r}")
        n = cov.cell(row=r, column=5)
        n.border = BOX
        n.font = BODY_FONT
        n.value = note
    # fix the first card's label row: row 5 holds the verdict-style line
    cov.merge_cells("A5:F5")
    cov["A5"] = (f"{counts['rows_in']} rows in → {counts['rows_clean']} "
                 f"clean · {counts['rows_quarantined']} quarantined · "
                 f"{counts['duplicates_removed']} duplicates removed · "
                 f"{counts['total_defects']} defects fixed · DQ "
                 f"{dq_overall['before_pct']}% → "
                 f"{dq_overall['after_pct']}%")
    cov["A5"].font = Font(bold=True, size=12, color="1F7A3A")
    cov["A5"].fill = GREEN_FILL
    cov["A5"].alignment = Alignment(horizontal="center", vertical="center")
    cov.row_dimensions[5].height = 24

    sr = 7 + len(cards) + 2
    section_head(cov, sr, "DEFECTS BY CLASS — LIVE COUNTS FROM THE DEFECT REGISTER")
    sr += 1
    cov.merge_cells(f"A{sr}:B{sr}")
    cov.cell(row=sr, column=1, value="Defect class").font = HEAD_FONT
    cov.cell(row=sr, column=1).fill = NAVY_FILL
    cov.cell(row=sr, column=1).border = BOX
    cov.merge_cells(f"C{sr}:D{sr}")
    cov.cell(row=sr, column=3, value="Count").font = HEAD_FONT
    cov.cell(row=sr, column=3).fill = NAVY_FILL
    cov.cell(row=sr, column=3).border = BOX
    cov.merge_cells(f"E{sr}:F{sr}")
    cov.cell(row=sr, column=5, value="Revenue impact (PKR)").font = HEAD_FONT
    cov.cell(row=sr, column=5).fill = NAVY_FILL
    cov.cell(row=sr, column=5).border = BOX
    sr += 1
    class_first = sr
    present_classes = [(k, label) for k, label in CLASS_ROWS
                       if counts["defects_by_class"].get(k)]
    present_classes += [(k, k.replace("_", " ").title())
                        for k in counts["defects_by_class"]
                        if k not in dict(CLASS_ROWS)]
    for dtype, label in present_classes:
        cov.merge_cells(f"A{sr}:B{sr}")
        cov.cell(row=sr, column=1, value=label).font = BODY_FONT
        cov.cell(row=sr, column=1).border = BOX
        cov.merge_cells(f"C{sr}:D{sr}")
        v = cov.cell(row=sr, column=3,
                    value=f"=COUNTIF('Defect Register'!A3:A{defect_last},"
                          f"\"{dtype}\")")
        v.font = Font(bold=True, size=11)
        v.border = BOX
        cov.merge_cells(f"E{sr}:F{sr}")
        v = cov.cell(row=sr, column=5,
                    value=f"=SUMIF('Defect Register'!A3:A{defect_last},"
                          f"\"{dtype}\",'Defect Register'!H3:H{defect_last})")
        v.font = Font(bold=True, size=11)
        v.border = BOX
        v.number_format = PKR_FMT
        sr += 1
    cov.merge_cells(f"A{sr}:B{sr}")
    cov.cell(row=sr, column=1, value="TOTAL").font = Font(bold=True, size=11)
    cov.cell(row=sr, column=1).border = BOX
    cov.cell(row=sr, column=1).fill = LIGHT_FILL
    cov.merge_cells(f"C{sr}:D{sr}")
    v = cov.cell(row=sr, column=3, value=f"=SUM(C{class_first}:C{sr - 1})")
    v.font = Font(bold=True, size=11)
    v.border = BOX
    v.fill = LIGHT_FILL
    cov.merge_cells(f"E{sr}:F{sr}")
    v = cov.cell(row=sr, column=5, value=f"=SUM(E{class_first}:E{sr - 1})")
    v.font = Font(bold=True, size=11)
    v.border = BOX
    v.fill = LIGHT_FILL
    v.number_format = PKR_FMT
    class_total_row = sr
    sr += 2
    section_head(cov, sr, "WHAT THE CLIENT MUST DO NEXT")
    sr += 1
    for j, step in enumerate(summary["next_steps"], start=1):
        cov.merge_cells(f"A{sr}:F{sr}")
        cell = cov.cell(row=sr, column=1, value=f"{j}. {step}")
        cell.font = BODY_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        cov.row_dimensions[sr].height = max(
            30, 15 * math.ceil(len(cell.value) / 130))
        sr += 1
    sr += 1
    section_head(cov, sr, "THE CLEANING IN TWO PICTURES")
    chart_row = sr + 1
    img1 = XLImage(str(ROOT / "outputs" / "monthly_revenue_before_after.png"))
    img1.width, img1.height = 760, 334
    cov.add_image(img1, f"A{chart_row}")
    img2 = XLImage(str(ROOT / "outputs" / "dq_before_after.png"))
    img2.width, img2.height = 760, 334
    cov.add_image(img2, f"A{chart_row + 19}")
    foot_row = chart_row + 38
    cov.merge_cells(f"A{foot_row}:F{foot_row}")
    cov.cell(row=foot_row, column=1, value=(
        f"SAMPLE — Indus Traders is fictional; the {counts['rows_in']} "
        f"lines are generated with seed 35, and the "
        f"{counts['total_defects']} defects were planted on purpose so "
        "the cleaner could be proven against them. What is real is "
        "the method: the KPI values above are live formulas, "
        "recomputed from the loaded file. Best/worst month use "
        "MINIFS/MAXIFS and the average month uses AGGREGATE, written "
        "with the _xlfn. prefix so LibreOffice recalculates them. "
        f"Revenue before {money(rev['revenue_before_pkr'])} · after "
        f"{money(rev['revenue_after_pkr'])} · duplicates removed "
        f"{money(rev['duplicate_revenue_pkr'])} · DQ "
        f"{dq_overall['before_pct']}% → {dq_overall['after_pct']}%."
    )).font = SMALL_FONT
    cov.cell(row=foot_row, column=1).alignment = Alignment(
        wrap_text=True, vertical="top")
    cov.row_dimensions[foot_row].height = 60

    wb.save(OUT)
    print(f"wrote {OUT.name} — sheets: {wb.sheetnames} "
          f"(defects {n_defects}, dictionary {n_dict}, "
          f"quarantine {n_quar})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
