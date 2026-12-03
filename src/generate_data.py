"""P35 — generate the SAMPLE data for Indus Traders, a fictional
general store in Multan that sends its messy sales file to be cleaned.

P2 cleaned a file ONCE. P13 audited a file. P35 is the repeatable
SERVICE: the client sends a messy file, the pack cleans it by
documented rules and returns a clean file + a before/after report +
the reusable rules and dictionary. Same tools, different promise:
"Send us your messy file, get a clean one back."

  messy_sales_SAMPLE.csv — ONE messy file: ~800 sale lines,
                           Jan–Jun 2026, with PLANTED, documented
                           defects the cleaner must re-find
  data_manifest.json     — counts + the planted-defect list
  standardisation_dictionary.csv — every canonical value + variants

Planted defects (written into data_manifest.json; src/clean.py must
re-find exactly these, no more, no fewer — src/checks.py proves it).
Field-level defects are planted on DISJOINT rows of the 800 base
rows, and duplicates are copied from rows that carry no field
defect, so every planted defect is re-findable on its own:
  * exact_duplicate     — 25 rows appended as verbatim copies
  * fuzzy_duplicate     — 10 rows appended: same sale, different
                          casing/spacing in product/customer, date
                          in DD/MM/YYYY, amount as "Rs. 1,500" text
  * product_variant     — 40 product names in a non-canonical form
  * category_variant    — 30 category values in a non-canonical form
  * city_variant        — 25 city values in a non-canonical form
  * date_format         — 30 dates not in ISO (15 DD/MM/YYYY,
                          15 "12 Jan 2026")
  * amount_as_text      — 35 amounts as "Rs. 1,500" / "1,500" text
  * qty_as_text         — 30 quantities as "2 pcs" text
  * phone_format        — 35 phone numbers not in 03XX-XXXXXXX form
  * email_invalid       — 15 emails invalid or blank (5 blank, 10 bad)
  * whitespace          — 30 customer names with leading/trailing spaces
  * missing_qty_price   — 10 rows with qty AND amount blank
                          (quarantined, never invented)
  * negative_qty_return — 8 rows with negative qty (returns: kept
                          in the clean file and flagged, not deleted)

Seed 35, deterministic: re-running regenerates byte-identical files.
Usage:  python3 src/generate_data.py
"""
import csv
import json
import random
import re
from calendar import monthrange
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DOCS = ROOT / "docs"
SEED = 35

MONTH_LINES = {1: 134, 2: 132, 3: 134, 4: 132, 5: 134, 6: 134}  # 800

CHANNELS = ["Store", "Online", "WhatsApp"]
CHANNEL_WEIGHTS = {"Store": 0.52, "Online": 0.33, "WhatsApp": 0.15}

PRODUCTS = [
    # (product, category, base price PKR, qty range)
    ("Basmati Rice 5kg", "Groceries", 1500, (1, 3)),
    ("Atta 10kg", "Groceries", 1150, (1, 3)),
    ("Ghee 5kg", "Groceries", 3400, (1, 2)),
    ("Sugar 5kg", "Groceries", 640, (1, 4)),
    ("Tea 500g", "Groceries", 680, (1, 3)),
    ("Cooking Oil 5L", "Groceries", 2950, (1, 2)),
    ("Smartphone 5G", "Electronics", 52000, (1, 1)),
    ("LED TV 43in", "Electronics", 46000, (1, 1)),
    ("Microwave Oven", "Electronics", 24000, (1, 1)),
    ("Air Cooler", "Electronics", 18500, (1, 1)),
    ("Ceiling Fan", "Electronics", 9200, (1, 2)),
    ("Dinner Set 32pc", "Home & Kitchen", 12500, (1, 2)),
    ("Pressure Cooker", "Home & Kitchen", 6800, (1, 2)),
    ("Non-stick Cookware Set", "Home & Kitchen", 8900, (1, 2)),
    ("Sofa Cover Set", "Home & Kitchen", 4600, (1, 2)),
    ("Curtain Set", "Home & Kitchen", 5200, (1, 2)),
    ("Kurti 2pc", "Clothing", 3800, (1, 2)),
    ("Men Kurta", "Clothing", 3400, (1, 2)),
    ("Winter Shawl", "Clothing", 2600, (1, 2)),
    ("Kids Suit", "Clothing", 2100, (1, 2)),
    ("Formal Shirt", "Clothing", 2800, (1, 2)),
    ("Perfume 100ml", "Beauty & Care", 4200, (1, 2)),
    ("Face Cream", "Beauty & Care", 1800, (1, 3)),
    ("Shampoo 1L", "Beauty & Care", 1150, (1, 3)),
    ("Hair Oil", "Beauty & Care", 950, (1, 3)),
]

