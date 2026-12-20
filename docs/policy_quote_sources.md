# Public Policy Quote Sources (5 Previously Unlocated Clauses)

Every entry below was verified against the downloaded official primary text (TLS verification ON).
No policy pack files were edited; any automated matcher or register updates are requested in `docs/build_status/OPEN_ITEMS.md`.

## Downloaded official source files

| Document ID | Title | URL | SHA-256 |
|---|---|---|---|
| `ICDR` | SEBI (Issue of Capital and Disclosure Requirements) Regulations, 2018 (consolidated) | https://www.sebi.gov.in/sebi_data/attachdocs/mar-2026/1774592300989.pdf | `98b627709b65f174f9b86b44d725bf5d0c43da79b80a704cf22ea48c6755bcf6` |
| `SCRR` | Securities Contracts (Regulation) Rules, 1957 (consolidated copy hosted by SEBI) | https://www.sebi.gov.in/sebi_data/attachdocs/mar-2026/1774870117708.pdf | `aeeb479e27e3134cf2b8975951f44f67d3e4582d41ff1417a5117e2205f1b709` |
| `RBI_CRM` | RBI (Commercial Banks – Concentration Risk Management) Directions, 2025 | https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=13152 | `23e8c7eadf6e7e202d3946252f52fd456d44c70acd98a71dfe3267563bd358af` |

## Quote verification results

| Source ID | Document & Clause | Official quote (short excerpt) | Match status | Notes |
|---|---|---|---|---|
| `PUB.ICDR.R16_1` | `ICDR` Regulation 16(1)(a) & (b) (pp. 28–29) | `"...shall be locked-in for a period of 54[eighteen months from the date of allotment in the initial public offer:] ... b) promoters’ holding in excess of minimum promoters’ contribution shall be locked-in for a period of 56[six months] from the date of allotment in the initial public offer."` | **matched** | Words match; PDF text embeds inline amendment footnote numbers (`54[`, `56[`), which caused automated exact-substring matching to miss it. |
| `PUB.ICDR.R267_2` | `ICDR` Regulation 267(2) and proviso (p. 199) | `"(2) The minimum application size shall be 489[two lots] per application490[:] 491[Provided that the minimum application size shall be above ₹2 lakhs.]"` | **matched** | Words match; PDF text embeds inline amendment footnote numbers (`489[`, `490[:]`, `491[`). |
| `PUB.SCRR.R19_2_B` | `SCRR` Rule 19(2)(b)(i) to (ii) (pp. 15–16) | `"...if the post issue capital of the company calculated at offer price is less than or equal to one thousand six hundred crore rupees; (ii) at least such percentage of each class or kind of equity shares or debentures convertible into equity shares issued by the company equivalent to the value of four hundred crore rupees, if the post issue capital of the company calculated at offer price is more than one thousand six hundred crore rupees but less than or equal to four thousand crore rupees;"` | **matched** | Exact match in `SCRR.pdf` pp. 15–16. |
| `PUB.RBI.CRM.P4_3` | `RBI_CRM` Paragraph 4(3) | `'"Eligible capital base" means the effective amount of Tier 1 capital fulfilling the criteria defined in the Reserve Bank of India (Commercial Banks – Prudential Norms on Capital Adequacy) Directions, 2025, as per the last audited balance sheet.'` | **matched** | Exact match in `RBI_CRM.html` (SHA-256 recorded above). |
| `PUB.RBI.CRM.P49` | `RBI_CRM` Paragraph 49 | `"The exposure value of straight debt instruments and equities shall be equal to the market value of the exposure as provided in the Reserve Bank of India (Commercial Banks – Classification, Valuation and Operation of Investment Portfolio) Directions, 2025."` | **matched** | Exact match in `RBI_CRM.html` (SHA-256 recorded above). |
