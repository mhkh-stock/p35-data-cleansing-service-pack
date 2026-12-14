# P35 — Data Cleansing Service Pack: Full Documentation

I am Muhammad Hashir. I built this project as a sample delivery for a service I offer shops: send me your messy sales file, and I send back a clean file, a
before/after report that proves what changed, and the dictionary and rules that make next month's file a re-run, not a new job.

This document explains the whole project in order. It covers the problem, the data, the cleaning rules, the database, the outputs, the checks, and the limits. Every
number in this document comes from the code or the data in this repo. I checked each number before writing it.

One warning first, because it matters. Indus Traders is not a real shop. The customers, the products, and the 835 sale lines are synthetic SAMPLE data, generated in
this repo with a fixed seed. The 323 defects in the sample were planted on purpose, so the cleaner could be proven against them. The pack re-found exactly those 323,
no more, no fewer. What is real is the service: the same intake spec, the same dedupe rules, the same standardisation dictionary, and the same before/after report
run on a client's real file.

## 1. Overview

This project is a repeatable data-cleansing service for one messy sales file. The client sends the file every month. Every month the same rules run on it, and the
client gets the same three things back.

The three deliverables are:

- The clean file, `outputs/cleaned_sales_SAMPLE.csv`. One row per sale line, canonical spellings, ISO dates, plain numbers.
- The before/after report, `outputs/data_cleansing_before_after_report_SAMPLE.pdf`. Three pages that name what was wrong and prove what changed.
- The workbook, `outputs/data_cleansing_service_workbook_SAMPLE.xlsx`. Six sheets, with live-formula KPIs and the full defect register.

Behind them sit the parts that make the service repeatable. A 153-row standardisation dictionary maps every messy spelling to its canonical value. Four SQL audit
queries stay with the client. A SQLite database holds the file as received, the parsed form, the clean form, and the audit trail. A verification suite recomputes the
whole clean on its own and compares every output.

The sample result, in one line: 835 rows in, 790 clean, 35 duplicate lines removed, 10 rows quarantined, 323 defects found and every one named by `sale_id`. Revenue
went from PKR 8,157,367 as received to PKR 7,896,159 clean. The PKR 261,208 difference (3.20%) was the same sales counted twice. The data-quality score rose from
97.17% to 99.97%.

Two earlier projects sit next to this one, and the difference is the point. P2 cleaned a file once. P13 audited a file and gave a verdict on whether it could be
trusted. P35 is the service a shop subscribes to. P2 was a job. P13 was a verdict. P35 runs every month.

The tools are plain on purpose:

- Python 3.12. The cleaning, the loading, and the checks are SQL plus the standard library. `openpyxl` builds the workbook, `reportlab` builds the PDF, and
  `matplotlib` with `numpy` draws the charts. All four are pinned in `requirements.txt`.
- SQL on SQLite through Python's built-in `sqlite3` module. No database server.
- No pandas. Nothing in the pipeline needs it.

There is no server and no paid service in this project. Everything runs on one machine from the command line.

## 2. Business problem

A shop that types its sales into a spreadsheet every day does not have a data problem in the abstract. It has a file problem. The same product is spelled five ways.
Amounts arrive as `Rs. 8,601` text. Dates arrive in three formats. The same sale gets typed twice, once exactly and once re-typed with different casing. A few
quantities are blank. A few emails are wrong. Every monthly total built on that file is wrong by a few percent, and nobody can say by how much or why.

The shop does not want a lecture on data quality. It wants the file back clean. It wants every change named, so it can check any one of them against the file it
sent. And it wants the same rules applied next month without re-explaining anything.

The business question behind this project is:

> "Send us your messy file, get a clean one back — and prove what > changed."

That gave me five requirements for the build:

1. **A clean file, one row per sale line.** Canonical product, category, and city spellings. ISO dates. Plain numbers. Phones in one format.
2. **Every change named.** One register row per defect, with the `sale_id`, the field, the raw value, the clean value, and the action taken. Nothing is changed
   silently.
3. **A money bridge that closes.** Revenue before, revenue after, and the difference explained to the rupee, by month and in total.
4. **Nothing invented.** A row that cannot be cleaned honestly is quarantined and listed with its reason. A missing email stays blank. A missing quantity is never
   guessed.
5. **A re-run, not a rebuild.** The intake spec, the dictionary, and the rules are written down and kept, so next month's file runs through the same pack unchanged.

One more requirement sits under all five: the client must be able to check my work. That is why the defect register names every defect by `sale_id`, why the four SQL
queries stay with the client, and why the checks recompute the clean independently. Section 9 explains the checks.

## 3. What it delivers

The deliverables are the clean file, the 3-page PDF report, and the 6-sheet workbook, backed by three charts, two CSV registers, a JSON summary, the dictionary, and
the database.

