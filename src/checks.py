#!/usr/bin/env python3
"""P35 — verification suite: proves the pack, never trusts it.

Recomputes everything independently — from the raw messy CSV in
Python, not from the database — and compares it with the database,
the clean file, the workbook (recalculated in LibreOffice), the
report PDF, the summary.json and the README. A mistake in any one
shows up as a failure. Includes an independent re-implementation of
the whole clean (exact + fuzzy dedupe, standardisation, quarantine)
that must reproduce the defect register row for row — and a check
that the re-found defects are exactly the planted list in
data_manifest.json, no more, no fewer.

Usage:  python3 src/checks.py   (exit 0 = all passing)
"""
import csv
import json
import re
import shutil
import sqlite3
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "processed" / "indus.db"
XLSX = ROOT / "outputs" / "data_cleansing_service_workbook_SAMPLE.xlsx"
PDF = ROOT / "outputs" / "data_cleansing_before_after_report_SAMPLE.pdf"
SUMMARY = ROOT / "outputs" / "before_after_summary.json"
DEFECTS_CSV = ROOT / "outputs" / "defects.csv"
CLEAN_CSV = ROOT / "outputs" / "cleaned_sales_SAMPLE.csv"

CHECKS = 0
FAILURES = []

FIELDS = ["sale_id", "sale_date", "order_id", "customer_id",
          "customer_name", "phone", "email", "channel", "product",
          "category", "city", "qty", "unit_price_pkr", "line_amount_pkr"]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
INT_RE = re.compile(r"^-?\d+$")
NUM_RE = re.compile(r"^-?\d+(\.\d+)?$")


def check(name, ok, detail=""):
    global CHECKS
    CHECKS += 1
    if not ok:
        FAILURES.append(f"{name}  ({detail})")
    print(f"{'PASS' if ok else 'FAIL'}  {name}"
          + (f"  ({detail})" if detail and not ok else ""))


def close(a, b, tol=0.01):
    return a is not None and b is not None and abs(a - b) <= tol


def parse_date(text):
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d %b %Y"):
        try:
            d = datetime.strptime((text or "").strip(), fmt).date()
            return d.isoformat(), d.strftime("%Y-%m"), fmt
        except ValueError:
            continue
    return None, None, "bad"


def parse_amount(text):
    if text is None or str(text).strip() == "":
        return None
    t = str(text).replace("Rs.", "").replace(",", "").strip()
    try:
        return float(t)
    except ValueError:
        return None


def parse_qty(text):
    if text is None or str(text).strip() == "":
        return None
    t = str(text).strip()
    m = re.match(r"^(-?\d+)", t)
    return int(m.group(1)) if m else None


