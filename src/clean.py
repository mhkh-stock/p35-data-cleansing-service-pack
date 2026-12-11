"""P35 — clean the messy file by the documented rules and write
everything the client receives.

Order of operations (the order matters — each step sees only what
the previous step left):
  1. EXACT dedupe — rows identical in all 14 columns: keep the
     first occurrence, remove the rest (25).
  2. FUZZY dedupe — same order + canonical product + qty + price +
     amount + customer, but different casing/spacing/date format/
     sale_id: keep the first, remove the rest (10).
  3. QUARANTINE — surviving rows that cannot be cleaned honestly:
     blank/unparseable qty, price or amount, an unparseable date, a
     product/category/city spelling the dictionary does not know, a
     blank required field, or an amount that is not qty x price.
     Moved to the quarantine table, never invented, never guessed.
  4. STANDARDISE the survivors — dictionary for product /
     category / city, strip whitespace, ISO dates, plain numbers
     for qty/amount, canonical phones, invalid emails blanked
     (never invented). Negative qty is kept as a return with
     return_flag = 1, never deleted.
  5. SCORE data quality before vs after, on four dimensions with
     definitions stored in dq_scores (see the docstrings below).
  6. Run sql/04_before_after_summary.sql and write the outputs:
     cleaned_sales_SAMPLE.csv, defects.csv,
     cleaning_decisions.csv, before_after_summary.json.

Every decision is logged in cleaning_decisions (one row per
defect, named by sale_id) — the register the checks verify
against the planted list in data_manifest.json, exactly.
Usage:  python3 src/clean.py
"""
import calendar
import csv
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "processed" / "indus.db"
OUT = ROOT / "outputs"

FIELDS = ["sale_id", "sale_date", "order_id", "customer_id",
          "customer_name", "phone", "email", "channel", "product",
          "category", "city", "qty", "unit_price_pkr", "line_amount_pkr"]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
INT_RE = re.compile(r"^-?\d+$")
NUM_RE = re.compile(r"^-?[\d.]+$")
PHONE_RE = re.compile(r"^03\d\d-\d{7}$")

# Data-quality dimensions, with the exact rule each one measures.
DQ_DEFS = {
    "completeness": "1 - (blank fields / all fields). A blank is "
                    "missing data, not a wrong value.",
    "validity": "1 - (non-blank values failing their strict format / "
                "non-blank values checked). Checked: qty a plain "
                "integer, amount a plain number, email matching the "
                "pattern, phone 03XX-XXXXXXX, date parseable.",
    "consistency": "1 - (values differing from their canonical form / "
                   "values checked). Checked: product, category, city "
                   "against the dictionary; customer_name stripped.",
    "uniqueness": "1 - (duplicate rows / all rows). A row is a "
                  "duplicate when it is an exact copy or the same "
                  "sale re-typed (fuzzy match).",
}


def period_label(months):
    months = sorted(m for m in months if m)
    if not months:
        return "no dated rows"
    first, last = months[0], months[-1]
    if first == last:
        return f"{calendar.month_abbr[int(first[5:])]} {first[:4]}"
    if first[:4] == last[:4]:
        return (f"{calendar.month_abbr[int(first[5:])]}–"
                f"{calendar.month_abbr[int(last[5:])]} {first[:4]}")
    return (f"{calendar.month_abbr[int(first[5:])]} {first[:4]} – "
            f"{calendar.month_abbr[int(last[5:])]} {last[:4]}")


