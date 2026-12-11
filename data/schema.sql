-- P35 — Data Cleansing Service Pack: schema (Indus Traders, Multan).
-- staging_messy holds the SAMPLE CSV verbatim (all text, as received).
-- messy_sales is the parsed view: every value parsed to its type,
-- with the canonical form alongside the raw form and a flag per
-- format rule — parsing only, NO cleaning and NO dedupe here.
-- clean_sales / quarantine / cleaning_decisions are built by
-- src/clean.py, which applies the standardisation dictionary and
-- the dedupe rules. The sql/ audit tables are built by the sql/
-- files (01–03 from src/load_data.py, 04 from src/clean.py).
-- The .db rebuilds from the scripts and is never committed.
-- Run: sqlite3 data/processed/indus.db < data/schema.sql
-- (or via src/load_data.py, which runs the schema + sql/01–03).

DROP TABLE IF EXISTS staging_messy;
DROP TABLE IF EXISTS extra_columns;
DROP TABLE IF EXISTS messy_sales;
DROP TABLE IF EXISTS std_dictionary;
DROP TABLE IF EXISTS clean_sales;
DROP TABLE IF EXISTS quarantine;
DROP TABLE IF EXISTS cleaning_decisions;
DROP TABLE IF EXISTS dq_scores;
DROP TABLE IF EXISTS duplicate_candidates_exact;
DROP TABLE IF EXISTS duplicate_candidates_fuzzy;
DROP TABLE IF EXISTS standardisation_audit;
DROP TABLE IF EXISTS completeness;
DROP TABLE IF EXISTS before_after_summary;

-- ---------- staging: the messy file, verbatim ----------
CREATE TABLE staging_messy (
    row_no          INTEGER PRIMARY KEY,   -- 1-based line in the file
    sale_id         TEXT,
    sale_date       TEXT,
    order_id        TEXT,
    customer_id     TEXT,
    customer_name   TEXT,
    phone           TEXT,
    email           TEXT,
    channel         TEXT,
    product         TEXT,
    category        TEXT,
    city            TEXT,
    qty             TEXT,
    unit_price_pkr  TEXT,
    line_amount_pkr TEXT
);

-- Extra client columns beyond the 14 known ones, carried through
-- untouched per the intake spec (listed as "not cleaned").
CREATE TABLE extra_columns (
    row_no      INTEGER NOT NULL,
    column_name TEXT NOT NULL,
    value       TEXT
);

-- ---------- the standardisation dictionary (machine-readable) ----------
CREATE TABLE std_dictionary (
    field           TEXT NOT NULL,         -- product / category / city
    raw_variant     TEXT NOT NULL,
    canonical_value TEXT NOT NULL,
    PRIMARY KEY (field, raw_variant)
);

-- ---------- parsed: raw + canonical side by side, flags, no cleaning ----
CREATE TABLE messy_sales (
    row_no              INTEGER PRIMARY KEY,
    sale_id             TEXT NOT NULL,
    sale_date_raw       TEXT NOT NULL,
    sale_date_iso       TEXT,              -- ISO date when parseable
    month               TEXT,              -- YYYY-MM
    date_format         TEXT NOT NULL,     -- iso / dmy / dmon / bad
    order_id            TEXT NOT NULL,
    customer_id         TEXT NOT NULL,
    customer_name_raw   TEXT NOT NULL,
    customer_name_clean TEXT NOT NULL,     -- stripped
    phone_raw           TEXT NOT NULL,
    phone_canonical     TEXT NOT NULL,     -- 03XX-XXXXXXX
    email_raw           TEXT NOT NULL,
    email_valid         INTEGER NOT NULL,  -- 1 = matches the email pattern
    channel             TEXT NOT NULL,
    product_raw         TEXT NOT NULL,
    product_canonical   TEXT NOT NULL,     -- via the dictionary
    category_raw        TEXT NOT NULL,
    category_canonical  TEXT NOT NULL,
    city_raw            TEXT NOT NULL,
    city_canonical      TEXT NOT NULL,
    qty_raw             TEXT NOT NULL,
    qty_parsed          INTEGER,           -- NULL when blank/unparseable
    unit_price_raw      TEXT NOT NULL,
    unit_price_parsed   REAL,              -- NULL when blank/unparseable
    amount_raw          TEXT NOT NULL,
    amount_parsed       REAL               -- NULL when blank/unparseable
);

-- ---------- clean: the file the client receives ----------
CREATE TABLE clean_sales (
    sale_id         TEXT PRIMARY KEY,
    sale_date       TEXT NOT NULL,         -- ISO YYYY-MM-DD
    month           TEXT NOT NULL,         -- YYYY-MM
    order_id        TEXT NOT NULL,
    customer_id     TEXT NOT NULL,
    customer_name   TEXT NOT NULL,
    phone           TEXT NOT NULL,         -- 03XX-XXXXXXX
    email           TEXT,                  -- blank when unrecoverable
    channel         TEXT NOT NULL,
    product         TEXT NOT NULL,         -- canonical
    category        TEXT NOT NULL,         -- canonical
    city            TEXT NOT NULL,         -- canonical
    qty             INTEGER NOT NULL,      -- negative = return
    unit_price_pkr  REAL NOT NULL,
    line_amount_pkr REAL NOT NULL,
    return_flag     INTEGER NOT NULL,      -- 1 = negative qty (a return)
    email_flag      TEXT NOT NULL          -- ok / invalid_blanked
);

-- ---------- quarantine: rows that must never be invented ----------
CREATE TABLE quarantine (
    sale_id         TEXT,
    row_no          INTEGER PRIMARY KEY,
    reason          TEXT NOT NULL,
    sale_date_raw   TEXT,
    order_id        TEXT,
    customer_id     TEXT,
    customer_name   TEXT,
    product_raw     TEXT,
    category_raw    TEXT,
    city_raw        TEXT,
    qty_raw         TEXT,
    unit_price_raw  TEXT,
    amount_raw      TEXT
);

-- ---------- decisions: one row per defect found and what happened -----
CREATE TABLE cleaning_decisions (
    decision_id     INTEGER PRIMARY KEY,
    sale_id         TEXT NOT NULL,
    month           TEXT NOT NULL,
    defect_type     TEXT NOT NULL,
    field_name      TEXT NOT NULL,
    raw_value       TEXT NOT NULL,
    clean_value     TEXT NOT NULL,
    action          TEXT NOT NULL,
    revenue_impact_pkr REAL NOT NULL       -- money removed with the row
);

-- ---------- data-quality scores, before vs after ----------
CREATE TABLE dq_scores (
    dimension       TEXT PRIMARY KEY,      -- completeness / validity /
                                           -- consistency / uniqueness / overall
    before_pct      REAL NOT NULL,
    after_pct       REAL NOT NULL,
    definition      TEXT NOT NULL
);

-- duplicate_candidates_exact, duplicate_candidates_fuzzy,
-- standardisation_audit and completeness are built by
-- sql/01_duplicate_candidates.sql … sql/03_completeness.sql.
-- before_after_summary is built by sql/04_before_after_summary.sql
-- (run from src/clean.py, after clean_sales exists).
