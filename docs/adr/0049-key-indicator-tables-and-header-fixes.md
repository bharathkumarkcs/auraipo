# ADR 0049: key-indicator tables, date headers and label variants (generic reader fixes)

Status: accepted.
Context: DEV errors (not company names) came from five general causes: a header split over two lines whose day number was taken for an amount; numeric dates (31-03-2025) and "September* 30, 2025"; "Rupees lakhs" not read as a unit; key-indicator tables (EBITDA, net worth, PAT) never read; and cover blocks (lead managers, registrar, company name) in other layouts.
Decision:
- `table_reader`: a day number inside a date, or after "ended/at/on", is not an amount.
- `periods`: numeric day-month-year dates; a footnote star after the month.
- `units`: currency words "Rupees", "Indian Rupees" before the scale word.
- Pages titled "Key Performance Indicators", "Financial Snapshot" or "Financial Highlights" are read as tables and use the `summary` label rules (ADR 0047). A unit note inside a printed label ("(₹ in Lakhs)", "₹ millions") is not part of the name.
- A row printed "Basic and Diluted" or "Basic/Diluted" carries the diluted figure: it is mapped to `fin.eps_diluted` (the bank field). Earlier the combined row was left unmapped on purpose; the same number is printed for both, so no value is invented.
- Cover facts: issue type "Book Built/Building Issue/Offer"; company name followed by a CIN line or a "(Formerly ...)" line; lead manager blocks under "Details of the Book Running Lead Managers"; registrar header rows with "&"; upper-case names.
Every cause has a synthetic test (tests/unit/reading/test_w4_layouts.py, tests/unit/extract/test_w4_facts.py).
Consequences: more rows are read; precision is measured on DEV and reported next to recall. The scorer compares names without case, punctuation or a "(formerly ...)" note, and lists of names in any order.