CITIES = ["Multan", "Lahore", "Faisalabad", "Rawalpindi", "Karachi"]
CITY_WEIGHTS = {"Multan": 0.45, "Lahore": 0.20, "Faisalabad": 0.15,
                "Rawalpindi": 0.10, "Karachi": 0.10}

FIRST_NAMES = ["Ahmed", "Ali", "Bilal", "Fatima", "Ayesha", "Hassan",
               "Usman", "Sara", "Zainab", "Omar", "Maryam", "Hamza",
               "Noor", "Danish", "Sana", "Faisal", "Hira", "Imran",
               "Khadija", "Talha", "Mahnoor", "Saad", "Rabia", "Arslan",
               "Mehwish", "Shahid", "Nadia", "Waqas", "Amna", "Rizwan"]
LAST_NAMES = ["Khan", "Malik", "Ahmed", "Ali", "Hussain", "Raza",
              "Sheikh", "Chaudhry", "Butt", "Qureshi", "Siddiqui",
              "Ansari", "Gill", "Warraich", "Awan", "Abbasi"]

# ---- planted defect counts (the contract the checks verify) ----
N_EXACT_DUP = 25
N_FUZZY_DUP = 10
N_PRODUCT_VARIANT = 40
N_CATEGORY_VARIANT = 30
N_CITY_VARIANT = 25
N_DATE_FORMAT = 30          # 15 DD/MM/YYYY + 15 "12 Jan 2026"
N_AMOUNT_TEXT = 35
N_QTY_TEXT = 30
N_PHONE_FORMAT = 35
N_EMAIL_INVALID = 15        # 5 blank + 10 malformed
N_WHITESPACE = 30
N_MISSING = 10
N_NEGATIVE_QTY = 8

FIELDS = ["sale_id", "sale_date", "order_id", "customer_id",
          "customer_name", "phone", "email", "channel", "product",
          "category", "city", "qty", "unit_price_pkr", "line_amount_pkr"]


def product_variants(name):
    """Non-canonical spellings of one product name (case/spacing/unit)."""
    out = {name.lower(), name.upper(),
           re.sub(r"\s+", "  ", name),
           name.replace("5kg", "5 KG").replace("10kg", "10 KG")
               .replace("500g", "500 G").replace("5L", "5 L")
               .replace("43in", "43 IN").replace("32pc", "32 PC")
               .replace("2pc", "2 PC").replace("1L", "1 L")
               .replace("100ml", "100 ML")}
    out.discard(name)
    return sorted(v for v in out if v != name)


def category_variants(cat):
    out = {cat.lower(), cat.upper(), cat + " ",
           cat.replace("&", "and")}
    out.discard(cat)
    return sorted(v for v in out if v != cat)


def city_variants(city):
    out = {city.lower(), city.upper(), city + " "}
    out.discard(city)
    return sorted(v for v in out if v != city)


def build_dictionary():
    """(field, raw_variant, canonical_value) rows for every variant
    the generator can plant, plus the canonical form itself."""
    rows = []
    for name, cat, _price, _q in PRODUCTS:
        rows.append(("product", name, name))
        for v in product_variants(name):
            rows.append(("product", v, name))
    for cat in sorted({c for _n, c, _p, _q in PRODUCTS}):
        rows.append(("category", cat, cat))
        for v in category_variants(cat):
            rows.append(("category", v, cat))
    for city in CITIES:
        rows.append(("city", city, city))
        for v in city_variants(city):
            rows.append(("city", v, city))
    return rows


def messy_amount(amount):
    """Render an amount as messy text: 'Rs. 1,500' or '1,500'."""
    s = f"{amount:,.2f}"
    if s.endswith(".00"):
        s = s[:-3]
    return s