An honest note on where the files live. The clean file, the PDF, the workbook, the charts, the registers, the raw data, and every script are in this GitHub repo. The
one file that stays out of the repo is the database, `data/processed/indus.db`. The `.gitignore` excludes `*.db`, because the database rebuilds from the scripts in
seconds. Section 13 lists exactly what is in the repo and what is local-only.

**The clean file** (`outputs/cleaned_sales_SAMPLE.csv`, 790 rows) holds one row per surviving sale line, sorted by date and `sale_id`. It carries the 14 intake
columns plus `return_flag`. The 8 returns stay in the file with `return_flag = 1` and a negative amount. The 15 blank emails stay blank.

**The PDF report** (`outputs/data_cleansing_before_after_report_SAMPLE.pdf`, 3 pages, A4) carries, in order: the result in one paragraph, the SAMPLE note, the
before/after table by month, the defect classes with the action taken for each, the defect chart, the data-quality scores with the score chart, the quarantine and
returns section, and the next steps. Every number in the report is read from `outputs/before_after_summary.json` or summed from the clean file. Nothing is typed into
the narrative.

**The workbook** (`outputs/data_cleansing_service_workbook_SAMPLE.xlsx`, 6 sheets) carries:

- **Summary.** The cover page. Twelve headline KPIs as live formulas over the other sheets, defects by class as COUNTIF and SUMIF formulas over the Defect Register,
  the next steps, and two charts. Best and worst month use MINIFS and MAXIFS. The average month uses AGGREGATE.
- **Before vs After.** The monthly table: rows and revenue before and after, with live derived columns, a TOTAL row, and the data-quality score table under it.
- **Defect Register.** All 323 defects, one row each, named by `sale_id`, with a revenue-impact column that sums to PKR 261,208.
- **Dictionary.** The full 153-row standardisation dictionary.
- **Quarantine.** The 10 held-back rows, each with the reason it is held.
- **Data Dictionary.** Every column, every KPI, and the cleaning rules, in plain words inside the file.

**The three charts** are `defect_breakdown.png` (defects by class), `dq_before_after.png` (data-quality score by dimension, before and after), and
`monthly_revenue_before_after.png` (revenue before and after by month, with the percentage removed on each month).

**The registers and summary.** `outputs/defects.csv` holds one row per defect: class, `sale_id`, month, field, raw value, clean value, action, revenue impact.
`outputs/cleaning_decisions.csv` is the same register with a decision number. It is the audit trail. `outputs/before_after_summary.json` holds every headline number
in machine-readable form, including the monthly table and the next-steps list.

**The dictionary and the spec.** `data/standardisation_dictionary.csv` is the reusable dictionary the cleaner reads. `docs/standardisation_dictionary.md` is the
human-readable copy, generated from the same source. `docs/intake_spec.md` says what the client sends, the 8 cleaning rules, and the intake checklist.

**Package note.** `PACKAGE-NOTE.md` describes how I sell this as a service, with three tiers. That file is about the offer, not the build, so I only mention it here
and in the file list.

What this project does not deliver is just as clear. It does not fix the shop's source system. It does not give an audit verdict on whether the data is trustworthy;
that is P13. It is not accounting advice. Section 12 covers these limits in full.

## 4. Data

The input file is `data/raw/messy_sales_SAMPLE.csv`. It is in this repo. It holds 835 rows, one per sale line, covering January to June
2026. It is the file as the client sent it, defects included.

The data is synthetic SAMPLE data. `src/generate_data.py` builds it with seed 35, so re-running the generator produces byte-identical files. The generator first
builds 800 clean base lines, then plants 323 defects on them, then appends 35 duplicate rows. 800 plus 35 is the 835 rows in the file. `data/raw/data_manifest.json`
records the counts and the planted-defect list, sale_id by sale_id. The checks prove the cleaner re-finds exactly that list.

The base lines describe a general store. There are 25 products in 5 categories: Groceries, Electronics, Home & Kitchen, Clothing, and Beauty & Care. There are 5
cities: Multan, Lahore, Faisalabad, Rawalpindi, and Karachi. There are 3 channels: Store, Online, and WhatsApp. The generator draws customers from a pool of 400
names. 283 distinct customer codes appear in the raw file, and 282 in the clean file. The clean file holds 490 distinct orders.

The CSV has 14 columns:

| Column | Meaning |
|---|---|
| `sale_id` | The line's key, for example `S-0001`. |
| `sale_date` | Date of the sale. Three formats appear in the file. |
| `order_id` | Order number, for example `ORD-202601-0007`. |
| `customer_id` | Customer code, for example `CUST-027`. |
| `customer_name` | Customer name. Some carry stray spaces. |
| `phone` | Customer phone, in four written forms. |
| `email` | Customer email. 15 are blank or malformed. |
| `channel` | Store, Online, or WhatsApp. |
| `product` | Product name, in up to five spellings each. |
| `category` | Product category, in up to five spellings each. |
| `city` | Customer city, in four spellings each. |
| `qty` | Quantity. Some arrive as `2 pcs` text. Negative is a return. |
| `unit_price_pkr` | Selling price per unit. |
| `line_amount_pkr` | `qty × unit_price`. Some arrive as `Rs. 8,601` text. |

