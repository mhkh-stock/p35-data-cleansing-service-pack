-- P35 — 01_duplicate_candidates.sql: which rows look like the same
-- sale twice. Two nets, because duplicates arrive in two shapes:
--   exact — the whole row copied verbatim (same sale_id, every
--           field identical). Found by grouping on all 14 columns.
--   fuzzy — the same sale re-typed: same order, same canonical
--           product, same qty / price / amount, same customer, but
--           different casing, spacing, date format or sale_id.
--           Found by grouping on the PARSED key in messy_sales.
-- The exact groups are a subset of the fuzzy groups (an exact copy
-- matches on the parsed key too), so the fuzzy table has 35 groups
-- for this file: 25 exact + 10 fuzzy-only. src/clean.py applies the
-- same two nets in Python and removes the later occurrence in each
-- group. Run: sqlite3 data/processed/indus.db < sql/01_duplicate_candidates.sql
-- (or via src/load_data.py).

DROP TABLE IF EXISTS duplicate_candidates_exact;
DROP TABLE IF EXISTS duplicate_candidates_fuzzy;

CREATE TABLE duplicate_candidates_exact AS
SELECT
    sale_id,
    COUNT(*) AS occurrences,
    MIN(row_no) AS first_row_no,
    MAX(row_no) AS last_row_no,
    line_amount_pkr AS amount_as_stored
FROM staging_messy
GROUP BY sale_id, sale_date, order_id, customer_id, customer_name,
         phone, email, channel, product, category, city, qty,
         unit_price_pkr, line_amount_pkr
HAVING COUNT(*) > 1
ORDER BY sale_id;

CREATE TABLE duplicate_candidates_fuzzy AS
SELECT
    order_id,
    product_canonical,
    qty_parsed,
    unit_price_parsed,
    amount_parsed,
    customer_id,
    COUNT(*) AS occurrences,
    GROUP_CONCAT(sale_id, ', ') AS sale_ids,
    MIN(row_no) AS first_row_no,
    MAX(row_no) AS last_row_no
FROM messy_sales
WHERE qty_parsed IS NOT NULL AND amount_parsed IS NOT NULL
GROUP BY order_id, product_canonical, qty_parsed, unit_price_parsed,
         amount_parsed, customer_id
HAVING COUNT(*) > 1
ORDER BY order_id, product_canonical;
