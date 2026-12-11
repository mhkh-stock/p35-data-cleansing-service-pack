# P35 — Data Cleansing Service Pack: send us your messy file, get a clean one back

**Client (SAMPLE):** Indus Traders, Multan — general store that sends
its sales file every month, and every month the file arrives messy ·
**Period:** Jan–Jun 2026 · **Status: SAMPLE delivery on synthetic data**
**Tools:** Python (cleaning + rules) · SQL (SQLite) · Excel (live formulas, MAXIFS/MINIFS/AGGREGATE)
**Deliverable:** `outputs/data_cleansing_before_after_report_SAMPLE.pdf` (3 pages) +
`outputs/data_cleansing_service_workbook_SAMPLE.xlsx` +
`outputs/cleaned_sales_SAMPLE.csv` — a clean file, a before/after
report that proves what changed, and the dictionary + rules that make
next month a re-run

> ⚠️ **What this is and is not.** Indus Traders, the customers, the
> products and the 835 sale lines are synthetic SAMPLE data,
> generated in this repo with a fixed seed — not a real shop's
> books. What is real is the service: the same intake spec, the
> same dedupe rules, the same standardisation dictionary and the
> same before/after report run unchanged on the client's real file,
> and every number in the pack is recomputed from the loaded data,
> never typed. The 323 defects in the sample were planted on purpose
> so the cleaner could be proven against them — the pack re-found
> exactly those 323, no more, no fewer.

## P2 vs P13 vs P35 — the service, not a repeat

P2 cleaned a file **once**: 10,000 dirty rows → one clean file, job
done. P13 **audited** a file: defect report + fixed file, a verdict
on whether the data is trustworthy. P35 is the **repeatable service**
a shop subscribes to: the client sends the messy file every month,
and every month the same intake spec, the same dedupe rules and the
same dictionary run on it, and the client gets the same three things
back — the clean file, the before/after report, and the dictionary
grown by whatever new spellings arrived. P2 was a job; P13 was a
verdict; P35 is the service that runs every month.

## Business question it answers

> "Send us your messy file, get a clean one back — and prove what changed."

A shop that types its sales into a spreadsheet every day does not want
a lecture on data quality — it wants the file back clean, with every
change named, and with the same rules applied next month without
re-explaining anything. This delivery answers it with a clean file of
790 lines, a before/after report that names all 323 defects by
`sale_id`, a data-quality score that rose from 97.17% to 99.97%, and a
money bridge that closes to the rupee: **PKR 8,157,367 in, PKR 7,896,159
out — PKR 261,208 (3.20%) was the same sales counted twice.**

## The method (plainly stated)

**Intake:** one file, one row per sale line — `docs/intake_spec.md`
lists the 14 columns, the accepted forms for each (three date formats,
amounts as `Rs. 8,601` or `8,601`, quantities as `2 pcs`), and the
intake checklist that runs before the clock starts.

**Clean:** `src/clean.py` applies the rules in order — exact dedupe
(whole-row identical, first kept), fuzzy dedupe (same order + canonical
product + qty + price + amount + customer, re-typed), standardisation
against the 153-row dictionary (product / category / city), date and
amount parsing, phone reformatting, email blanking — and quarantines
anything it cannot fix honestly: a row with a missing or unparseable
quantity, price or amount, an unparseable date, a spelling the
dictionary does not know, or an amount that is not qty × price is
held back, listed with its reason, and never filled in or guessed.

**Prove:** four SQL audit queries the client keeps
(`01_duplicate_candidates.sql`, `02_standardisation_audit.sql`,
`03_completeness.sql`, `04_before_after_summary.sql`), a 323-row defect
register naming every defect by `sale_id`, and a verification suite
(`src/checks.py`) that independently recomputes the whole clean from
the raw file and compares it with the database, the workbook
(recalculated in LibreOffice), the report PDF and the summary JSON.

**Limits, stated upfront:** this is SAMPLE data — a fictional store,
Jan–Jun 2026 sales only, and the defect mix here is the set this
sample was built to show (40 product spellings, 35 amounts as text,
35 phone formats, 30 category variants, 30 date formats, 30 quantities
as text, 30 whitespace, 25 city variants, 25 exact duplicates, 15
invalid emails, 10 fuzzy duplicates, 10 missing qty/price, 8 returns).
A real file has its own tables and its own defect mix; the scripts
take the client's file as input and the dictionary grows with it. The
pack never invents a sale, an amount, a quantity or an email — a
missing value is reported as missing, not filled in.

## What is inside

| File | What it does |
|---|---|
| `outputs/data_cleansing_before_after_report_SAMPLE.pdf` | The deliverable: 3-page before/after report — the result, the monthly table, the defect classes, the DQ scores, quarantine + returns, next steps |
| `outputs/data_cleansing_service_workbook_SAMPLE.xlsx` | The deliverable: Summary (live KPIs, MAXIFS/MINIFS/AGGREGATE) + Before vs After + Defect Register (323 rows) + Dictionary (153 rows) + Quarantine (10 rows) + Data Dictionary |
| `outputs/cleaned_sales_SAMPLE.csv` | The deliverable: the clean file — 790 lines, canonical spellings, ISO dates, plain numbers |
| `outputs/defects.csv` | One row per defect: class, `sale_id`, month, field, raw → clean, action, revenue impact |
| `outputs/cleaning_decisions.csv` | The audit trail: the same register with a decision number |
| `outputs/before_after_summary.json` | Machine-readable headline numbers |
| `data/standardisation_dictionary.csv` | The reusable dictionary: 153 rows, every messy spelling → canonical value |
| `docs/intake_spec.md` | What the client sends, the 8 cleaning rules, the intake checklist |
| `docs/standardisation_dictionary.md` | The dictionary as a readable document |
| `data/raw/messy_sales_SAMPLE.csv` (835 lines) | The file as received, Jan–Jun 2026 |
| `data/raw/data_manifest.json` | Counts + the planted-defect list the checks verify against |

## The numbers (computed, not typed)

- **835 rows in → 790 clean · 35 duplicates removed (25 exact + 10 fuzzy) · 10 quarantined**
- **Revenue PKR 8,157,367 → PKR 7,896,159 — PKR 261,208 (3.20%) removed with the duplicates; the bridge closes to the rupee**
- **Data-quality score 97.17% → 99.97%** — completeness 99.79% → 99.86% (the 15 blank emails stay blank), validity 97.11% → 100%, consistency 95.96% → 100%, uniqueness 95.81% → 100%
- **Worst month January −5.79%** (the most re-typed sales); best month March −1.52%; average monthly removed 3.05%
- **8 returns kept, PKR −138,760** — deleting them would have overstated revenue by that much
- **15 blank emails stay blank** — the pack never invents a customer's email
- **25 products, 5 categories, 5 cities, 3 channels** in the clean file

## How to run

```bash
pip install -r requirements.txt
python3 src/generate_data.py   # rebuilds data/raw/*.csv + manifest (seed 35)
python3 src/load_data.py       # schema + staging + audit tables
python3 src/clean.py           # dedupe + standardise + quarantine + outputs
python3 src/build_charts.py    # 3 charts
python3 src/build_workbook.py  # live-formula workbook
python3 src/build_report.py    # 3-page before/after PDF
python3 src/checks.py          # verification suite — 216 checks, must be 0 failures
```