The grain is one row per sale line. An order can hold one, two, or three lines. On every row that has both values, `line_amount_pkr` equals `qty × unit_price_pkr`.

The 323 planted defects, by class, are:

| Class | Count | What happened |
|---|---|---|
| Product variant | 40 | Same product in a non-canonical spelling |
| Amount as text | 35 | `Rs. 8,601` or `8,601` instead of a plain number |
| Phone format | 35 | Same number in a non-standard written form |
| Category variant | 30 | `grocery`, `GROCERIES`, `Groceries `, and similar |
| Date format | 30 | 15 as DD/MM/YYYY, 15 as `2 Jan 2026` |
| Qty as text | 30 | `2 pcs` instead of `2` |
| Whitespace | 30 | Leading or trailing spaces on customer names |
| City variant | 25 | `multan`, `MULTAN`, `Multan `, and similar |
| Exact duplicate | 25 | Whole-row copies of the same `sale_id` |
| Email invalid | 15 | 5 blank, 10 malformed |
| Fuzzy duplicate | 10 | Same sale re-typed with different casing and formats |
| Missing qty / price | 10 | Blank qty and blank amount |
| Negative qty (return) | 8 | A return: kept and flagged, never deleted |

The field-level defects sit on disjoint rows of the 800 base lines. The duplicate rows are copied from rows that carry no field defect. That design is deliberate.
Every planted defect can be re-found on its own, and the checks compare the re-found list with the planted list class by class and `sale_id` by `sale_id`.

The dictionary holds 153 rows: 111 product rows (25 products, 4 to 5 spellings each including the canonical form), 22 category rows (5 categories), and 20 city rows
(5 cities, 4 spellings each). Every variant in the file is in the dictionary. A value in none of the lists is quarantined, never guessed.

`data/README.md` in the repo carries the same data dictionary and the defect table. I left it untouched when adding this document.

## 5. Architecture / pipeline

The pipeline has six stages. Each stage is one script, and each script reads only what the stage before it wrote.

1. **Generate** (`src/generate_data.py`). Builds the SAMPLE file, the manifest, the dictionary CSV, and the dictionary document. This stage exists only for the
   sample. A real delivery skips it and starts from the client's file.
2. **Load** (`src/load_data.py`). Checks the intake first: the 9 required columns must be present, or the run stops with a note naming the missing column. It loads
   the file verbatim into `staging_messy`, loads the dictionary into `std_dictionary`, parses every value into `messy_sales` with the raw and canonical forms side by
   side, and runs SQL files 01 to 03 to build the audit tables. Parsing only happens here. No cleaning and no dedupe.
3. **Clean** (`src/clean.py`). Applies the rules in order: exact dedupe, fuzzy dedupe, quarantine, standardise. It writes `clean_sales`, `quarantine`, and
   `cleaning_decisions`, scores data quality before and after, runs SQL file 04 for the monthly summary, and writes the clean CSV, both registers, and the JSON
   summary.
4. **Chart** (`src/build_charts.py`). Draws the three charts from the JSON summary. Nothing is typed in the chart script.
5. **Workbook** (`src/build_workbook.py`). Builds the 6-sheet workbook from the database and the JSON summary, with live formulas and the two headline charts
   embedded.
6. **Report** (`src/build_report.py`). Builds the 3-page PDF from the JSON summary, the clean CSV, and two of the charts.

`src/checks.py` stands outside the pipeline. It recomputes the clean from the raw CSV with its own code and compares the database, the clean file, the workbook, the
PDF, the JSON, and the README. Section 9 explains it.

The order inside the clean stage matters. Exact duplicates go first, because a verbatim copy would also match the fuzzy key. Fuzzy duplicates go second, on the
survivors. Quarantine runs third, on what is left. Standardisation runs last, on the rows that will be delivered. Each step sees only what the previous step left, so
no defect is counted twice and no removed row earns a second defect.

Two safety habits run through the pipeline. The load stage builds the database in a temporary file and replaces the real one only on success, so a failed load never
leaves a half-built database. The clean stage deletes and rebuilds its four output tables on every run, so re-running it on the same database gives the same result.

The four SQL files are part of the deliverable, not just plumbing. The client keeps them: duplicate candidates, the standardisation audit, completeness by column,
and the before/after summary. The client can run any of them against the database to see the same evidence I saw.

## 6. Database design

