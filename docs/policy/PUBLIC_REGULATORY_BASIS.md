# Public regulatory basis for the policy checks

The bank's own investment policy is not available. Until it is, AURA-IPO can check an IPO
against **public, official rules**. This page lists every rule the public packs check, where it
comes from, and what still needs the bank.

**This is a reference, not the bank's approval.** A pass here only means the public rule is met.
It is not investment advice, and it does not replace the bank's policy.

- Machine-readable sources: `policy/sources/public_regulatory_sources.yaml`
- Packs: `policy/packs/public_regulatory.yaml` (main board), `policy/packs/public_regulatory_sme.yaml` (SME)
- Decision record: `docs/adr/0039-public-regulatory-pack.md`

## Documents used

| Id | Document | Official number | Version read |
|---|---|---|---|
| ICDR | SEBI (Issue of Capital and Disclosure Requirements) Regulations, 2018 | SEBI/LAD-NRO/GN/2018/31 | Consolidated, "Amended upto March 21, 2026" ([PDF](https://www.sebi.gov.in/sebi_data/attachdocs/mar-2026/1774592300989.pdf)) |
| SCRR | Securities Contracts (Regulation) Rules, 1957 | Rules under the SCR Act, 1956 | Consolidated, rule 19(2)(b) as substituted w.e.f. 13-03-2026 ([PDF](https://www.sebi.gov.in/sebi_data/attachdocs/mar-2026/1774870117708.pdf)) |
| RBI_CRM | RBI (Commercial Banks - Concentration Risk Management) Directions, 2025 | RBI/DOR/2025-26/158; DOR.CRE.REC.77/07-03-001/2025-26 | Updated as on October 01, 2026 ([page](https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=13152)) |
| RBI_INV | RBI (Commercial Banks – Classification, Valuation and Operation of Investment Portfolio) Directions, 2025 | RBI/DOR/2025-26/162; DOR.MRG.REC.No.81/00-00-001/2025-26 | Updated as on October 01, 2026 ([page](https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=13148)) |

## Rules checked on the deal's facts

| Check | Limit | Source | Facts used |
|---|---|---|---|
| Price band top vs bottom | cap ≤ 120% of floor | ICDR reg. 29(2) (main), 250(2) (SME) | price band floor and cap |
| Price band spread | cap ≥ 105% of floor | ICDR reg. 29(2) proviso (main); Sch. XIII Part A (7)(b)(i) proviso (SME) | price band floor and cap |
| Smallest application (main board) | one lot worth ₹10,000 to ₹15,000, at floor and at cap | ICDR reg. 47(2) | lot size, price band |
| Smallest application (SME) | two lots above ₹2 lakh (one lot above ₹1 lakh), at the floor | ICDR reg. 267(2) and proviso | lot size, floor |
| Employee discount | at most 10% of the price (tested at the floor, the worst case) | ICDR reg. 30(1)(a) | employee discount, floor |
| Employee quota | at most 5% of post-issue capital | ICDR reg. 33(2)(a) | employee reservation shares, post-issue shares |
| Anchor share | at most 60% of the QIB portion | ICDR reg. 32(3) | anchor share of QIB |
| Anchor bidding day | one day (weekday) before the issue opens; an exchange holiday in between shows as FAIL for a person to check | ICDR Sch. XIII Part A (10)(e) | anchor bid date, open date |
| Minimum offer to the public | six bands by post-issue market cap, tested at floor and at cap | SCRR rule 19(2)(b)(i) to (vii) (applied by ICDR reg. 31) | post-issue shares, price band, fresh and offer-for-sale shares |
| SME operating profit | EBITDA from operations ≥ ₹1 crore in at least 2 of the last 3 years | ICDR reg. 229(6) | profit before tax, finance costs, depreciation, other income |
| IPO entry tests (main board) | a person confirms the RHP's eligibility statement | ICDR reg. 6(1) | reviewer confirmation |

ICDR does not define "operating profit" or "net tangible assets" for regulation 6(1), and 6(2)
is an alternative route. So the tool does not work out that test itself; a person confirms it.

## Rules that need the bank's own figures ("can't check yet")

These limits are set by law and RBI, but they apply to the **bank's** books. A person must enter
the bank's figures (as a percent of the eligible capital base, which is Tier 1 capital, RBI_CRM
para 4(3)). Until then each row shows **Can't check yet: needs the bank's own figures**.

| Check | Limit | Source | Bank figure needed |
|---|---|---|---|
| Statutory shareholding | ≤ 30% of the company's paid-up capital and ≤ 30% of the bank's own paid-up capital and reserves | BR Act s.19(2), restated in RBI_CRM para 96 | `bank.holding_pct_of_issuer_paid_up`, `bank.holding_pct_of_own_capital_reserves` |
| Aggregate capital market exposure | ≤ 40% of eligible capital base | RBI_CRM para 98A(1) | `bank.cme_aggregate_pct_of_ecb` |
| Direct capital market exposure | ≤ 20% of eligible capital base | RBI_CRM para 98A(2) | `bank.cme_direct_pct_of_ecb` |
| Single counterparty | ≤ 20% of eligible capital base | RBI_CRM para 15 | `bank.single_counterparty_pct_of_ecb` |
| Group of connected counterparties | ≤ 25% of eligible capital base | RBI_CRM para 16 | `bank.group_counterparty_pct_of_ecb` |

Why IPO shares count: direct investment in equity is a capital market exposure (RBI_CRM para
95A(1)), and equities count in the large-exposure limits at market value (para 49). Shares
allotted in an IPO are held at fair value through profit and loss unless the bank elects
"available for sale" at first recognition (RBI_INV para 40(1)).

The Board may allow 5% more for a single counterparty in exceptional cases (RBI_CRM para 15).
That is a bank decision, so the check uses 20%.

## Bank choices that stay TO_BE_MAPPED

No regulation sets these. They show **Can't check yet: the bank has not given its own limit**:
minimum credit rating, minimum market cap, stop-loss trigger, issuer limit, annual limit, and
sector or group concentration. No "industry practice" values are used.

## Researched but not checked

- **Listing in T+3** (SEBI circular SEBI/HO/CFD/TPD1/CIR/P/2023/140): the circular page could
  not be read to verify its words, and no deal fact holds the listing date.
- **QIB / NII / retail split** (ICDR reg. 32(1) and 32(2)): depends on the 6(1) or 6(2) route,
  which no fact records yet.
- **Minimum promoters' contribution** (ICDR reg. 14): provisos let others fill a shortfall and
  remove it when there is no identifiable promoter, so a plain percent test would mislead.
- **Sector limits**: the RBI Directions leave sector limits to each bank's Board.

## Keeping it current

Each source entry says which consolidated version it was read from. When SEBI or RBI amend a cited
clause, update the quote and note in the source register; the tests fail if an entry is
incomplete or a rule cites an id that does not exist.
