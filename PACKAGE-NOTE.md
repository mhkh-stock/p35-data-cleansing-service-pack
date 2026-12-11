# P35 — Package Note (Fiverr-ready)

**Gig title:** I will clean your messy sales file every month — clean data back, with a before/after report

**What the client gets:** a repeatable data-cleansing service for the
file they already have: send the messy sales file, get back a clean
file (one row per sale, canonical product/category/city spellings,
ISO dates, plain numbers), a 3-page before/after report that proves
what changed (the monthly table, the defect classes, the
data-quality scores, the quarantine list, the next steps), a
live-formula Excel workbook (Summary KPIs + Before vs After + the
full defect register naming every defect by sale ID + the
standardisation dictionary + the quarantine list), the defect
register and the cleaning-decisions audit trail as CSVs, and the
standardisation dictionary itself — the reusable list of every messy
spelling mapped to its canonical value, so next month's file runs
through the same rules unchanged. Under it: a SQLite database built
from their file, four SQL audit queries they keep (duplicate
candidates, standardisation audit, completeness, before/after
summary), and the data-quality checks as code. Delivered as a GitHub
repo they can re-run themselves on next month's file.

**Honest note (in the repo, stated plainly):** this is a sample
delivery on synthetic data — a fictional general store in Multan,
835 sale lines, Jan–Jun 2026, revenue PKR 8,157,367 as received.
The skill and the service are real, the business is not. The 323
defects in the sample were planted on purpose so the cleaner could
be proven against them: 40 product spellings, 35 amounts as text,
35 phone formats, 30 category variants, 30 date formats, 30
quantities as text, 30 whitespace, 25 city variants, 25 exact
duplicates, 15 invalid emails, 10 fuzzy duplicates, 10 missing
qty/price, 8 returns. The pack re-found exactly those 323 — no more,
no fewer — removed 35 duplicate lines (PKR 261,208, 3.20% of
revenue, was the same sales counted twice), quarantined 10 rows
instead of inventing their missing quantities, kept 8 returns
(PKR −138,760) instead of deleting them, left 15 blank emails blank,
and lifted the data-quality score from 97.17% to 99.97%.

## Tiers (Hashir's band)

| Tier | Price | Delivery | Includes |
|---|---|---|---|
| Basic | $20 | 2 days | One messy file cleaned: the clean file + the 3-page before/after report + the defect register by class, as a live-formula Excel workbook + PDF |
| Standard | $65 | 4 days | Everything in Basic + the SQLite database built from their file, the four SQL audit queries (duplicate candidates, standardisation audit, completeness, before/after summary), the standardisation dictionary (every messy spelling → canonical value), the cleaning-decisions audit trail, the three charts, the data-quality checks as code |
| Premium | $140 | 6 days | Everything in Standard + the service set up as a monthly re-run (the pack configured for their file's columns + a dictionary seeded from their own spellings, so next month's file cleans with one command), a one-page handover note for their team on how to send the next file, 1 revision round |

**What's NOT included:** the client's data itself (this service
cleans the file they share — a sample of it is enough to start);
fixing their source system (this service cleans the file and names
every defect — the shop's own process fixes the typos at the till);
an audit verdict on whether the data is trustworthy (that is the
companion audit, P13); a one-off clean with no re-run (that is P2);
accounting or tax advice (this service reports revenue as the files
state it — the books stay with their accountant).

**Delivery time note:** counts from the day the client shares the
messy file, not from order placement.

**Proof this service works:** this repo's SAMPLE — 835 rows in, 790
clean, 35 duplicates removed, 10 quarantined, 323 defects found and
every one named by sale_id, revenue PKR 8,157,367 → PKR 7,896,159
with the PKR 261,208 bridge closing to the rupee, DQ score 97.17% →
99.97%, worst month January −5.79% and best month March −1.52%,
8 returns kept at PKR −138,760, 15 blank emails left blank, a
verified 3-page before/after PDF, a workbook whose formulas were
recalculated in LibreOffice with zero error values (including the
MAXIFS/MINIFS/AGGREGATE lookups), and a full verification suite
passing (216 checks).