The database is one SQLite file, `data/processed/indus.db`. The schema lives in `data/schema.sql`. The database is never committed. It rebuilds from the scripts.

There are 12 tables. They fall into four groups.

**Staging.** `staging_messy` holds the file verbatim: a `row_no` primary key plus the 14 columns, all text, exactly as received. Nothing is parsed or trimmed here,
so the original evidence is always one query away. `extra_columns` holds any client column beyond the known 14, one row per value, carried through untouched.

**Dictionary.** `std_dictionary` holds the 153 dictionary rows. Its primary key is the pair (`field`, `raw_variant`), so one spelling can map to only one canonical
value per field.

**Parsed.** `messy_sales` holds one row per received line, 835 in the sample. Each value sits in raw and canonical form side by side: `product_raw` next to
`product_canonical`, `phone_raw` next to `phone_canonical`, and so on. Dates carry the ISO form, the month, and a format label (`iso`, `dmy`, `dmon`, or `bad`).
Quantities, prices, and amounts carry the raw text and the parsed number, with NULL when the value is blank or unparseable. `email_valid` flags whether the address
matches the email pattern. This table is where parsing ends and cleaning begins.

**Clean and audit.** Four tables hold the result:

- `clean_sales` — the delivered file, 790 rows. `sale_id` is the primary key, so a duplicated key cannot enter twice. Dates are ISO, spellings are canonical,
  `return_flag` marks the 8 returns, and `email_flag` records whether the email was kept or blanked.
- `quarantine` — the 10 held-back rows, keyed by `row_no`, each with the reason it is held and the raw values as stored.
- `cleaning_decisions` — the audit trail, 323 rows, one per defect, keyed by `decision_id`. Each row names the `sale_id`, month, defect class, field, raw value,
  clean value, action, and revenue impact.
- `dq_scores` — the four data-quality dimensions plus the overall score, before and after, each with its definition stored in the table.

**SQL audit tables.** The four SQL files build five more tables. `duplicate_candidates_exact` holds the 25 exact-duplicate groups. `duplicate_candidates_fuzzy` holds
35 groups: the 25 exact groups plus the 10 fuzzy-only groups, because an exact copy also matches the fuzzy key. `standardisation_audit` holds 9 rows, one per field,
counting non-canonical values in the file as received. `completeness` holds 14 rows, one per column, counting blanks. `before_after_summary` holds 7 rows: the 6
months plus the TOTAL.

There are no foreign keys. The tables join on `sale_id` and `row_no`, and the checks prove the counts agree across tables. Section 12 notes this plainly.

## 7. Transformation & analysis logic

The cleaning rules are written in `docs/intake_spec.md` before any cleaning starts. The code applies them in this order.

**Exact dedupe.** Two rows identical in all 14 columns are the same line copied. The first occurrence stays. The rest are removed and logged. The sample removes 25.

**Fuzzy dedupe.** The same sale re-typed has a different `sale_id`, different casing, a different date format, and the amount as text. It still matches on the parsed
key: same order, same canonical product, same qty, same unit price, same amount, same customer. Rows matching on that key are grouped, the first stays, and the rest
are removed and logged. The sample removes 10. Rows with a blank qty or amount never enter this grouping, because they cannot be matched honestly.

**Quarantine.** A surviving row is held back when it cannot be cleaned honestly. The reasons are: a blank or unparseable qty, unit price, or amount; a date in no
accepted form; a product, category, or city spelling the dictionary does not know; a blank required field; a `sale_id` already kept from an earlier row; or an amount
that is not qty times price, allowing one paisa of rounding. Each reason is logged as its own defect. The sample quarantines 10 rows, all for blank qty and amount.
Those 10 rows carry a unit price but no qty and no amount, so they carry no revenue.

**Standardisation.** The survivors are rewritten to canonical form. Product, category, and city come from the dictionary. Customer names are stripped of leading and
trailing spaces. Dates are re-stored as ISO. Quantities and amounts are parsed to plain numbers; the value never changes, only the format. Phones are reformatted to
`03XX-XXXXXXX`, accepting the plain, `+92`, spaced, and dotted forms. An invalid or blank email is left blank. A negative quantity is kept as a return with
`return_flag = 1`.

Every fix is logged as a decision with the raw value, the clean value, and the action. Only duplicate removals carry a revenue impact, because only they remove
money. Every other defect changes the form of a value, not its amount.

**Data-quality scoring.** Four dimensions are scored before and after, each with its definition stored in `dq_scores`:

- Completeness: 1 minus blank fields over all fields. Before: 25 blanks in 11,690 fields, 99.79%. After: the 15 blank emails in 11,060 fields, 99.86%.
- Validity: 1 minus values failing their strict format over values checked. Five fields are checked: qty, amount, email, phone, and date. Before: 120 failures in
  4,150 checked values, 97.11%. After: 100%.
