# Public sample note fill (accepted facts, full output path)

Measured on **train and dev deals ONLY** using accepted facts from `eval/gold/verified/` (answer key: **AI review, not a bank person**) plus public regulatory policy verdicts (`public_regulatory.yaml` / `public_regulatory_sme.yaml`). Never uses `SEALED_W5`, `eval/gold/verified_holdout_w5/`, reserve documents, or `bank_package/`.
One **SYNTHETIC** SME-shaped deal is included at the bottom as a stress case.
Blank reviewer/recommendation sections (`Proposed By and Checked By`, `Recommendation Fields`, `Current Exposure Summary`, `Proposal`) do not count as filled.

**Deals reaching >= 90%, all sections counted:** 0 / 13 train/dev deals.
**Deals reaching >= 90%, human-only sections left out of the denominator:** 5 / 13.

| Deal | Filled | All sections | Fill | Fill without human-only | Empty (human-only) | Empty (missing source/template data) |
|---|---:|---:|---:|---:|---|---|
| Tonbo RHP (train) | 20 | 24 | 83.3% | 100.0% | Current Exposure Summary, Proposal, Proposed By and Checked By, Recommendation Fields | none |
| HDB DRHP (train) | 19 | 24 | 79.2% | 95.0% | Current Exposure Summary, Proposal, Proposed By and Checked By, Recommendation Fields | Valuation and Peer Comparison |
| Encube DRHP (train) | 17 | 24 | 70.8% | 85.0% | Current Exposure Summary, Proposal, Proposed By and Checked By, Recommendation Fields | Key Business Strategies, Valuation and Peer Comparison, Other Directors |
| IflFinance_DRHP_SEBI (dev) | 17 | 24 | 70.8% | 85.0% | Current Exposure Summary, Proposal, Proposed By and Checked By, Recommendation Fields | Promoter Background, Financial Analysis, Other Directors |
| NexaDefenceIndia_DRHP_NSE_Emerge (dev) | 16 | 21 | 76.2% | 94.1% | Current Exposure Summary, Proposal, Proposed By and Checked By, Recommendation Fields | Valuation and Peer Comparison |
| VaibhavVyapaar_DRHP_NSE_Emerge (dev) | 13 | 21 | 61.9% | 76.5% | Current Exposure Summary, Proposal, Proposed By and Checked By, Recommendation Fields | Financial Analysis, Key Business Strategies, Strengths, Valuation and Peer Comparison |
| ConceptiaTechnologies_DRHP_NSE_Emerge (dev) | 15 | 21 | 71.4% | 88.2% | Current Exposure Summary, Proposal, Proposed By and Checked By, Recommendation Fields | Key Business Strategies, Valuation and Peer Comparison |
| QualianceInternational_DRHP_NSE_Emerge (dev) | 13 | 21 | 61.9% | 76.5% | Current Exposure Summary, Proposal, Proposed By and Checked By, Recommendation Fields | Promoter Background, Strengths, Valuation and Peer Comparison, Other Directors |
| KkEmulsions_DRHP_NSE_Emerge (dev) | 16 | 24 | 66.7% | 80.0% | Current Exposure Summary, Proposal, Proposed By and Checked By, Recommendation Fields | Issue Details, Key Business Strategies, Strengths, Valuation and Peer Comparison |
| TrenzetInfra_DRHP_SEBI (dev) | 18 | 24 | 75.0% | 90.0% | Current Exposure Summary, Proposal, Proposed By and Checked By, Recommendation Fields | Issue Details, Valuation and Peer Comparison |
| RkbGlobal_DRHP_SEBI (dev) | 17 | 24 | 70.8% | 85.0% | Current Exposure Summary, Proposal, Proposed By and Checked By, Recommendation Fields | Issue Details, Financial Analysis, Valuation and Peer Comparison |
| SkyAlloysAndPower_DRHP_SEBI (dev) | 18 | 24 | 75.0% | 90.0% | Current Exposure Summary, Proposal, Proposed By and Checked By, Recommendation Fields | Key Business Strategies, Valuation and Peer Comparison |
| RenfraEnergyIndia_DRHP_SEBI (dev) | 15 | 24 | 62.5% | 75.0% | Current Exposure Summary, Proposal, Proposed By and Checked By, Recommendation Fields | Issue Details, Key Business Strategies, Strengths, Valuation and Peer Comparison, Other Directors |
| SYNTHETIC SME stress case | 7 | 21 | 33.3% | 41.2% | Current Exposure Summary, Proposal, Proposed By and Checked By, Recommendation Fields | Promoter Background, Financial Analysis, Business Overview, Key Business Strategies, Strengths, Risks, Anchor Assessment, Valuation and Peer Comparison, Other Directors, Shareholding |

## Why the result is below 90%

Target 5 (>= 90% of note sections filled) is **not met** on the train/dev deals using the 25-field answer key + public regulatory pack. What blocks it:
1. **Human-only sections (4 of 24 mainboard / 4 of 21 SME sections = ~16.7%–19.0% ceiling):** `Current Exposure Summary`, `Proposal`, `Proposed By and Checked By`, and `Recommendation Fields` require a human reviewer/bank input and stay empty by design (capped at 20/24 = 83.3% mainboard and 17/21 = 81.0% SME even if every data section is filled).
2. **Narrative sections are extractive only:** Business Overview, Key Business Strategies, Strengths, Promoter Background, Credit Rating, Anchor Assessment, Valuation and Peer Comparison, Shareholding, Financial Analysis and Other Directors are filled only with the document's own sentences, quoted verbatim with the page and labelled AI-draft. When no matching section is found they show "Not available"; nothing is generated.
3. **Issue Details** is empty where the cover prints only [●] amounts.
Regulatory Limits now fills from the public regulation rules (PUB.*), and Key Financial Numbers no longer goes empty when a stub-period date is present (both fixed in wave 7).
Year columns follow the document's latest full year (for example FY24/FY23/FY22 on an older filing), not a fixed FY26/FY25/FY24.
