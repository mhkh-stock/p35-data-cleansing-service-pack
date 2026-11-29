-- P35 — 02_standardisation_audit.sql: how much of the file is
-- already in canonical form, per field. Counts the file AS RECEIVED
-- (all 835 rows, duplicates included), so the product/date/amount
-- rows below run 10 higher than the planted counts — the 10 fuzzy
-- duplicates carry a variant product, a DD/MM/YYYY date and an
-- "Rs. 1,500" amount each. The cleaner counts defects on the
-- surviving rows only, after dedupe; this audit counts the file.
-- Run: sqlite3 data/processed/indus.db < sql/02_standardisation_audit.sql
-- (or via src/load_data.py).

DROP TABLE IF EXISTS standardisation_audit;

CREATE TABLE standardisation_audit AS
SELECT 'product' AS field,
       COUNT(*) AS rows_checked,
       SUM(CASE WHEN product_raw != product_canonical THEN 1 ELSE 0 END)
           AS rows_non_canonical
FROM messy_sales
UNION ALL
SELECT 'category', COUNT(*),
       SUM(CASE WHEN category_raw != category_canonical THEN 1 ELSE 0 END)
FROM messy_sales
UNION ALL
SELECT 'city', COUNT(*),
       SUM(CASE WHEN city_raw != city_canonical THEN 1 ELSE 0 END)
FROM messy_sales
UNION ALL
SELECT 'customer_name (whitespace)', COUNT(*),
       SUM(CASE WHEN customer_name_raw != customer_name_clean
                THEN 1 ELSE 0 END)
FROM messy_sales
UNION ALL
SELECT 'phone', COUNT(*),
       SUM(CASE WHEN phone_raw != phone_canonical THEN 1 ELSE 0 END)
FROM messy_sales
UNION ALL
SELECT 'email (invalid, non-blank)', COUNT(*),
       SUM(CASE WHEN email_raw != '' AND email_valid = 0 THEN 1 ELSE 0 END)
FROM messy_sales
UNION ALL
SELECT 'sale_date (not ISO)', COUNT(*),
       SUM(CASE WHEN date_format != 'iso' THEN 1 ELSE 0 END)
FROM messy_sales
UNION ALL
SELECT 'line_amount_pkr (as text)', COUNT(*),
       SUM(CASE WHEN amount_raw LIKE '%Rs.%' OR amount_raw LIKE '%,%'
                THEN 1 ELSE 0 END)
FROM messy_sales
UNION ALL
SELECT 'qty (as text)', COUNT(*),
       SUM(CASE WHEN qty_raw != '' AND qty_raw GLOB '*[^0-9-]*'
                THEN 1 ELSE 0 END)
FROM messy_sales;