- Consistency: 1 minus values differing from canonical form over values checked. Four fields are checked: product, category, city, and customer name. Before: 135
  failures in 3,340 checked values, 95.96%. After: 100%.
- Uniqueness: 1 minus duplicate rows over all rows. Before: 35 duplicates in 835 rows, 95.81%. After: 100%.

The overall score is the mean of the four: 97.17% before, 99.97% after. The after score stops short of 100% on purpose. The 15 blank emails stay blank, because the
pack never invents a customer's email.

**Monthly bridge.** SQL file 04 builds the before/after table by month. Rows before counts every row received that month, duplicates and quarantined rows included.
Revenue before sums the parsed amounts as received. Revenue after sums the clean file. The difference is the duplicate revenue removed plus any quarantined revenue
held back. In the sample the quarantined revenue is PKR 0, so the bridge is exact: PKR 8,157,367 minus PKR 261,208 equals PKR 7,896,159.

**Workbook formulas.** The Summary KPIs are live formulas, not typed values. Rows and revenue point at the Before vs After TOTAL row. Duplicates removed is a COUNTIF
over the Defect Register. Defects by class are COUNTIF and SUMIF over the register. Best and worst month use MINIFS and MAXIFS over the monthly removed-percent
column, with an INDEX and MATCH to name the month. The average month uses AGGREGATE. These post-2007 functions are written with the `_xlfn.` prefix, so LibreOffice
recalculates them and Excel reads the same form. The checks recalculate the workbook in LibreOffice and compare every KPI.

## 8. Outputs

Every output file, and what it shows:

| File | What it shows |
|---|---|
| `outputs/cleaned_sales_SAMPLE.csv` | The clean file: 790 rows, 15 columns, canonical spellings, ISO dates, plain numbers, returns flagged |
| `outputs/data_cleansing_before_after_report_SAMPLE.pdf` | The 3-page before/after report: result, monthly table, defect classes, DQ scores, quarantine and returns, next steps |
| `outputs/data_cleansing_service_workbook_SAMPLE.xlsx` | The 6-sheet workbook: Summary, Before vs After, Defect Register, Dictionary, Quarantine, Data Dictionary |
| `outputs/defects.csv` | 323 defect rows: class, `sale_id`, month, field, raw to clean, action, revenue impact |
| `outputs/cleaning_decisions.csv` | The same 323 rows with a decision number: the audit trail |
| `outputs/before_after_summary.json` | Headline numbers in machine-readable form: counts, revenue, DQ scores, monthly table, next steps |
| `outputs/defect_breakdown.png` | Bar chart of the 323 defects by class (1500 × 840) |
| `outputs/dq_before_after.png` | DQ score by dimension, before and after (1500 × 660) |
| `outputs/monthly_revenue_before_after.png` | Monthly revenue before and after, with removed % per month (1500 × 660) |
| `data/standardisation_dictionary.csv` | The reusable dictionary: 153 rows, every accepted spelling to its canonical value |
| `docs/standardisation_dictionary.md` | The dictionary as a readable document, generated from the same source |
| `docs/intake_spec.md` | What the client sends, the 8 cleaning rules, the intake checklist |
| `data/processed/indus.db` | The SQLite database (local only, rebuilds from the scripts) |

The workbook's Summary sheet holds 42 formulas. Before vs After holds 32. The Defect Register and Quarantine sheets hold one total formula each. The Dictionary and
Data Dictionary sheets are values, because they are reference material. The detail rows in the workbook are values written at build time; the KPIs above them are
formulas. Section 12 notes what that means for reuse.

The JSON summary carries four next steps, written from the run's own counts: confirm the 10 quarantined rows against the paper bills, re-send the 15 blank emails,
keep sending the monthly file in the same columns, and re-run the pack on the next file to compare scores.

## 9. Data-quality checks

`src/checks.py` runs 216 checks. All 216 pass. The suite does not trust the pack. It recomputes the clean from the raw CSV with its own parsing and dedupe code, then
compares that recompute with the database, the clean file, the workbook, the PDF, the JSON summary, the README, and the package note. A mistake in any one path shows
up as a failure.

The checks fall into groups:

- **Files and pins (37 checks).** All 33 expected files exist. The matplotlib pin is the Python 3.12-safe 3.8.4. The README carries the install step. The intake spec
  says 9 required columns. The dictionary document headings read Categories and Cities.
- **Raw file and manifest (7 checks).** 835 rows, 14 columns, seed 35, 323 planted defects in 13 classes, 153 dictionary rows, 25 products, 5 categories, 5 cities.
- **Independent recompute (52 checks).** The suite re-runs exact dedupe, fuzzy dedupe, and quarantine on the raw file and must land on 25 exact, 10 fuzzy, 10
  quarantined, and 790 clean. It recomputes revenue before, after, and removed, the money bridge, and the 8 returns totalling PKR −138,760. It recounts every defect
  class from the raw file and compares each count with the register and with the planted list. It then compares the `sale_id` set of every class, re-found against
  planted, exactly.