def main():
    if not DB.exists():
        print(f"FAIL: {DB} not found — run src/load_data.py first")
        return 1
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    staging = [dict(r) for r in conn.execute(
        "SELECT * FROM staging_messy ORDER BY row_no")]
    messy = {r["row_no"]: dict(r) for r in conn.execute(
        "SELECT * FROM messy_sales")}
    known = {(r[0], r[1]) for r in conn.execute(
        "SELECT field, raw_variant FROM std_dictionary")}
    extra_cols = [r[0] for r in conn.execute(
        "SELECT DISTINCT column_name FROM extra_columns "
        "ORDER BY column_name")]
    extra_vals = {(r[0], r[1]): r[2] for r in conn.execute(
        "SELECT row_no, column_name, value FROM extra_columns")}
    conn.execute("DELETE FROM clean_sales")
    conn.execute("DELETE FROM quarantine")
    conn.execute("DELETE FROM cleaning_decisions")
    conn.execute("DELETE FROM dq_scores")

    decisions = []

    def decide(sale_id, month, dtype, field, raw, clean, action, impact=0.0):
        decisions.append({
            "sale_id": sale_id, "month": month, "defect_type": dtype,
            "field_name": field, "raw_value": str(raw),
            "clean_value": str(clean), "action": action,
            "revenue_impact_pkr": round(impact, 2)})

    # ---- 1. exact dedupe (whole-row identical) ----
    groups = defaultdict(list)
    for r in staging:
        key = tuple(r[c] for c in FIELDS)
        groups[key].append(r)
    removed = set()
    for key, rows in groups.items():
        if len(rows) > 1:
            for dup in rows[1:]:
                removed.add(dup["row_no"])
                m = messy[dup["row_no"]]
                decide(dup["sale_id"], m["month"] or "", "exact_duplicate",
                       "(whole row)", "identical copy of the same sale_id",
                       "removed — first occurrence kept",
                       "removed — first occurrence kept",
                       m["amount_parsed"] or 0.0)

    # ---- 2. fuzzy dedupe (same sale, re-typed) ----
    survivors = [r for r in staging if r["row_no"] not in removed]
    fgroups = defaultdict(list)
    for r in survivors:
        m = messy[r["row_no"]]
        if m["qty_parsed"] is None or m["amount_parsed"] is None:
            continue
        fgroups[(m["order_id"], m["product_canonical"], m["qty_parsed"],
                 m["unit_price_parsed"], m["amount_parsed"],
                 m["customer_id"])].append(r)
    for key, rows in fgroups.items():
        if len(rows) > 1:
            for dup in rows[1:]:
                removed.add(dup["row_no"])
                m = messy[dup["row_no"]]
                orig = rows[0]["sale_id"]
                decide(dup["sale_id"], m["month"] or "", "fuzzy_duplicate",
                       "(whole row)",
                       f"same sale as {orig} (order {m['order_id']}), "
                       f"different casing/spacing",
                       "removed — first occurrence kept",
                       "removed — first occurrence kept",
                       m["amount_parsed"] or 0.0)

    survivors = [r for r in staging if r["row_no"] not in removed]

    # ---- 3. quarantine (cannot clean honestly: never invented) ----
    clean_rows = []
    quarantined = []
    for r in survivors:
        m = messy[r["row_no"]]
        reasons = []   # (defect_type, field, raw, reason_text)
        if m["qty_parsed"] is None or m["amount_parsed"] is None \
                or m["unit_price_parsed"] is None:
            bad = []
            for col, parsed in (("qty", m["qty_parsed"]),
                                ("unit_price_pkr", m["unit_price_parsed"]),
                                ("line_amount_pkr", m["amount_parsed"])):
                if parsed is None:
                    bad.append(f"{col} "
                               f"{'blank' if (r[col] or '').strip() == '' else 'unparseable: ' + repr(r[col])}")
            reasons.append(("missing_qty_price", "qty / unit_price_pkr / "
                            "line_amount_pkr", "; ".join(bad),
                            "missing or unparseable " + "; ".join(bad)))
        if m["date_format"] == "bad":
            reasons.append(("bad_date", "sale_date", m["sale_date_raw"],
                            f"date {m['sale_date_raw']!r} is in no "
                            f"accepted form"))
        for field, raw in (("product", m["product_raw"]),
                           ("category", m["category_raw"]),
                           ("city", m["city_raw"])):
            if raw.strip() and (field, raw) not in known:
                reasons.append(("unknown_value", field, raw,
                                f"{field} {raw!r} is not in the "
                                f"dictionary"))
        for col in ("sale_id", "order_id", "customer_id", "product",
                    "category"):
            if (r[col] or "").strip() == "":
                reasons.append(("missing_required", col, "(blank)",
                                f"required field {col} is blank"))
        if r["sale_id"] in {x["sale_id"] for x in clean_rows}:
            reasons.append(("duplicate_sale_id", "sale_id", r["sale_id"],
                            f"sale_id {r['sale_id']!r} already kept from "
                            f"an earlier row"))
        if (m["qty_parsed"] is not None
                and m["unit_price_parsed"] is not None
                and m["amount_parsed"] is not None
                and abs(m["amount_parsed"]
                        - m["qty_parsed"] * m["unit_price_parsed"]) > 0.01):
            reasons.append(("amount_mismatch", "line_amount_pkr",
                            m["amount_raw"],
                            f"amount {m['amount_parsed']} != qty x "
                            f"price ({m['qty_parsed']} x "
                            f"{m['unit_price_parsed']})"))
        if reasons:
            quarantined.append(r)
            conn.execute(
                """INSERT INTO quarantine
                   (sale_id, row_no, reason, sale_date_raw, order_id,
                    customer_id, customer_name, product_raw,
                    category_raw, city_raw, qty_raw, unit_price_raw,
                    amount_raw)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (r["sale_id"], r["row_no"],
                 "; ".join(t[3] for t in reasons) + " — never invented",
                 r["sale_date"], r["order_id"], r["customer_id"],
                 r["customer_name"], r["product"], r["category"],
                 r["city"], r["qty"], r["unit_price_pkr"],
                 r["line_amount_pkr"]))
            for dtype, field, raw, _text in reasons:
                decide(r["sale_id"], m["month"] or "", dtype, field,
                       raw, "quarantined — never invented",
                       "quarantined — never invented")
            continue
        clean_rows.append(r)

    # ---- 4. standardise the survivors ----
    for r in clean_rows:
        m = messy[r["row_no"]]
        if m["product_raw"] != m["product_canonical"]:
            decide(r["sale_id"], m["month"], "product_variant", "product",
                   m["product_raw"], m["product_canonical"],
                   "rewritten to the canonical product name")
        if m["category_raw"] != m["category_canonical"]:
            decide(r["sale_id"], m["month"], "category_variant", "category",
                   m["category_raw"], m["category_canonical"],
                   "rewritten to the canonical category")
        if m["city_raw"] != m["city_canonical"]:
            decide(r["sale_id"], m["month"], "city_variant", "city",
                   m["city_raw"], m["city_canonical"],
                   "rewritten to the canonical city")
        if m["date_format"] != "iso":
            decide(r["sale_id"], m["month"], "date_format", "sale_date",
                   m["sale_date_raw"], m["sale_date_iso"],
                   "re-stored as ISO YYYY-MM-DD")
        if ("Rs." in (m["amount_raw"] or "")
                or "," in (m["amount_raw"] or "")):
            decide(r["sale_id"], m["month"], "amount_as_text",
                   "line_amount_pkr", m["amount_raw"], m["amount_parsed"],
                   "parsed to a plain number (value unchanged)")
        if not INT_RE.match((m["qty_raw"] or "").strip()):
            decide(r["sale_id"], m["month"], "qty_as_text", "qty",
                   m["qty_raw"], m["qty_parsed"],
                   "parsed to a plain integer (value unchanged)")
        if m["phone_raw"] != m["phone_canonical"]:
            decide(r["sale_id"], m["month"], "phone_format", "phone",
                   m["phone_raw"], m["phone_canonical"],
                   "reformatted to 03XX-XXXXXXX")
        if not m["email_valid"]:
            decide(r["sale_id"], m["month"], "email_invalid", "email",
                   m["email_raw"] if m["email_raw"] != "" else "(blank)",
                   "(blank)",
                   "blanked — an email is never invented")
        if m["customer_name_raw"] != m["customer_name_clean"]:
            decide(r["sale_id"], m["month"], "whitespace", "customer_name",
                   repr(m["customer_name_raw"]), m["customer_name_clean"],
                   "leading/trailing spaces stripped")
        if m["qty_parsed"] < 0:
            decide(r["sale_id"], m["month"], "negative_qty_return", "qty",
                   m["qty_raw"], m["qty_parsed"],
                   "kept as a return, flagged return_flag=1")
        email_flag = ("ok" if m["email_valid"] else "invalid_blanked")
        conn.execute(
            """INSERT INTO clean_sales
               (sale_id, sale_date, month, order_id, customer_id,
                customer_name, phone, email, channel, product, category,
                city, qty, unit_price_pkr, line_amount_pkr, return_flag,
                email_flag)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (r["sale_id"], m["sale_date_iso"], m["month"], r["order_id"],
             r["customer_id"], m["customer_name_clean"],
             m["phone_canonical"],
             m["email_raw"] if m["email_valid"] else "",
             r["channel"], m["product_canonical"],
             m["category_canonical"], m["city_canonical"],
             m["qty_parsed"], m["unit_price_parsed"],
             m["amount_parsed"], 1 if m["qty_parsed"] < 0 else 0,
             email_flag))

    decisions.sort(key=lambda d: (d["month"], d["defect_type"],
                                  d["sale_id"]))
    for i, d in enumerate(decisions, start=1):
        conn.execute(
            """INSERT INTO cleaning_decisions
               (decision_id, sale_id, month, defect_type, field_name,
                raw_value, clean_value, action, revenue_impact_pkr)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (i, d["sale_id"], d["month"], d["defect_type"],
             d["field_name"], d["raw_value"], d["clean_value"],
             d["action"], d["revenue_impact_pkr"]))

    # ---- 5. data-quality scores, before vs after ----
    def pct(part, whole):
        return round(100.0 * part / whole, 2) if whole else 100.0

    # completeness
    blanks_before = sum(1 for r in staging for c in FIELDS
                        if (r[c] or "").strip() == "")
    total_before = len(staging) * len(FIELDS)
    clean_db = [dict(x) for x in conn.execute("SELECT * FROM clean_sales")]
    clean_field_map = {"sale_id": "sale_id", "sale_date": "sale_date",
                       "order_id": "order_id",
                       "customer_id": "customer_id",
                       "customer_name": "customer_name", "phone": "phone",
                       "email": "email", "channel": "channel",
                       "product": "product", "category": "category",
                       "city": "city", "qty": "qty",
                       "unit_price_pkr": "unit_price_pkr",
                       "line_amount_pkr": "line_amount_pkr"}
    blanks_after = sum(
        1 for r in clean_db for c in FIELDS
        if r[clean_field_map[c]] is None
        or str(r[clean_field_map[c]]).strip() == "")
    total_after = len(clean_db) * len(FIELDS)
    comp_before = pct(total_before - blanks_before, total_before)
    comp_after = pct(total_after - blanks_after, total_after)

    # validity (strict format, non-blank values only)
    def validity_failures(rows, getter):
        fails, checked = 0, 0
        for r in rows:
            for col, ok in getter(r):
                if col is None or str(col).strip() == "":
                    continue
                checked += 1
                if not ok:
                    fails += 1
        return fails, checked

    def messy_checks(m):
        return [
            (m["qty_raw"], bool(INT_RE.match((m["qty_raw"] or "").strip()))),
            (m["amount_raw"],
             bool(NUM_RE.match((m["amount_raw"] or "").strip()))),
            (m["email_raw"],
             True if (m["email_raw"] or "").strip() == ""
             else bool(EMAIL_RE.match((m["email_raw"] or "").strip()))),
            (m["phone_raw"],
             bool(PHONE_RE.match((m["phone_raw"] or "").strip()))),
            (m["sale_date_raw"], m["date_format"] != "bad"),
        ]

    fails_b, checked_b = validity_failures(
        messy.values(), lambda m: messy_checks(m))
    val_before = pct(checked_b - fails_b, checked_b)

    def clean_checks(r):
        return [
            (str(r["qty"]), bool(INT_RE.match(str(r["qty"])))),
            (str(r["line_amount_pkr"]),
             bool(NUM_RE.match(str(r["line_amount_pkr"])))),
            (r["email"], True if (r["email"] or "") == ""
             else bool(EMAIL_RE.match(r["email"]))),
            (r["phone"], bool(PHONE_RE.match(r["phone"] or ""))),
            (r["sale_date"], bool(r["sale_date"])),
        ]

    fails_a, checked_a = validity_failures(
        clean_db, lambda r: clean_checks(r))
    val_after = pct(checked_a - fails_a, checked_a)

    # consistency (canonical form)
    cons_fail_b = sum(
        1 for m in messy.values()
        for raw, canon in ((m["product_raw"], m["product_canonical"]),
                           (m["category_raw"], m["category_canonical"]),
                           (m["city_raw"], m["city_canonical"]),
                           (m["customer_name_raw"],
                            m["customer_name_clean"]))
        if raw != canon)
    cons_before = pct(len(messy) * 4 - cons_fail_b, len(messy) * 4)
    canonical_values = {(r[0], r[1]) for r in conn.execute(
        "SELECT field, canonical_value FROM std_dictionary")}
    cons_fail_a = sum(
        1 for r in clean_db
        for field in ("product", "category", "city")
        if r[field].strip() and (field, r[field]) not in canonical_values)
    cons_fail_a += sum(1 for r in clean_db
                       if r["customer_name"] != r["customer_name"].strip())
    cons_after = pct(len(clean_db) * 4 - cons_fail_a, len(clean_db) * 4)

    # uniqueness
    n_dup = sum(1 for d in decisions
                if d["defect_type"] in ("exact_duplicate",
                                        "fuzzy_duplicate"))
    uniq_before = pct(len(staging) - n_dup, len(staging))
    seen_ids = Counter(r["sale_id"] for r in clean_db)
    dup_after = sum(c - 1 for c in seen_ids.values() if c > 1)
    uniq_after = pct(len(clean_db) - dup_after, len(clean_db))

    dq = {
        "completeness": (comp_before, comp_after),
        "validity": (val_before, val_after),
        "consistency": (cons_before, cons_after),
        "uniqueness": (uniq_before, uniq_after),
    }
    overall_before = round(sum(v[0] for v in dq.values()) / 4, 2)
    overall_after = round(sum(v[1] for v in dq.values()) / 4, 2)
    for dim, (b, a) in dq.items():
        conn.execute(
            "INSERT INTO dq_scores (dimension, before_pct, after_pct, "
            "definition) VALUES (?, ?, ?, ?)",
            (dim, b, a, DQ_DEFS[dim]))
    conn.execute(
        "INSERT INTO dq_scores (dimension, before_pct, after_pct, "
        "definition) VALUES ('overall', ?, ?, ?)",
        (overall_before, overall_after,
         "Mean of completeness, validity, consistency, uniqueness."))

    # ---- 6. monthly before/after + outputs ----
    with open(ROOT / "sql" / "04_before_after_summary.sql") as f:
        conn.executescript(f.read())
    conn.commit()
    monthly = [dict(r) for r in conn.execute(
        "SELECT * FROM before_after_summary ORDER BY month")]
    by_class = Counter(d["defect_type"] for d in decisions)
    rev_before = round(sum(m["amount_parsed"] or 0.0
                           for m in messy.values()), 2)
    rev_after = round(sum(r["line_amount_pkr"] for r in clean_db), 2)
    dup_rev = round(sum(d["revenue_impact_pkr"] for d in decisions
                        if d["defect_type"] in ("exact_duplicate",
                                                "fuzzy_duplicate")), 2)
    n_returns = sum(1 for r in clean_db if r["return_flag"] == 1)
    returns_total = round(sum(r["line_amount_pkr"] for r in clean_db
                              if r["return_flag"] == 1), 2)
    quar_rev = round(sum(messy[r["row_no"]]["amount_parsed"] or 0.0
                         for r in quarantined), 2)
    blank_emails = sum(1 for r in clean_db if (r["email"] or "") == "")

    OUT.mkdir(parents=True, exist_ok=True)
    clean_fields = ["sale_id", "sale_date", "order_id", "customer_id",
                    "customer_name", "phone", "email", "channel",
                    "product", "category", "city", "qty",
                    "unit_price_pkr", "line_amount_pkr", "return_flag"]
    row_no_by_sale = {}
    for r in clean_rows:
        row_no_by_sale.setdefault(r["sale_id"], r["row_no"])
    with open(OUT / "cleaned_sales_SAMPLE.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=clean_fields + extra_cols)
        w.writeheader()
        for r in sorted(clean_db, key=lambda x: (x["sale_date"], x["sale_id"])):
            out_row = {c: r[c] for c in clean_fields}
            for c in extra_cols:
                out_row[c] = extra_vals.get(
                    (row_no_by_sale.get(r["sale_id"]), c), "")
            w.writerow(out_row)
    with open(OUT / "defects.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[
            "defect_type", "sale_id", "month", "field", "raw_value",
            "clean_value", "action", "revenue_impact_pkr"])
        w.writeheader()
        for d in decisions:
            w.writerow({
                "defect_type": d["defect_type"], "sale_id": d["sale_id"],
                "month": d["month"], "field": d["field_name"],
                "raw_value": d["raw_value"],
                "clean_value": d["clean_value"], "action": d["action"],
                "revenue_impact_pkr": d["revenue_impact_pkr"]})
    with open(OUT / "cleaning_decisions.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[
            "decision_id", "sale_id", "month", "defect_type", "field_name",
            "raw_value", "clean_value", "action", "revenue_impact_pkr"])
        w.writeheader()
        for i, d in enumerate(decisions, start=1):
            w.writerow({"decision_id": i, **d})

    summary = {
        "client": "Indus Traders, Multan (SAMPLE — fictional general store)",
        "period": period_label([m["month"] for m in monthly
                                if m["month"] != "TOTAL"]),
        "service": "P35 Data Cleansing Service Pack — the repeatable "
                   "service: send a messy file, get a clean one back.",
        "companion": "P2 cleaned a file once; P13 audited one. P35 is "
                     "the service pack the client reuses every month.",
        "counts": {
            "rows_in": len(staging),
            "rows_clean": len(clean_db),
            "rows_quarantined": len(quarantined),
            "blank_emails": blank_emails,
            "returns_total_pkr": returns_total,
            "not_cleaned_columns": extra_cols,
            "duplicates_removed": n_dup,
            "exact_duplicate": by_class.get("exact_duplicate", 0),
            "fuzzy_duplicate": by_class.get("fuzzy_duplicate", 0),
            "total_defects": len(decisions),
            "defects_by_class": dict(sorted(by_class.items())),
            "field_defect_rows": len({d["sale_id"] for d in decisions
                                      if d["defect_type"] not in
                                      ("exact_duplicate",
                                       "fuzzy_duplicate")}),
            "returns_kept": n_returns,
            "dictionary_rows": conn.execute(
                "SELECT COUNT(*) FROM std_dictionary").fetchone()[0],
        },
        "revenue": {
            "revenue_before_pkr": rev_before,
            "revenue_after_pkr": rev_after,
            "duplicate_revenue_pkr": dup_rev,
            "quarantined_revenue_pkr": quar_rev,
            "revenue_removed_pct": (round(100.0 * dup_rev / rev_before, 2)
                                    if rev_before else 0.0),
        },
        "data_quality": {
            dim: {"before_pct": b, "after_pct": a}
            for dim, (b, a) in dq.items()
        },
        "data_quality_overall": {
            "before_pct": overall_before, "after_pct": overall_after},
        "monthly": monthly,
        "next_steps": [
            f"Confirm the {len(quarantined)} quarantined rows against "
            f"the paper bills — send the missing or corrected values "
            f"and the pack re-cleans them.",
            f"Re-send the {blank_emails} blank emails (the pack never "
            f"invents one) so the next file is complete.",
            "Keep sending the monthly file in the same columns — the "
            "dictionary and the rules run unchanged next month.",
            "Re-run this pack on the next file and compare its "
            "before/after scores with this delivery.",
        ],
    }
    with open(OUT / "before_after_summary.json", "w") as f:
        json.dump(summary, f, indent=2)
    conn.close()

    print(f"rows in: {len(staging)} -> clean {len(clean_db)} "
          f"(+ {n_dup} duplicates removed, "
          f"{summary['counts']['rows_quarantined']} quarantined)")
    print(f"defects logged: {len(decisions)} "
          f"({dict(sorted(by_class.items()))})")
    print(f"revenue before PKR {rev_before:,.2f} | after "
          f"PKR {rev_after:,.2f} | duplicates PKR {dup_rev:,.2f}")
    print(f"DQ overall: {overall_before}% -> {overall_after}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
