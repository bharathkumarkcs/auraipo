# Gold page check: bid dates and face value (Tonbo RHP)

Gold file (not edited): `eval/gold/tonbo_rhp_gold_draft.csv`, status DRAFT_UNVERIFIED for every row.
Method: for each gold row, the gold `quote` was searched (whitespace and case ignored) in the text layer of
every page of `Tonbo_RHP_2026-10_BSE.pdf` (pypdfium2). Pages below are **0-based** (`pdf_page_index0`);
the gold's `pdf_page_1based` is always index + 1.

| Gold id | Key | Gold page (0-based / 1-based / printed) | Quote on gold page? | Other pages with the quote | Verdict |
| --- | --- | --- | --- | --- | --- |
| TON-201 | issue.anchor_bidding_date | 1 / 2 / none | yes | 2, 7, 477 | agrees |
| TON-202 | issue.bid_open_date | 1 / 2 / none | yes | 2, 9, 15, 457, 476, 477, 509, 530 | agrees |
| TON-203 | issue.bid_close_date | 1 / 2 / none | yes | 2, 9, 477 | agrees |
| TON-204 | issue.upi_mandate_end | 1 / 2 / none | yes | 2, 477 | agrees |
| TON-196 | issue.face_value | 88 / 89 / 84 | yes | 33 pages in all (0, 2, 7 to 15, 24, 107, 110, ...) | agrees |
| TON-195 | issue.ofs_shares (same page as face value) | 88 / 89 / 84 | yes | 482 | agrees |

**Disagreements found: none.** Every gold quote is present in the text of its gold page.

Quotes from the real text:
- Page 1: "BID/OFFER PERIOD ANCHOR INVESTOR BIDDING DATE Wednesday, October 14, 2026 BID/OFFER OPENS ON Thursday, October 15, 2026 BID/OFFER CLOSES ON(1) Monday, October 19, 2026 (1) UPI mandate end time and date shall be at 5:00 pm on the Bid/Offer Closing Date."
- Page 88: "The Offer comprises: Offer for Sale (2) Up to 12,174,046 Equity Shares of face value of ₹2 each, aggregating to ₹[●] million which includes: Employee Reser..."

## Correction to my earlier note
My P3.2 facts report said the draft gold's page numbers for the bid dates and face value "look off".
That was wrong. My extractor takes the **first** page that matches its rule, which is page index 2 for the
bid dates (the "BID/OFFER PROGRAMME" table; the cover page 1 carries the same dates) and page index 7 for the
face value (definitions). Those are valid pages too, but they are not the gold's page. Values agree in all cases.
The difference is a choice of "which page to cite", not a gold error. Whether the evidence page should be the cover, the programme table or the Offer-structure page is a
decision for the integrator (UNSURE). The gold's printed page for index 1 is empty, which matches the page
label check (pages 0 to 4 carry no printed number).

Status: UNSURE for anything beyond these six rows; the rest of the gold pages were not checked here.