- **Clean file (12 checks).** 790 rows, unique `sale_id` values, revenue sums to PKR 7,896,159, every amount equals qty times price, all dates ISO, only canonical
  products, categories, and cities, all phones in `03XX-XXXXXXX` form, 15 blank emails, 8 flagged returns, and the exact recomputed `sale_id` set.
- **Database (19 checks).** Table counts, clean revenue, the TOTAL row, the 6 monthly rows summing to the total, the DQ overall score, the JSON matching the
  database, and the SQL audit tables: 25 exact groups, 35 fuzzy groups, completeness blanks of 5 emails, 10 quantities, and 10 amounts, and the standardisation audit
  counts of 50 product, 40 date, and 45 amount non-canonical values in the file as received.
- **Summary JSON (3 checks).** Row counts, DQ overall, worst month January at 5.79% and best month March at 1.52%.
- **Workbook recalculation (25 checks).** The workbook is recalculated in LibreOffice. Zero error values anywhere. The 12 Summary KPIs match, including MINIFS best
  month 1.52%, MAXIFS worst month 5.79%, and AGGREGATE average about 3.05%. The Before vs After totals, the Defect Register total of PKR 261,208, the quarantine
  count, the Data Dictionary cell references, and the quarantine month labels all match.
- **Report PDF (12 checks).** 3 pages, non-empty, and the extracted text contains the headline numbers: 8,157,367, 7,896,159, 261,208, 323, 97.17, 99.97, 5.79, 1.52,
  and 138,760.
- **Charts (3 checks).** All three PNG files exist and are non-empty.
- **README and package note (20 checks).** Both files carry the headline numbers, and the package note carries its three tier prices.
- **Regression locks (26 checks).** The numpy pin, the computed period label, blank-email and returns totals in the JSON, the bridge closing including quarantined
  revenue, next steps naming this run's counts, no typed sample numbers left in the builder scripts, the quarantine classes present in `clean.py`, and the intake
  spec matching the code.

Two honest notes on the suite. The counts are pinned to this sample, so the suite proves this delivery, not any future file. And the suite needs LibreOffice and the
poppler tools (`pdfinfo`, `pdftotext`) on the machine, on top of the Python pins. Without them it fails rather than skips. Section 12 covers both points.

## 10. How to run / reproduce

Five steps rebuild the whole pack from a fresh clone:

1. Clone the repo and install the pins: `pip install -r requirements.txt`. For the checks, LibreOffice and the poppler tools must also be on the machine.
2. Rebuild the sample inputs: `python3 src/generate_data.py`. This regenerates the raw file, the manifest, and the dictionary with seed 35. Skip this step for a real
   client file; instead place the client's CSV at `data/raw/messy_sales_SAMPLE.csv` and grow the dictionary with any new spellings.
3. Load and clean: `python3 src/load_data.py`, then `python3 src/clean.py`. This builds the database and writes the clean CSV, both registers, and the JSON summary.
4. Build the deliverables: `python3 src/build_charts.py`, then `python3 src/build_workbook.py`, then `python3 src/build_report.py`.
5. Verify: `python3 src/checks.py`. It must report 216 of 216 checks passed and exit 0.

I verified this path on a clean copy with the database, workbook, PDF, and charts removed. The regenerated raw file, manifest, dictionary, clean CSV, both registers,
and JSON summary came back byte-identical to the delivered files, and the checks passed 216 of 216 on the rebuild.

One warning on step 2. The generator overwrites the raw file, the dictionary, and the dictionary document. Running it over a client's file or a grown dictionary
would destroy both. It is a sample builder, not part of a real delivery run.

## 11. Results

The headline numbers, each with the evidence behind it.

**Rows.** 835 rows in. 35 duplicate lines removed: 25 exact copies and 10 fuzzy re-typed rows. 10 rows quarantined for blank qty and amount. 790 clean rows
delivered. The arithmetic closes: 835 minus 35 minus 10 equals 790. The checks recompute all four counts from the raw file and compare the clean `sale_id` set
exactly.

**Revenue.** PKR 8,157,367 as received. PKR 7,896,159 clean. PKR 261,208 removed with the duplicates, which is 3.20% of the revenue as received. The defect
register's revenue-impact column sums to the same PKR 261,208, and the workbook's Defect Register total formula recalculates to it in LibreOffice.

**Months.** January was the worst month: 143 rows in, 132 clean, revenue PKR 1,756,852 down to PKR 1,655,159, a removal of PKR 101,693 or 5.79%. March was the best:
139 rows in, 132 clean, PKR 1,280,092 down to PKR 1,260,663, a removal of PKR 19,429 or 1.52%. February removed 1.62%, April 2.90%, May 3.75%, and June 2.70%. The
average of the six monthly removal percentages is 3.05%. That average is a mean of percentages, so it differs from the 3.20% overall figure, which weights the bigger
months more.

