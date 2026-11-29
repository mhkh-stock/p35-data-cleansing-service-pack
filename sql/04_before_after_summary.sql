-- P35 — 04_before_after_summary.sql: monthly revenue before vs
-- after cleaning, plus the overall row. "Before" is the file as
-- received (all 835 rows, duplicates counted, quarantined rows
-- contributing nothing because their amounts are blank); "after"
-- is the clean file (790 rows). The difference between the two
-- columns is exactly the revenue removed with the duplicate rows —
-- the money bridge, by month.
-- Run from src/clean.py (clean_sales must exist first), or:
-- sqlite3 data/processed/indus.db < sql/04_before_after_summary.sql

DROP TABLE IF EXISTS before_after_summary;

CREATE TABLE before_after_summary AS
SELECT
    m.month,
    COUNT(*) AS rows_before,
    (SELECT COUNT(*) FROM clean_sales c WHERE c.month = m.month)
        AS rows_after,
    ROUND(SUM(m.amount_parsed), 2) AS revenue_before_pkr,
    (SELECT ROUND(SUM(c.line_amount_pkr), 2) FROM clean_sales c
     WHERE c.month = m.month) AS revenue_after_pkr,
    ROUND(SUM(m.amount_parsed)
          - (SELECT SUM(c.line_amount_pkr) FROM clean_sales c
             WHERE c.month = m.month), 2) AS revenue_removed_pkr,
    ROUND(100.0 * (SUM(m.amount_parsed)
          - (SELECT SUM(c.line_amount_pkr) FROM clean_sales c
             WHERE c.month = m.month))
          / NULLIF(SUM(m.amount_parsed), 0), 2) AS revenue_removed_pct
FROM messy_sales m
WHERE m.amount_parsed IS NOT NULL
GROUP BY m.month
ORDER BY m.month;

INSERT INTO before_after_summary
SELECT
    'TOTAL',
    (SELECT COUNT(*) FROM staging_messy),
    (SELECT COUNT(*) FROM clean_sales),
    (SELECT ROUND(SUM(amount_parsed), 2) FROM messy_sales),
    (SELECT ROUND(SUM(line_amount_pkr), 2) FROM clean_sales),
    (SELECT ROUND(SUM(amount_parsed), 2) FROM messy_sales)
        - (SELECT ROUND(SUM(line_amount_pkr), 2) FROM clean_sales),
    ROUND(100.0 * ((SELECT SUM(amount_parsed) FROM messy_sales)
                   - (SELECT SUM(line_amount_pkr) FROM clean_sales))
          / (SELECT SUM(amount_parsed) FROM messy_sales), 2);