def main():
    rng = random.Random(SEED)
    RAW.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)
    dictionary = build_dictionary()
    dict_lookup = {(f, v): c for f, v, c in dictionary}
    prod_variant_pool = {}
    for name, _cat, _p, _q in PRODUCTS:
        prod_variant_pool[name] = product_variants(name)
    cat_variant_pool = {c: category_variants(c)
                        for c in sorted({c for _n, c, _p, _q in PRODUCTS})}
    city_variant_pool = {c: city_variants(c) for c in CITIES}

    customers = []
    for i in range(1, 401):
        fn = rng.choice(FIRST_NAMES)
        ln = rng.choice(LAST_NAMES)
        customers.append({
            "customer_id": f"CUST-{i:03d}",
            "customer_name": f"{fn} {ln}",
            "phone": f"03{rng.randint(10, 99)}-{rng.randint(1000000, 9999999)}",
            "email": f"{fn.lower()}.{ln.lower()}{i}@gmail.com",
            "city": rng.choices(CITIES,
                                weights=[CITY_WEIGHTS[c] for c in CITIES])[0],
        })

    lines = []
    order_seq = 0
    for month in range(1, 7):
        days = monthrange(2026, month)[1]
        made = 0
        while made < MONTH_LINES[month]:
            n_lines = 1 if rng.random() < 0.45 else (2 if rng.random() < 0.75 else 3)
            n_lines = min(n_lines, MONTH_LINES[month] - made)
            order_seq += 1
            order_id = f"ORD-2026{month:02d}-{order_seq:04d}"
            cust = rng.choice(customers)
            channel = rng.choices(
                CHANNELS, weights=[CHANNEL_WEIGHTS[c] for c in CHANNELS])[0]
            prods = rng.sample(PRODUCTS, n_lines)  # distinct in one order
            for name, cat, price, (qlo, qhi) in prods:
                qty = rng.randint(qlo, qhi)
                unit_price = round(price * rng.uniform(0.92, 1.10))
                amount = round(qty * unit_price, 2)
                lines.append({
                    "sale_id": f"S-{len(lines) + 1:04d}",
                    "sale_date": date(2026, month, rng.randint(1, days)).isoformat(),
                    "order_id": order_id,
                    "customer_id": cust["customer_id"],
                    "customer_name": cust["customer_name"],
                    "phone": cust["phone"],
                    "email": cust["email"],
                    "channel": channel,
                    "product": name,
                    "category": cat,
                    "city": cust["city"],
                    "qty": qty,
                    "unit_price_pkr": unit_price,
                    "line_amount_pkr": amount,
                })
                made += 1
    lines.sort(key=lambda l: (l["sale_date"], l["sale_id"]))
    for i, ln in enumerate(lines):
        ln["sale_id"] = f"S-{i + 1:04d}"
    assert len(lines) == 800

    # ---- plant the field defects on DISJOINT rows ----
    idx = list(range(800))
    rng.shuffle(idx)
    pos = 0

    def take(n):
        nonlocal pos
        s = idx[pos:pos + n]
        pos += n
        return s

    missing_idx = take(N_MISSING)
    negative_idx = take(N_NEGATIVE_QTY)
    product_idx = take(N_PRODUCT_VARIANT)
    category_idx = take(N_CATEGORY_VARIANT)
    city_idx = take(N_CITY_VARIANT)
    date_idx = take(N_DATE_FORMAT)
    amount_idx = take(N_AMOUNT_TEXT)
    qty_idx = take(N_QTY_TEXT)
    phone_idx = take(N_PHONE_FORMAT)
    email_idx = take(N_EMAIL_INVALID)
    ws_idx = take(N_WHITESPACE)
    clean_pool = idx[pos:]  # rows with no field defect: dup sources

    defects = {"exact_duplicate": [], "fuzzy_duplicate": [],
               "product_variant": [], "category_variant": [],
               "city_variant": [], "date_format": [],
               "amount_as_text": [], "qty_as_text": [],
               "phone_format": [], "email_invalid": [],
               "whitespace": [], "missing_qty_price": [],
               "negative_qty_return": []}

    messy = [dict(ln) for ln in lines]

    for i in missing_idx:
        ln = lines[i]
        defects["missing_qty_price"].append({
            "sale_id": ln["sale_id"], "month": ln["sale_date"][:7],
            "field": "qty / line_amount_pkr",
            "raw_value": "qty blank; line_amount_pkr blank",
            "action": "quarantined — never invented"})
        messy[i]["qty"] = ""
        messy[i]["line_amount_pkr"] = ""

    for i in negative_idx:
        ln = lines[i]
        neg_qty = -rng.randint(1, 2)
        neg_amount = round(neg_qty * ln["unit_price_pkr"], 2)
        defects["negative_qty_return"].append({
            "sale_id": ln["sale_id"], "month": ln["sale_date"][:7],
            "field": "qty", "raw_value": f"qty {neg_qty}",
            "action": "kept as a return, flagged return_flag=1"})
        messy[i]["qty"] = neg_qty
        messy[i]["line_amount_pkr"] = neg_amount

    for i in product_idx:
        ln = lines[i]
        variant = rng.choice(prod_variant_pool[ln["product"]])
        assert dict_lookup[("product", variant)] == ln["product"]
        defects["product_variant"].append({
            "sale_id": ln["sale_id"], "month": ln["sale_date"][:7],
            "field": "product", "raw_value": variant,
            "canonical_value": ln["product"]})
        messy[i]["product"] = variant

    for i in category_idx:
        ln = lines[i]
        variant = rng.choice(cat_variant_pool[ln["category"]])
        assert dict_lookup[("category", variant)] == ln["category"]
        defects["category_variant"].append({
            "sale_id": ln["sale_id"], "month": ln["sale_date"][:7],
            "field": "category", "raw_value": variant,
            "canonical_value": ln["category"]})
        messy[i]["category"] = variant

    for i in city_idx:
        ln = lines[i]
        variant = rng.choice(city_variant_pool[ln["city"]])
        assert dict_lookup[("city", variant)] == ln["city"]
        defects["city_variant"].append({
            "sale_id": ln["sale_id"], "month": ln["sale_date"][:7],
            "field": "city", "raw_value": variant,
            "canonical_value": ln["city"]})
        messy[i]["city"] = variant

    for j, i in enumerate(date_idx):
        ln = lines[i]
        d = date.fromisoformat(ln["sale_date"])
        new_date = (d.strftime("%d/%m/%Y") if j % 2 == 0
                    else d.strftime("%d %b %Y"))
        defects["date_format"].append({
            "sale_id": ln["sale_id"], "month": ln["sale_date"][:7],
            "field": "sale_date", "raw_value": new_date,
            "canonical_value": ln["sale_date"],
            "format": "DD/MM/YYYY" if j % 2 == 0 else "D Mon YYYY"})
        messy[i]["sale_date"] = new_date

    for i in amount_idx:
        ln = lines[i]
        # Amounts under PKR 1,000 have no comma, so the comma-only
        # style would be invisible — those always get the "Rs." form.
        style = "rs" if ln["line_amount_pkr"] < 1000 else rng.choice(
            ["rs", "comma"])
        raw = ("Rs. " + messy_amount(ln["line_amount_pkr"]) if style == "rs"
               else messy_amount(ln["line_amount_pkr"]))
        defects["amount_as_text"].append({
            "sale_id": ln["sale_id"], "month": ln["sale_date"][:7],
            "field": "line_amount_pkr", "raw_value": raw,
            "canonical_value": ln["line_amount_pkr"]})
        messy[i]["line_amount_pkr"] = raw

    for i in qty_idx:
        ln = lines[i]
        raw = f"{ln['qty']} pcs"
        defects["qty_as_text"].append({
            "sale_id": ln["sale_id"], "month": ln["sale_date"][:7],
            "field": "qty", "raw_value": raw,
            "canonical_value": ln["qty"]})
        messy[i]["qty"] = raw

    for i in phone_idx:
        ln = lines[i]
        digits = ln["phone"].replace("-", "")
        style = rng.choice(["plain", "plus92", "spaces", "dots"])
        if style == "plain":
            raw = digits
        elif style == "plus92":
            raw = "+92 " + digits[1:4] + " " + digits[4:]
        elif style == "spaces":
            raw = digits[:4] + " " + digits[4:]
        else:
            raw = digits[:4] + "." + digits[4:]
        defects["phone_format"].append({
            "sale_id": ln["sale_id"], "month": ln["sale_date"][:7],
            "field": "phone", "raw_value": raw,
            "canonical_value": ln["phone"]})
        messy[i]["phone"] = raw

    bad_emails = ["ahmed@", "no-email", "ali.gmail.com", "sara@@mail.com",
                  "usman#mail.com", "fatima mail.com", "hassan@.com",
                  "@gmail.com", "ayesha@gmail", "bilal.khan@gmail,com"]
    for j, i in enumerate(email_idx):
        ln = lines[i]
        raw = "" if j < 5 else bad_emails[j - 5]
        defects["email_invalid"].append({
            "sale_id": ln["sale_id"], "month": ln["sale_date"][:7],
            "field": "email",
            "raw_value": raw if raw else "(blank)",
            "action": "blank in the clean file — an email is never invented"})
        messy[i]["email"] = raw

    for i in ws_idx:
        ln = lines[i]
        raw = rng.choice([" " + ln["customer_name"],
                          ln["customer_name"] + " ",
                          " " + ln["customer_name"] + " "])
        defects["whitespace"].append({
            "sale_id": ln["sale_id"], "month": ln["sale_date"][:7],
            "field": "customer_name", "raw_value": repr(raw),
            "canonical_value": ln["customer_name"]})
        messy[i]["customer_name"] = raw

    # ---- duplicates, copied from rows with no field defect ----
    dup_sources = rng.sample(clean_pool, N_EXACT_DUP + N_FUZZY_DUP)
    exact_sources = dup_sources[:N_EXACT_DUP]
    fuzzy_sources = dup_sources[N_EXACT_DUP:]
    for i in exact_sources:
        ln = lines[i]
        defects["exact_duplicate"].append({
            "sale_id": ln["sale_id"], "month": ln["sale_date"][:7],
            "field": "(whole row)",
            "raw_value": "identical copy of the same sale_id",
            "action": "removed — first occurrence kept"})
        messy.append(dict(messy[i]))
    for k, i in enumerate(fuzzy_sources):
        ln = lines[i]
        variant = rng.choice(prod_variant_pool[ln["product"]])
        d = date.fromisoformat(ln["sale_date"])
        new_id = f"S-{801 + k:04d}"
        row = dict(messy[i])
        row["sale_id"] = new_id
        row["sale_date"] = d.strftime("%d/%m/%Y")
        row["product"] = variant
        row["customer_name"] = ln["customer_name"].lower()
        row["line_amount_pkr"] = "Rs. " + messy_amount(ln["line_amount_pkr"])
        defects["fuzzy_duplicate"].append({
            "sale_id": new_id, "month": ln["sale_date"][:7],
            "field": "(whole row)",
            "raw_value": f"same sale as {ln['sale_id']} "
                         f"(order {ln['order_id']}), different casing/spacing",
            "action": "removed — first occurrence kept",
            "original_sale_id": ln["sale_id"]})
        messy.append(row)

    with open(RAW / "messy_sales_SAMPLE.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(messy)

    with open(ROOT / "data" / "standardisation_dictionary.csv", "w",
              newline="") as f:
        w = csv.writer(f)
        w.writerow(["field", "raw_variant", "canonical_value"])
        w.writerows(dictionary)

    # ---- totals (computed, never typed) ----
    def parse_amount(v):
        if v == "" or v is None:
            return None
        return float(str(v).replace("Rs.", "").replace(",", "").strip())

    rev_before = round(sum(a for a in (parse_amount(r["line_amount_pkr"])
                                       for r in messy) if a is not None), 2)
    clean_rev = round(sum(ln["line_amount_pkr"] for ln in lines
                          if ln["sale_id"] not in
                          {d["sale_id"] for d in defects["missing_qty_price"]}),
                      2)
    # clean revenue = base rows minus quarantined, with negative returns
    # applied (their line_amount_pkr in `lines` is still the positive
    # original, so recompute from the messy values of surviving rows)
    kept_ids = {ln["sale_id"] for ln in lines} - {
        d["sale_id"] for d in defects["missing_qty_price"]}
    rev_after = 0.0
    for j, row in enumerate(messy[:800]):
        if lines[j]["sale_id"] in kept_ids:
            a = parse_amount(row["line_amount_pkr"])
            if a is not None:
                rev_after += a
    rev_after = round(rev_after, 2)
    dup_rev = round(sum(parse_amount(r["line_amount_pkr"])
                        for r in messy[800:]), 2)

    manifest = {
        "seed": SEED,
        "scenario": "Indus Traders — fictional general store, Multan (SAMPLE)",
        "service": "P35 Data Cleansing Service Pack — the repeatable "
                   "service (P2 cleaned a file once, P13 audited one).",
        "planted_defects": defects,
        "counts": {
            "rows_in_file": len(messy),
            "base_sale_lines": len(lines),
            "exact_duplicate": len(defects["exact_duplicate"]),
            "fuzzy_duplicate": len(defects["fuzzy_duplicate"]),
            "duplicates_removed": len(defects["exact_duplicate"])
                                  + len(defects["fuzzy_duplicate"]),
            "product_variant": len(defects["product_variant"]),
            "category_variant": len(defects["category_variant"]),
            "city_variant": len(defects["city_variant"]),
            "date_format": len(defects["date_format"]),
            "amount_as_text": len(defects["amount_as_text"]),
            "qty_as_text": len(defects["qty_as_text"]),
            "phone_format": len(defects["phone_format"]),
            "email_invalid": len(defects["email_invalid"]),
            "whitespace": len(defects["whitespace"]),
            "missing_qty_price": len(defects["missing_qty_price"]),
            "negative_qty_return": len(defects["negative_qty_return"]),
            "total_defects": sum(len(v) for v in defects.values()),
            "rows_quarantined": len(defects["missing_qty_price"]),
            "rows_clean": len(lines) - len(defects["missing_qty_price"]),
            "field_defect_rows": (len(defects["product_variant"])
                                  + len(defects["category_variant"])
                                  + len(defects["city_variant"])
                                  + len(defects["date_format"])
                                  + len(defects["amount_as_text"])
                                  + len(defects["qty_as_text"])
                                  + len(defects["phone_format"])
                                  + len(defects["email_invalid"])
                                  + len(defects["whitespace"])
                                  + len(defects["missing_qty_price"])
                                  + len(defects["negative_qty_return"])),
        },
        "totals": {
            "revenue_before_pkr": rev_before,
            "revenue_after_pkr": rev_after,
            "duplicate_revenue_pkr": dup_rev,
            "revenue_bridge_check_pkr": round(rev_before - dup_rev, 2),
            "dictionary_rows": len(dictionary),
        },
    }
    with open(RAW / "data_manifest.json", "w") as f:
        json.dump(manifest, f, indent=2)

    # ---- docs/standardisation_dictionary.md (generated from the same data) ----
    doc_lines = [
        "# Standardisation dictionary — Indus Traders (SAMPLE)",
        "",
        "Every canonical value the cleaner maps to, and every messy",
        "spelling it accepts. The cleaner reads the machine-readable",
        "version, `data/standardisation_dictionary.csv` — this document",
        "is the human-readable copy of the same table, generated from",
        "the same source, so the two can never disagree.",
        "",
        "Rule: a value is canonical when it appears exactly as listed",
        "under **Canonical**. Anything else in the **Accepted variants**",
        "column is rewritten to the canonical value and logged in",
        "`outputs/cleaning_decisions.csv`. A value in none of the lists",
        "is quarantined, never guessed.",
        "",
    ]
    # "Categorys" / "Citys" is what naive title()+"s" gives — use the
    # real plurals, so the generated headings read "Categories" /
    # "Cities" ("Products" is the only regular one of the three).
    FIELD_PLURALS = {"product": "Products", "category": "Categories",
                     "city": "Cities"}
    for field in ("product", "category", "city"):
        doc_lines.append(f"## {FIELD_PLURALS[field]}")
        doc_lines.append("")
        doc_lines.append("| Canonical | Accepted variants |")
        doc_lines.append("|---|---|")
        canon = sorted({c for f, _v, c in dictionary if f == field})
        for c in canon:
            variants = sorted(v for f, v, cc in dictionary
                              if f == field and cc == c and v != c)
            doc_lines.append(f"| {c} | " + "; ".join(f"`{v}`" for v in variants)
                             + " |")
        doc_lines.append("")
    doc_lines.append("## What the dictionary does NOT do")
    doc_lines.append("")
    doc_lines.append("- It never invents a value: a missing email stays blank,")
    doc_lines.append("  a missing qty/price quarantines the row.")
    doc_lines.append("- It never merges two different products: variants are")
    doc_lines.append("  spellings of the same product, not near-matches.")
    doc_lines.append("- It never changes a number: amounts and quantities are")
    doc_lines.append("  parsed, not re-typed — `Rs. 1,500` becomes 1500,")
    doc_lines.append("  never a different figure.")
    doc_lines.append("")
    (DOCS / "standardisation_dictionary.md").write_text("\n".join(doc_lines))

    print(f"rows in file: {len(messy)} (800 base + "
          f"{N_EXACT_DUP} exact + {N_FUZZY_DUP} fuzzy duplicates)")
    print(f"total defects planted: {manifest['counts']['total_defects']}")
    print(f"revenue before PKR {rev_before:,.2f} | after PKR {rev_after:,.2f} "
          f"| duplicates PKR {dup_rev:,.2f}")
    print(f"dictionary rows: {len(dictionary)}")


if __name__ == "__main__":
    main()