**Defects.** 323 defects in 13 classes. The largest class is product name variants at 40. Amounts as text and phone formats follow at 35 each. Every defect is named
by `sale_id` in the register, and the register matches the planted list class by class and `sale_id` by `sale_id`. The 288 non-duplicate defects sit on 288 distinct
rows, because the sample planted them on disjoint rows.

**Data quality.** Overall 97.17% before, 99.97% after. Completeness 99.79% to 99.86%, held below 100% by the 15 blank emails. Validity 97.11% to 100%. Consistency
95.96% to 100%. Uniqueness 95.81% to 100%. Section 7 gives the denominators behind each score.

**Returns and blanks.** 8 returns kept, totalling PKR −138,760. Deleting them would have overstated revenue by that much. 15 blank emails left blank. 10 quarantined
rows listed with reasons, carrying PKR 0 of revenue, waiting on the client's paper bills.

**The clean file's shape.** 790 lines across 490 orders and 282 customers, from 1 January to 30 June 2026. 25 products, 5 categories, 5 cities, 3 channels: Store 428
lines, Online 260, WhatsApp
102. Electronics is the largest category by clean revenue at PKR 4,650,910 over 157 lines. Groceries has the most lines, 196, at PKR 581,607. Multan holds 358 of the
     790 lines, which fits a Multan shop with delivery to four other cities.

The reading of these numbers is simple. The shop's file overstated revenue by 3.20%, and the whole overstatement was duplicate lines. The spelling and format defects
were more numerous, 288 of them, but they changed no money. They broke grouping and reporting instead: five spellings of one product are five products in every pivot
table. The service fixes both, proves both, and leaves the 10 rows it cannot honestly fix on a list for the client.

## 12. Limitations & honest notes

What this pack does not do, stated plainly.

**The sample is synthetic.** Indus Traders, the customers, and the 835 lines are generated data with defects planted on purpose. The defect mix is the set this
sample was built to show. A real file has its own tables and its own defect mix. The rules and the dictionary carry over. The numbers do not.

**The intake is one CSV at one path.** The intake spec says CSV or Excel, but the loader reads only `data/raw/messy_sales_SAMPLE.csv`. A real delivery means
converting the client's file to CSV and placing it at that path. Column headers must match the 14 known names exactly, case included. The 9 required columns must be
present or the run stops. Extra columns are carried into the clean CSV untouched and listed in the JSON summary as not cleaned, but they do not appear in the
workbook or the report, even though the intake spec says they are listed in the report.

**The dictionary matches exactly.** A spelling is accepted only if it is listed character for character. A new combination, such as an upper-case city with a
trailing space, is unknown and quarantines the row until the dictionary grows. There is no fuzzy matching and no case-insensitive fallback. That is deliberate,
because guessing merges products that should stay apart. It also means the first real file will quarantine every genuinely new product until I add it.

**Dedupe can remove a genuine repeat.** The fuzzy key is order, canonical product, qty, price, amount, and customer. Two genuine identical lines on one order match
that key, and the second is removed as a duplicate. The exact rule has the same edge: two genuinely identical lines are treated as one line copied. The sample has no
such case, because the generator puts distinct products on each order. A real shop file needs the client to confirm that identical lines on one order mean a copy,
not a second item.

**Some parsing is generous.** A quantity of `2.5` or `2abc` parses as 2, because the parser reads the leading integer. The amount check catches many such cases,
since the amount then fails qty times price, but a matching amount would pass. A unit price written as `Rs. 1,500` is parsed silently with no defect logged, unlike
the amount column. The channel column is carried as-is and never standardised, so `store` and `Store` stay apart. A phone number that matches no known form is kept
raw in the clean file rather than quarantined, which would pull the after-validity score below 100% on a real file. The email pattern is a shape check only; it
cannot tell a real address from a plausible wrong one.

**The scores have edges.** Consistency counts an unknown spelling as consistent, because its canonical form falls back to the raw value, even though the row is
quarantined. Validity counts a non-ISO date as valid, because the date parses. Completeness after is measured on the clean rows only, so quarantined blanks leave the
denominator. The overall score is a plain mean of four dimensions that overlap. The scores compare this file before and after honestly. They are not an absolute
grade.

**The bridge assumes quarantined revenue is named.** Monthly revenue removed is duplicate revenue plus quarantined revenue held back. In the sample the quarantined
revenue is PKR 0, so removed equals duplicates. On a real file with revenue-bearing quarantined rows, the workbook's Summary note still calls the removed percentage
duplicates, the report's bridge sentence still reads before minus duplicates equals after, and the monthly chart still calls the worst month counted twice. All three
wordings would overstate the duplicate share. A row with an unparseable date also falls out of the monthly table while staying in the TOTAL, so the workbook's
monthly sums would understate rows and revenue received.

