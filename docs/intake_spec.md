# P35 — Intake Spec: what the client sends, and what comes back

**The service in one line:** send us your messy file, get a clean one
back — plus a before/after report that proves what changed, and the
dictionary + rules that make next month's file a re-run, not a new job.

## What the client sends

One file — CSV or Excel — with one row per sale line. The columns
below are the ones this pack knows. A file with extra columns is
fine: extra columns are carried through untouched and listed in the
report as "not cleaned". A file missing a *required* column stops at
intake, with a note saying which column is missing — the pack never
guesses a missing column.

| Column | Required | What it holds | Accepted forms |
|---|---|---|---|
| `sale_id` | yes | The line's key, e.g. `S-0001` | Any unique text |
| `sale_date` | yes | Date of the sale | `2026-01-02`, `02/01/2026`, `2 Jan 2026` |
| `order_id` | yes | Order number | Any text |
| `customer_id` | yes | Customer code | Any text |
| `customer_name` | no | Customer name | Leading/trailing spaces are stripped |
| `phone` | no | Customer phone | `03012345678`, `+92 301 2345678`, `0301 2345678`, `0301.2345678` |
| `email` | no | Customer email | Must match `name@domain.tld` — anything else is blanked, never invented |
| `channel` | no | Store / Online / WhatsApp | Any text (carried as-is) |
| `product` | yes | Product name | Any spelling in the dictionary (see below) |
| `category` | yes | Product category | Any spelling in the dictionary |
| `city` | no | Customer city | Any spelling in the dictionary |
| `qty` | yes | Quantity | `2`, `2 pcs`, `-1` (a return) |
| `unit_price_pkr` | yes | Price per unit | Plain number |
| `line_amount_pkr` | yes | `qty × unit_price` | `8601`, `8,601`, `Rs. 8,601` |

## The rules, written down before any cleaning starts

1. **Exact duplicates first** — two rows identical in all 14 columns:
   the first stays, the rest go. (25 in the sample.)
2. **Fuzzy duplicates second** — same order + same canonical product +
   same qty + same price + same amount + same customer, but re-typed
   (different casing or spacing): the first stays, the rest go.
   (10 in the sample.)
3. **Standardisation** — product, category and city are rewritten to
   their canonical spelling from `data/standardisation_dictionary.csv`.
   A value in none of the dictionary's lists is quarantined, never
   guessed.
4. **Dates** — all three accepted forms parse to the same ISO date.
   A date in no accepted form is quarantined, never guessed.
5. **Amounts and quantities** — `Rs. 8,601` and `2 pcs` parse to the
   same numbers; the value never changes, only the format.
6. **Phones** — reformatted to `03XX-XXXXXXX`. **Emails** — an invalid
   or blank email is left blank. An email is never invented.
7. **Returns** — a negative quantity is a return: kept, flagged
   `return_flag = 1`, amount negative. Never deleted — deleting a
   return would overstate revenue.
8. **Quarantine** — a row that cannot be cleaned honestly (missing
   or unparseable qty/price/amount, a date in no accepted form, a
   spelling the dictionary does not know, or an amount that is not
   qty × price) is held back, listed with its reason, and never
   filled in or guessed. Send the corrected values and the pack
   re-cleans them.

## What the client gets back

| File | What it is |
|---|---|
| `outputs/cleaned_sales_SAMPLE.csv` | The clean file: one row per sale, canonical spellings, ISO dates, plain numbers, duplicates gone |
| `outputs/data_cleansing_before_after_report_SAMPLE.pdf` | 3-page before/after report: the result, the monthly table, the defect classes, the DQ scores, quarantine + returns, next steps |
| `outputs/data_cleansing_service_workbook_SAMPLE.xlsx` | Live-formula workbook: Summary (KPIs) + Before vs After + Defect Register (every defect named by `sale_id`) + Dictionary + Quarantine + Data Dictionary |
| `outputs/defects.csv` | One row per defect: class, `sale_id`, month, field, raw → clean, action, revenue impact |
| `outputs/cleaning_decisions.csv` | The same register with a decision number — the audit trail |
| `outputs/before_after_summary.json` | Machine-readable headline numbers |
| `data/standardisation_dictionary.csv` | The reusable dictionary: 153 rows, every messy spelling → canonical value |
| `sql/` + `src/` | The four kept SQL queries and the cleaning scripts — re-run them on next month's file |

## The intake checklist (before the clock starts)

- [ ] The file opens and has the 9 required columns
- [ ] One row per sale line (headers in row 1, no totals row at the bottom)
- [ ] The client confirms which column is the sale key (`sale_id`)
- [ ] The client confirms the period the file covers
- [ ] Any spelling the dictionary does not know is listed by the client
      (new products, new cities) — or the pack quarantines them