def canonical_phone(text):
    digits = re.sub(r"\D", "", text or "")
    if digits.startswith("92") and len(digits) == 12:
        digits = "0" + digits[2:]
    if len(digits) == 11 and digits.startswith("03"):
        return f"{digits[:4]}-{digits[4:]}"
    return (text or "").strip()


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def main():
    # ================= 1. Files exist =================
    expected = [
        "README.md", "PACKAGE-NOTE.md", "requirements.txt", ".gitignore",
        "LICENSE",
        "data/README.md", "data/schema.sql",
        "data/standardisation_dictionary.csv",
        "data/raw/messy_sales_SAMPLE.csv", "data/raw/data_manifest.json",
        "data/processed/indus.db",
        "docs/intake_spec.md", "docs/standardisation_dictionary.md",
        "sql/01_duplicate_candidates.sql",
        "sql/02_standardisation_audit.sql",
        "sql/03_completeness.sql",
        "sql/04_before_after_summary.sql",
        "src/generate_data.py", "src/load_data.py", "src/clean.py",
        "src/build_charts.py", "src/build_workbook.py",
        "src/build_report.py", "src/checks.py",
        "outputs/cleaned_sales_SAMPLE.csv", "outputs/defects.csv",
        "outputs/cleaning_decisions.csv",
        "outputs/before_after_summary.json",
        "outputs/data_cleansing_service_workbook_SAMPLE.xlsx",
        "outputs/data_cleansing_before_after_report_SAMPLE.pdf",
        "outputs/defect_breakdown.png", "outputs/dq_before_after.png",
        "outputs/monthly_revenue_before_after.png",
    ]
    for rel in expected:
        check(f"file exists: {rel}", (ROOT / rel).exists())
    if [rel for rel in expected if not (ROOT / rel).exists()]:
        print(f"\n{CHECKS - len(FAILURES)}/{CHECKS} checks passed, "
              f"{len(FAILURES)} failed")
        for f in FAILURES:
            print(f"  FAILED: {f}")
        print("Rebuild first: generate_data -> load_data -> clean "
              "-> build_charts -> build_workbook -> build_report")
        sys.exit(1)

    # ================= 1b. Pins + docs (regression: Dec 2026 review)
    req = (ROOT / "requirements.txt").read_text()
    check("requirements: matplotlib==3.8.4 pinned (3.6.3 has no 3.12 "
          "wheel — a fresh clone could not install)",
          "matplotlib==3.8.4" in req and "matplotlib==3.6.3" not in req)
    readme0 = (ROOT / "README.md").read_text()
    check("README reproduce block has the pip install step",
          "pip install -r requirements.txt" in readme0)
    intake = (ROOT / "docs" / "intake_spec.md").read_text()
    check("intake spec: 9 required columns (the table lists 9 'yes')",
          "9 required columns" in intake
          and "7 required columns" not in intake)
    stddoc = (ROOT / "docs" / "standardisation_dictionary.md").read_text()
    check("dictionary doc headings: Categories / Cities (not "
          "Categorys / Citys)",
          "## Categories" in stddoc and "## Cities" in stddoc
          and "Categorys" not in stddoc and "Citys" not in stddoc)

    raw = read_csv(ROOT / "data" / "raw" / "messy_sales_SAMPLE.csv")
    manifest = json.loads(
        (ROOT / "data" / "raw" / "data_manifest.json").read_text())
    summary = json.loads(SUMMARY.read_text())
    defects = read_csv(DEFECTS_CSV)
    clean = read_csv(CLEAN_CSV)
    dictionary = read_csv(ROOT / "data" / "standardisation_dictionary.csv")
    lookup = {(d["field"], d["raw_variant"]): d["canonical_value"]
              for d in dictionary}

    # ================= 2. Raw file + manifest =================
    check("raw file: 835 rows", len(raw) == 835, f"{len(raw)}")
    check("raw file: 14 columns", list(raw[0].keys()) == FIELDS,
          str(list(raw[0].keys())))
    check("manifest: seed is 35", manifest.get("seed") == 35)
    planted = manifest["planted_defects"]
    planted_total = sum(len(v) for v in planted.values())
    check("manifest: 323 defects planted", planted_total == 323,
          f"{planted_total}")
    check("manifest: 13 defect classes", len(planted) == 13,
          f"{len(planted)}")
    check("dictionary: 153 rows", len(dictionary) == 153,
          f"{len(dictionary)}")
    check("dictionary: 25 products / 5 categories / 5 cities",
          len({d["canonical_value"] for d in dictionary
               if d["field"] == "product"}) == 25
          and len({d["canonical_value"] for d in dictionary
                   if d["field"] == "category"}) == 5
          and len({d["canonical_value"] for d in dictionary
                   if d["field"] == "city"}) == 5)

    # ================= 3. Independent recompute of the clean ====
    # Parse every raw row with fresh code (same rules as load_data.py).
    parsed = []
    for i, r in enumerate(raw, start=1):
        iso, month, fmt = parse_date(r["sale_date"])
        parsed.append({
            "row_no": i, "raw": r, "iso": iso, "month": month,
            "fmt": fmt,
            "qty": parse_qty(r["qty"]),
            "price": parse_amount(r["unit_price_pkr"]),
            "amount": parse_amount(r["line_amount_pkr"]),
            "product_c": lookup.get(("product", r["product"]), r["product"]),
            "category_c": lookup.get(("category", r["category"]),
                                     r["category"]),
            "city_c": lookup.get(("city", r["city"]), r["city"]),
            "phone_c": canonical_phone(r["phone"]),
            "email_ok": bool(EMAIL_RE.match((r["email"] or "").strip())),
            "name_c": (r["customer_name"] or "").strip(),
        })
    # 3a. exact dedupe (whole-row identical, first kept)
    groups = defaultdict(list)
    for p in parsed:
        groups[tuple(p["raw"][c] for c in FIELDS)].append(p)
    removed = set()
    exact_ids = []
    for key, rows in groups.items():
        if len(rows) > 1:
            for dup in rows[1:]:
                removed.add(dup["row_no"])
                exact_ids.append(dup["raw"]["sale_id"])
    # 3b. fuzzy dedupe (same order + product + qty + price + amount
    #     + customer, re-typed)
    fgroups = defaultdict(list)
    for p in parsed:
        if p["row_no"] in removed or p["qty"] is None or p["amount"] is None:
            continue
        fgroups[(p["raw"]["order_id"], p["product_c"], p["qty"], p["price"],
                 p["amount"], p["raw"]["customer_id"])].append(p)
    fuzzy_ids = []
    for key, rows in fgroups.items():
        if len(rows) > 1:
            for dup in rows[1:]:
                removed.add(dup["row_no"])
                fuzzy_ids.append(dup["raw"]["sale_id"])
    survivors = [p for p in parsed if p["row_no"] not in removed]
    # 3c. quarantine (blank qty or blank amount)
    quarantined = [p for p in survivors
                   if p["qty"] is None or p["amount"] is None]
    clean_rows = [p for p in survivors
                  if p not in quarantined]
    check("recompute: 25 exact duplicates", len(exact_ids) == 25,
          f"{len(exact_ids)}")
    check("recompute: 10 fuzzy duplicates", len(fuzzy_ids) == 10,
          f"{len(fuzzy_ids)}")
    check("recompute: 35 duplicates removed", len(removed) == 35)
    check("recompute: 10 quarantined", len(quarantined) == 10,
          f"{len(quarantined)}")
    check("recompute: 790 clean rows", len(clean_rows) == 790,
          f"{len(clean_rows)}")
    rev_before = round(sum(p["amount"] or 0.0 for p in parsed), 2)
    rev_after = round(sum(p["amount"] or 0.0 for p in clean_rows), 2)
    dup_rev = round(sum(p["amount"] or 0.0 for p in parsed
                        if p["row_no"] in removed), 2)
    check("recompute: revenue before PKR 8,157,367",
          close(rev_before, 8157367.0), f"{rev_before:,.2f}")
    check("recompute: revenue after PKR 7,896,159",
          close(rev_after, 7896159.0), f"{rev_after:,.2f}")
    check("recompute: duplicate revenue PKR 261,208",
          close(dup_rev, 261208.0), f"{dup_rev:,.2f}")
    check("recompute: money bridge closes",
          close(rev_before - dup_rev, rev_after))
    returns = [p for p in clean_rows if (p["qty"] or 0) < 0]
    ret_sum = round(sum(p["amount"] or 0.0 for p in returns), 2)
    check("recompute: 8 returns kept", len(returns) == 8,
          f"{len(returns)}")
    check("recompute: returns total PKR -138,760",
          close(ret_sum, -138760.0), f"{ret_sum:,.2f}")

    # 3d. defect counts per class, recomputed from the raw file
    def class_count(name, fn):
        return sum(1 for p in clean_rows if fn(p))

    recomputed_classes = {
        "product_variant": class_count(
            "product_variant",
            lambda p: p["raw"]["product"] != p["product_c"]),
        "category_variant": class_count(
            "category_variant",
            lambda p: p["raw"]["category"] != p["category_c"]),
        "city_variant": class_count(
            "city_variant", lambda p: p["raw"]["city"] != p["city_c"]),
        "date_format": class_count(
            "date_format", lambda p: p["fmt"] != "%Y-%m-%d"),
        "amount_as_text": class_count(
            "amount_as_text",
            lambda p: "Rs." in (p["raw"]["line_amount_pkr"] or "")
            or "," in (p["raw"]["line_amount_pkr"] or "")),
        "qty_as_text": class_count(
            "qty_as_text",
            lambda p: not INT_RE.match((p["raw"]["qty"] or "").strip())),
        "phone_format": class_count(
            "phone_format",
            lambda p: p["raw"]["phone"] != p["phone_c"]),
        "email_invalid": class_count(
            "email_invalid", lambda p: not p["email_ok"]),
        "whitespace": class_count(
            "whitespace",
            lambda p: p["raw"]["customer_name"] != p["name_c"]),
        "negative_qty_return": class_count(
            "negative_qty_return", lambda p: (p["qty"] or 0) < 0),
        "missing_qty_price": len(quarantined),
        "exact_duplicate": len(exact_ids),
        "fuzzy_duplicate": len(fuzzy_ids),
    }
    found_classes = Counter(d["defect_type"] for d in defects)
    for cls, n in sorted(recomputed_classes.items()):
        check(f"defect class {cls}: recomputed {n} = register "
              f"{found_classes.get(cls, 0)}",
              found_classes.get(cls, 0) == n,
              f"register {found_classes.get(cls, 0)}")
        check(f"defect class {cls}: recomputed {n} = planted "
              f"{len(planted.get(cls, []))}",
              len(planted.get(cls, [])) == n,
              f"planted {len(planted.get(cls, []))}")
    check("defects.csv: 323 rows", len(defects) == 323, f"{len(defects)}")
    check("defects.csv total = summary total",
          len(defects) == summary["counts"]["total_defects"])
    # Per-class sale_id sets: re-found == planted, exactly.
    for cls, entries in sorted(planted.items()):
        planted_ids = {e["sale_id"] for e in entries}
        found_ids = {d["sale_id"] for d in defects
                     if d["defect_type"] == cls}
        check(f"planted == re-found sale_ids: {cls}",
              planted_ids == found_ids,
              f"planted-only {sorted(planted_ids - found_ids)[:3]} "
              f"found-only {sorted(found_ids - planted_ids)[:3]}")

    # ================= 4. Clean file =================
    check("clean file: 790 rows", len(clean) == 790, f"{len(clean)}")
    check("clean file: sale_ids unique",
          len({r["sale_id"] for r in clean}) == 790)
    check("clean file: revenue sums to PKR 7,896,159",
          close(sum(float(r["line_amount_pkr"]) for r in clean), 7896159.0))
    check("clean file: every line_amount = qty x unit_price",
          all(close(float(r["line_amount_pkr"]),
                    float(r["qty"]) * float(r["unit_price_pkr"]))
              for r in clean))
    check("clean file: all dates ISO",
          all(re.match(r"^\d{4}-\d{2}-\d{2}$", r["sale_date"])
              for r in clean))
    check("clean file: products canonical only",
          {r["product"] for r in clean} <=
          {d["canonical_value"] for d in dictionary
           if d["field"] == "product"})
    check("clean file: categories canonical only",
          {r["category"] for r in clean} <=
          {d["canonical_value"] for d in dictionary
           if d["field"] == "category"})
    check("clean file: cities canonical only",
          {r["city"] for r in clean} <=
          {d["canonical_value"] for d in dictionary
           if d["field"] == "city"})
    check("clean file: phones all 03XX-XXXXXXX",
          all(re.match(r"^03\d\d-\d{7}$", r["phone"]) for r in clean))
    check("clean file: 15 blank emails (never invented)",
          sum(1 for r in clean if r["email"].strip() == "") == 15)
    check("clean file: 8 returns flagged",
          sum(1 for r in clean if r["return_flag"] == "1") == 8)
    check("clean file: sale_ids exactly the recomputed clean set",
          {r["sale_id"] for r in clean}
          == {p["raw"]["sale_id"] for p in clean_rows})

    # ================= 5. Database =================
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    check("db: clean_sales 790",
          con.execute("SELECT COUNT(*) FROM clean_sales").fetchone()[0] == 790)
    check("db: quarantine 10",
          con.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0] == 10)
    check("db: cleaning_decisions 323",
          con.execute("SELECT COUNT(*) FROM cleaning_decisions")
          .fetchone()[0] == 323)
    check("db: clean revenue PKR 7,896,159",
          close(con.execute("SELECT ROUND(SUM(line_amount_pkr),2) "
                            "FROM clean_sales").fetchone()[0], 7896159.0))
    total = dict(con.execute(
        "SELECT * FROM before_after_summary WHERE month='TOTAL'")
        .fetchone())
    check("db: TOTAL rows_before 835", total["rows_before"] == 835)
    check("db: TOTAL rows_after 790", total["rows_after"] == 790)
    check("db: TOTAL revenue_before PKR 8,157,367",
          close(total["revenue_before_pkr"], 8157367.0))
    check("db: TOTAL revenue_after PKR 7,896,159",
          close(total["revenue_after_pkr"], 7896159.0))
    monthly = [dict(r) for r in con.execute(
        "SELECT * FROM before_after_summary WHERE month != 'TOTAL' "
        "ORDER BY month")]
    check("db: 6 monthly rows", len(monthly) == 6)
    check("db: monthly rows_before sum to 835 (quarantined included)",
          sum(m["rows_before"] for m in monthly) == 835,
          f"{sum(m['rows_before'] for m in monthly)}")
    check("db: monthly revenue_before sums to total",
          close(sum(m["revenue_before_pkr"] for m in monthly),
                total["revenue_before_pkr"]))
    check("db: monthly revenue_after sums to total",
          close(sum(m["revenue_after_pkr"] for m in monthly),
                total["revenue_after_pkr"]))
    dq = {r["dimension"]: dict(r) for r in con.execute(
        "SELECT * FROM dq_scores")}
    check("db: DQ overall 97.17 -> 99.97",
          close(dq["overall"]["before_pct"], 97.17)
          and close(dq["overall"]["after_pct"], 99.97),
          f"{dq['overall']['before_pct']} -> {dq['overall']['after_pct']}")
    check("db: summary.json matches the db TOTAL",
          summary["counts"]["rows_in"] == total["rows_before"]
          and summary["counts"]["rows_clean"] == total["rows_after"]
          and close(summary["revenue"]["revenue_before_pkr"],
                    total["revenue_before_pkr"])
          and close(summary["revenue"]["revenue_after_pkr"],
                    total["revenue_after_pkr"]))
    check("db: summary monthly == db monthly",
          [m["month"] for m in summary["monthly"] if m["month"] != "TOTAL"]
          == [m["month"] for m in monthly])
    # SQL audit tables (sql/01-03, built by load_data.py — the suite
    # never checked them before the Dec 2026 review).
    check("db: duplicate_candidates_exact 25 groups / 50 rows",
          tuple(con.execute("SELECT COUNT(*), SUM(occurrences) FROM "
                            "duplicate_candidates_exact").fetchone())
          == (25, 50))
    check("db: duplicate_candidates_fuzzy 35 groups / 70 rows",
          tuple(con.execute("SELECT COUNT(*), SUM(occurrences) FROM "
                            "duplicate_candidates_fuzzy").fetchone())
          == (35, 70))
    comp = {r["column_name"]: dict(r) for r in con.execute(
        "SELECT * FROM completeness")}
    check("db: completeness blanks email 5 / qty 10 / amount 10",
          comp["email"]["blanks"] == 5
          and comp["qty"]["blanks"] == 10
          and comp["line_amount_pkr"]["blanks"] == 10,
          str({k: comp[k]["blanks"] for k in
               ("email", "qty", "line_amount_pkr")}))
    audit = {r["field"]: dict(r) for r in con.execute(
        "SELECT * FROM standardisation_audit")}
    # Audit counts run over the whole raw file INCLUDING the duplicate
    # rows, so they are higher than the defect-register counts:
    # product 40 + 10 dup rows = 50, date 30 + 10 fuzzy (DD/MM/YYYY)
    # = 40, amount 35 + 10 fuzzy ("Rs." text) = 45.
    check("db: standardisation audit product 50 / date 40 / amount 45 "
          "(raw-file scope, duplicates included)",
          audit["product"]["rows_non_canonical"] == 50
          and audit["sale_date (not ISO)"]["rows_non_canonical"] == 40
          and audit["line_amount_pkr (as text)"]["rows_non_canonical"]
          == 45)
    con.close()

    # ================= 6. Summary JSON =================
    check("summary: rows 835 -> 790, 35 dup, 10 quarantined",
          summary["counts"]["rows_in"] == 835
          and summary["counts"]["rows_clean"] == 790
          and summary["counts"]["duplicates_removed"] == 35
          and summary["counts"]["rows_quarantined"] == 10)
    check("summary: DQ overall 97.17 -> 99.97",
          close(summary["data_quality_overall"]["before_pct"], 97.17)
          and close(summary["data_quality_overall"]["after_pct"], 99.97))
    check("summary: worst month Jan 5.79, best Mar 1.52",
          summary["monthly"][0]["revenue_removed_pct"] == 5.79
          and summary["monthly"][2]["revenue_removed_pct"] == 1.52)

    # ================= 7. LibreOffice recalc =================
    recalc_dir = ROOT / "outputs" / ".recalc"
    if recalc_dir.exists():
        shutil.rmtree(recalc_dir)
    recalc_dir.mkdir()
    if shutil.which("soffice") is None:
        check("libreoffice recalc ran", False, "soffice not on PATH")
        print(f"\n{CHECKS - len(FAILURES)}/{CHECKS} checks passed")
        sys.exit(1)
    r = subprocess.run(["soffice", "--headless", "--calc", "--convert-to",
                        "xlsx", "--outdir", str(recalc_dir), str(XLSX)],
                       capture_output=True, text=True, timeout=180)
    check("libreoffice recalc ran", r.returncode == 0,
          r.stderr.strip()[:200])
    if r.returncode != 0 or not (recalc_dir / XLSX.name).exists():
        print(f"\n{CHECKS - len(FAILURES)}/{CHECKS} checks passed")
        sys.exit(1)
    wb2 = load_workbook(recalc_dir / XLSX.name, data_only=True)
    errors = []
    for ws in wb2.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("#"):
                    errors.append(f"{ws.title}!{cell.coordinate}="
                                  f"{cell.value}")
    check("recalc: zero error values in the workbook", not errors,
          "; ".join(errors[:5]))
    cov = wb2["Summary"]
    expected_kpis = {
        "C7": 835, "C8": 790, "C9": 10, "C10": 35,
        "C11": 8157367, "C12": 7896159, "C13": 261208,
        "C14": 0.9717, "C15": 0.9997,
        "C16": 0.0152, "C17": 0.0579,
    }
    for cell, val in expected_kpis.items():
        got = cov[cell].value
        check(f"recalc: Summary {cell} = {val}",
              close(got, val, tol=0.0005), f"got {got}")
    check("recalc: Summary C18 average removed ~3.05%",
          close(cov["C18"].value, 0.0305, tol=0.001),
          f"got {cov['C18'].value}")
    bva = wb2["Before vs After"]
    check("recalc: Before vs After B8 rows before = 835",
          bva["B8"].value == 835, f"got {bva['B8'].value}")
    check("recalc: Before vs After C8 rows after = 790",
          bva["C8"].value == 790)
    check("recalc: Before vs After D8 rows removed = 45 (35 dup + 10 quar)",
          bva["D8"].value == 45, f"got {bva['D8'].value}")
    check("recalc: Before vs After G8 revenue removed = 261208",
          close(bva["G8"].value, 261208.0), f"got {bva['G8'].value}")
    check("recalc: Before vs After H8 removed % = 3.20%",
          close(bva["H8"].value, 0.032, tol=0.0005),
          f"got {bva['H8'].value}")
    reg = wb2["Defect Register"]
    check("recalc: Defect Register has 323 defect rows + total",
          reg.max_row == 326, f"max_row {reg.max_row}")
    total_row = reg.max_row
    check("recalc: Defect Register total impact = 261208",
          close(reg.cell(row=total_row, column=8).value, 261208.0),
          f"got {reg.cell(row=total_row, column=8).value}")
    quar = wb2["Quarantine"]
    check("recalc: Quarantine B13 = 10", quar["B13"].value == 10,
          f"got {quar['B13'].value}")
    # Data Dictionary cell refs (regression: Dec 2026 review — the
    # shipped sheet pointed worst/best at the DQ cells C14/C15 and
    # the average at C16; the KPIs live at C16/C17/C18).
    wdd = wb2["Data Dictionary"]
    dd_refs = {}
    for row in wdd.iter_rows(values_only=True):
        if row and row[0] and isinstance(row[0], str) \
                and row[0].startswith("KPI"):
            dd_refs[row[0]] = row[1]
    check("workbook: Data Dictionary worst/best -> Summary C16 / C17",
          dd_refs.get("KPI — worst / best month") == "Summary C16 / C17",
          str(dd_refs.get("KPI — worst / best month")))
    check("workbook: Data Dictionary average -> Summary C18",
          dd_refs.get("KPI — average removed %") == "Summary C18",
          str(dd_refs.get("KPI — average removed %")))
    # Quarantine month labels must be the parsed month of each row's
    # raw sale date (regression: the old code sliced the raw string,
    # which prints "02/01/2" for a DD/MM/YYYY date).
    month_names = {"01": "Jan", "02": "Feb", "03": "Mar", "04": "Apr",
                   "05": "May", "06": "Jun"}
    raw_by_id = {r["sale_id"]: r for r in raw}
    quar_ok, quar_bad = True, ""
    for r in range(3, 13):
        sid = quar.cell(row=r, column=1).value
        iso, _m, _f = parse_date(raw_by_id[sid]["sale_date"])
        want = f"{month_names[iso[5:7]]} {iso[:4]}"
        if quar.cell(row=r, column=2).value != want:
            quar_ok = False
            quar_bad = f"{sid}: got {quar.cell(row=r, column=2).value!r} want {want!r}"
            break
    check("workbook: Quarantine month labels are parsed months",
          quar_ok, quar_bad)
    shutil.rmtree(recalc_dir)

    # ================= 8. Report PDF =================
    if shutil.which("pdfinfo") is None or shutil.which("pdftotext") is None:
        check("pdf tools available (pdfinfo/pdftotext)", False,
              "poppler tools not on PATH")
        print(f"\n{CHECKS - len(FAILURES)}/{CHECKS} checks passed")
        sys.exit(1)
    r = subprocess.run(["pdfinfo", str(PDF)], capture_output=True,
                       text=True)
    pages = None
    for line in r.stdout.splitlines():
        if line.startswith("Pages:"):
            pages = int(line.split(":")[1].strip())
    check("pdf: 3 pages", pages == 3, f"got {pages}")
    check("pdf: non-empty", PDF.stat().st_size > 50000,
          f"{PDF.stat().st_size} B")
    r = subprocess.run(["pdftotext", str(PDF), "-"], capture_output=True,
                       text=True)
    text = r.stdout
    for needle in ["8,157,367", "7,896,159", "261,208", "323",
                   "97.17", "99.97", "Indus Traders", "5.79", "1.52",
                   "138,760"]:
        check(f"pdf text contains {needle}", needle in text)

    # ================= 9. Charts =================
    for chart in ["defect_breakdown.png", "dq_before_after.png",
                  "monthly_revenue_before_after.png"]:
        p = ROOT / "outputs" / chart
        check(f"chart {chart} exists and is non-empty",
              p.exists() and p.stat().st_size > 10000,
              f"{p.stat().st_size if p.exists() else 'missing'} B")

    # ================= 10. README + PACKAGE-NOTE agree ========
    readme = (ROOT / "README.md").read_text()
    note = (ROOT / "PACKAGE-NOTE.md").read_text()
    for needle in ["835", "790", "323", "8,157,367", "7,896,159",
                   "261,208", "97.17", "99.97", "Indus Traders"]:
        check(f"README contains {needle}", needle in readme)
    for needle in ["835", "790", "323", "8,157,367", "7,896,159",
                   "261,208", "97.17", "99.97", "$20", "$65", "$140"]:
        check(f"PACKAGE-NOTE contains {needle}", needle in note)

    # ================= 11. Round-2 regression locks =================
    check("regression: requirements pin numpy (build_charts imports it)",
          "numpy==" in req)
    check("regression: period computed from the months",
          summary["period"] == "Jan–Jun 2026", summary["period"])
    check("regression: summary blank emails = 15",
          summary["counts"].get("blank_emails") == 15)
    check("regression: summary returns total = -138,760",
          close(summary["counts"].get("returns_total_pkr", 0), -138760.0),
          str(summary["counts"].get("returns_total_pkr")))
    check("regression: no extra columns in the sample",
          summary["counts"].get("not_cleaned_columns") == [])
    check("regression: bridge closes incl. quarantined revenue",
          close(summary["revenue"]["revenue_before_pkr"]
                - summary["revenue"]["duplicate_revenue_pkr"]
                - summary["revenue"].get("quarantined_revenue_pkr", 0),
                summary["revenue"]["revenue_after_pkr"]))
    check("regression: next steps name this run's counts",
          "10 quarantined" in summary["next_steps"][0]
          and "15 blank emails" in summary["next_steps"][1],
          str(summary["next_steps"][:2]))
    for fname, lits in (
            ("src/build_charts.py",
             ('"Jan", "Feb"', "Jan–Jun 2026")),
            ("src/build_report.py",
             ("January–June 2026", "the 323 defects", "15 blank emails",
              "99.86% on purpose")),
            ("src/build_workbook.py",
             ("January–June 2026", "835 rows in", "average of the 6",
              "Every number below is a live formula", "H2:H7",
              "Worst: January")),
            ("src/clean.py",
             ('"period": "Jan–Jun 2026"', "Confirm the 10 quarantined",
              "Re-send the 15 blank"))):
        src_text = (ROOT / fname).read_text()
        for lit in lits:
            check(f"regression: {fname} has no typed {lit!r}",
                  lit not in src_text)
    clean_src = (ROOT / "src" / "clean.py").read_text()
    for cls in ("unknown_value", "bad_date", "amount_mismatch"):
        check(f"regression: clean.py quarantines {cls}",
              cls in clean_src)
    intake_text = (ROOT / "docs" / "intake_spec.md").read_text()
    check("regression: intake unknown-spelling rule matches clean.py",
          "quarantined, never" in intake_text)

    failed = [f for f in FAILURES]
    print(f"\n{CHECKS - len(failed)}/{CHECKS} checks passed, "
          f"{len(failed)} failed")
    if failed:
        for f in failed:
            print(f"  FAILED: {f}")
        sys.exit(1)
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