**Names and titles are sample-fixed.** The report, workbook, and charts carry Indus Traders, SAMPLE, and seed 35 in their titles and footers. The numbers inside them
are computed from the file. The branding is not. A real delivery needs those strings changed, and the output filenames keep their `_SAMPLE` suffix until renamed.

**The workbook is a snapshot with live KPIs.** The detail sheets hold values written at build time. The formula ranges cover exactly the rows built, so pasting new
rows into the register does not extend the Summary counts. The pack is re-run to refresh the workbook, not edited by hand. The best and worst month formulas match on
the exact percentage value, so a tie names the first month. The Quarantine sheet shows 7 of the stored columns; order, customer, category, and city stay in the
database table only.

**The checks prove this sample.** Expected counts, revenue, and scores are pinned to the 835-row sample. A client's real file cleans and reports through the same
scripts, but the pinned checks fail until their expected values are updated. The suite's own recompute quarantines only on blank qty or amount, a narrower rule than
the cleaner's full quarantine list, so the newer quarantine classes are locked by source-text checks rather than by the recompute. The PDF and README checks look for
headline strings, not full content. The chart checks confirm size, not correctness. The suite also needs LibreOffice and poppler installed, and it stops early with a
partial count when files or tools are missing.

**The generator is a hazard on reuse.** `src/generate_data.py` overwrites the raw file, the dictionary, and the dictionary document without asking. It must never run
over a client's file or a dictionary grown from real spellings. The README's run sequence starts with it because the README describes rebuilding the sample.

**No automation, no source fix.** The monthly re-run is manual: place the file, run the scripts, send the outputs. There is no scheduler, no upload portal, and no
connection to the shop's till or spreadsheet. The pack names every defect but does not stop the next one being typed. That fix belongs to the shop's own process.

**Privacy.** The clean file and registers carry customer names, phones, and emails, because the client sent them and needs them back. In this repo they are
synthetic. A real delivery must treat those outputs as the client's private data.

## 13. File structure

Every file in the repo, one line each. The database is local-only and marked as such.

```text
p35-data-cleansing-service-pack/
├── README.md                  Project overview, numbers, how to run
├── DOCUMENTATION.md           This document
├── PACKAGE-NOTE.md            Service offer and tiers (not the build)
├── LICENSE                    All rights reserved
├── requirements.txt           Pinned Python packages
├── .gitignore                 Excludes the database and recalc scratch
├── data/
│   ├── README.md              Data dictionary and defect table
│   ├── schema.sql             SQLite schema for all 12 tables
│   ├── standardisation_dictionary.csv   The 153-row dictionary
│   ├── raw/
│   │   ├── messy_sales_SAMPLE.csv        The 835-row file as received
│   │   └── data_manifest.json            Counts and planted-defect list
│   └── processed/
│       └── indus.db           SQLite database (local only, rebuilds)
├── docs/
│   ├── intake_spec.md         What the client sends, rules, checklist
│   └── standardisation_dictionary.md   Dictionary as a document
├── sql/
│   ├── 01_duplicate_candidates.sql    Exact and fuzzy duplicate groups
│   ├── 02_standardisation_audit.sql   Non-canonical counts per field
│   ├── 03_completeness.sql            Blanks per column
│   └── 04_before_after_summary.sql    Monthly before/after bridge
├── src/
│   ├── generate_data.py       Builds the SAMPLE data (seed 35)
│   ├── load_data.py           Intake check, staging, parsing, SQL 01-03
│   ├── clean.py               Dedupe, quarantine, standardise, score
│   ├── build_charts.py        The three charts
│   ├── build_workbook.py      The 6-sheet live-formula workbook
│   ├── build_report.py        The 3-page before/after PDF
│   └── checks.py              216-check verification suite
└── outputs/
    ├── cleaned_sales_SAMPLE.csv                 The clean file (790 rows)
    ├── data_cleansing_before_after_report_SAMPLE.pdf   3-page report
    ├── data_cleansing_service_workbook_SAMPLE.xlsx     6-sheet workbook
    ├── defects.csv            323 defect rows named by sale_id
    ├── cleaning_decisions.csv The audit trail with decision numbers
    ├── before_after_summary.json   Headline numbers, machine-readable
    ├── defect_breakdown.png   Defects by class chart
    ├── dq_before_after.png    DQ score before/after chart
    └── monthly_revenue_before_after.png   Monthly revenue chart
```

That is 33 files in the repo including this document, plus the local-only database. The raw file, the dictionary, the scripts, and the outputs are all committed, so
a fresh clone rebuilds and verifies the whole delivery with the five steps in section 10.
