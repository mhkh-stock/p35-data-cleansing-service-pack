"""P35 — load the messy SAMPLE file into SQLite and build the audit tables.

  data/raw/messy_sales_SAMPLE.csv -> staging_messy (verbatim)
  data/standardisation_dictionary.csv -> std_dictionary
  staging_messy -> messy_sales (parsed: raw + canonical side by side)
  sql/01_duplicate_candidates.sql -> duplicate_candidates_*
  sql/02_standardisation_audit.sql -> standardisation_audit
  sql/03_completeness.sql -> completeness

Parsing rules (parsing only — NO cleaning, NO dedupe here):
  * sale_date may be ISO (YYYY-MM-DD), DD/MM/YYYY or "12 Jan 2026".
    All three parse to the same ISO date; the format is flagged in
    date_format, never silently normalised away.
  * line_amount_pkr may be "Rs. 1,500", "1,500" or plain 1500 —
    all parse to the same number; the text form is flagged by
    sql/02, not hidden.
  * qty may be "2 pcs" or plain 2; negative qty parses as-is
    (a return, flagged later by src/clean.py, never deleted here).
  * phone is canonicalised to 03XX-XXXXXXX for comparison; the raw
    form stays in phone_raw.
  * email_valid is 1 only when the address matches the pattern;
    a blank email is missing (sql/03), not "valid".
  * product / category / city canonical forms come from the
    dictionary — a value in none of the lists keeps its raw form
    as canonical and is flagged by src/clean.py, never guessed.

The .db rebuilds from the scripts and is never committed.
Usage:  python3 src/load_data.py
"""
import csv
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "processed" / "indus.db"

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def run_sql_file(conn, path):
    with open(path) as f:
        conn.executescript(f.read())


def parse_date(text):
    """Return (iso_date_or_None, month_or_None, format_label)."""
    for fmt, label in (("%Y-%m-%d", "iso"), ("%d/%m/%Y", "dmy"),
                       ("%d %b %Y", "dmon")):
        try:
            d = datetime.strptime(text.strip(), fmt).date()
            return d.isoformat(), d.strftime("%Y-%m"), label
        except ValueError:
            continue
    return None, None, "bad"


def parse_amount(text):
    """'Rs. 1,500' / '1,500' / '1500' -> float; blank -> None."""
    t = (text or "").strip()
    if not t:
        return None
    try:
        return float(t.replace("Rs.", "").replace(",", "").strip())
    except ValueError:
        return None


def parse_qty(text):
    """'2 pcs' / '2' / '-2' -> int; blank -> None."""
    t = (text or "").strip()
    if not t:
        return None
    m = re.match(r"^(-?\d+)", t)
    return int(m.group(1)) if m else None


def canonical_phone(text):
    """Any of 03012345678 / +92 301 2345678 / 0301 2345678 /
    0301.2345678 -> 0301-2345678."""
    digits = re.sub(r"\D", "", text or "")
    if digits.startswith("92") and len(digits) == 12:
        digits = "0" + digits[2:]
    if len(digits) == 11 and digits.startswith("03"):
        return f"{digits[:4]}-{digits[4:]}"
    return (text or "").strip()


COLUMNS = ["sale_id", "sale_date", "order_id", "customer_id",
           "customer_name", "phone", "email", "channel", "product",
           "category", "city", "qty", "unit_price_pkr",
           "line_amount_pkr"]
REQUIRED = ["sale_id", "sale_date", "order_id", "customer_id",
            "product", "category", "qty", "unit_price_pkr",
            "line_amount_pkr"]


def main():
    messy_path = ROOT / "data" / "raw" / "messy_sales_SAMPLE.csv"
    dict_path = ROOT / "data" / "standardisation_dictionary.csv"
    for path, label in ((messy_path, "messy file"),
                        (dict_path, "dictionary")):
        if not path.exists():
            print(f"FAIL: {label} not found: {path}")
            return 1
    with open(messy_path, newline="") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames or []
        rows = list(reader)
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        print("FAIL: intake stopped — required column(s) missing: "
              + ", ".join(missing)
              + " (the pack never guesses a missing column)")
        return 1
    if not rows:
        print(f"FAIL: messy file has no data rows: {messy_path}")
        return 1
    # Optional columns may be absent (treated as blank); extra
    # columns are carried through untouched, per the intake spec.
    extra_cols = [c for c in header if c not in COLUMNS]
    for r in rows:
        for c in COLUMNS:
            if r.get(c) is None:
                r[c] = ""
    with open(dict_path, newline="") as f:
        dictionary = list(csv.DictReader(f))
    if not dictionary:
        print(f"FAIL: dictionary has no rows: {dict_path}")
        return 1
    DB.parent.mkdir(parents=True, exist_ok=True)
    tmp_db = DB.with_suffix(".db.tmp")
    if tmp_db.exists():
        tmp_db.unlink()
    conn = sqlite3.connect(tmp_db)
    try:
        run_sql_file(conn, ROOT / "data" / "schema.sql")
        placeholders = ", ".join("?" * (len(COLUMNS) + 1))
        conn.executemany(
            f"INSERT INTO staging_messy (row_no, {', '.join(COLUMNS)}) "
            f"VALUES ({placeholders})",
            [(i + 1, *[r[c] for c in COLUMNS])
             for i, r in enumerate(rows)],
        )
        conn.executemany(
            "INSERT INTO extra_columns (row_no, column_name, value) "
            "VALUES (?, ?, ?)",
            [(i + 1, c, r.get(c, ""))
             for i, r in enumerate(rows) for c in extra_cols],
        )
        conn.executemany(
            "INSERT INTO std_dictionary (field, raw_variant, "
            "canonical_value) VALUES (?, ?, ?)",
            [(d["field"], d["raw_variant"], d["canonical_value"])
             for d in dictionary],
        )
        lookup = {(d["field"], d["raw_variant"]): d["canonical_value"]
                  for d in dictionary}

        n_bad_date = 0
        for i, r in enumerate(rows, start=1):
            iso, month, fmt = parse_date(r["sale_date"])
            if fmt == "bad":
                n_bad_date += 1
            qty = parse_qty(r["qty"])
            price = parse_amount(r["unit_price_pkr"])
            amount = parse_amount(r["line_amount_pkr"])
            conn.execute(
                """INSERT INTO messy_sales
                   (row_no, sale_id, sale_date_raw, sale_date_iso, month,
                    date_format, order_id, customer_id,
                    customer_name_raw, customer_name_clean,
                    phone_raw, phone_canonical, email_raw, email_valid,
                    channel, product_raw, product_canonical,
                    category_raw, category_canonical,
                    city_raw, city_canonical,
                    qty_raw, qty_parsed, unit_price_raw, unit_price_parsed,
                    amount_raw, amount_parsed)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                           ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (i, r["sale_id"], r["sale_date"], iso, month, fmt,
                 r["order_id"], r["customer_id"],
                 r["customer_name"], r["customer_name"].strip(),
                 r["phone"], canonical_phone(r["phone"]),
                 r["email"], 1 if EMAIL_RE.match((r["email"] or "").strip())
                 else 0,
                 r["channel"],
                 r["product"], lookup.get(("product", r["product"]),
                                          r["product"]),
                 r["category"], lookup.get(("category", r["category"]),
                                           r["category"]),
                 r["city"], lookup.get(("city", r["city"]), r["city"]),
                 r["qty"], qty, r["unit_price_pkr"], price,
                 r["line_amount_pkr"], amount))

        for sql_file in ("01_duplicate_candidates.sql",
                         "02_standardisation_audit.sql",
                         "03_completeness.sql"):
            run_sql_file(conn, ROOT / "sql" / sql_file)
        conn.commit()
    except Exception as exc:
        conn.rollback()
        conn.close()
        tmp_db.unlink(missing_ok=True)
        print(f"FAIL: could not build {DB.name}: {exc}")
        return 1
    conn.close()
    tmp_db.replace(DB)

    print(f"loaded: {len(rows)} messy rows -> {DB.name}")
    print(f"dictionary: {len(dictionary)} rows; "
          f"unparseable dates: {n_bad_date}")
    if extra_cols:
        print("extra columns carried through untouched: "
              + ", ".join(extra_cols))
    return 0


if __name__ == "__main__":
    sys.exit(main())
