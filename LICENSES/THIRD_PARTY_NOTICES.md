# Third-party notices

This kit bundles material from the sources below. Each keeps its own licence. Where a licence file exists it is included next to the material (and copied into this folder for reference). Keep these notices when you copy any of it into another repository.

## Bundled under MIT (licence files included)

| Material | Source repository | Location in kit | Licence file |
| --- | --- | --- | --- |
| footnote | `prutxvi/footnote` | `reference_code/footnote/` | `reference_code/footnote/LICENSE` |
| credit-memo-workbench | `ahmedshahrukhali/credit-memo-workbench` | `reference_code/credit-memo-workbench/` | `reference_code/credit-memo-workbench/LICENSE` |
| agentic-financial-planner-lab | `jman4162/agentic-financial-planner-lab` | `reference_code/agentic-financial-planner-lab/` | `reference_code/agentic-financial-planner-lab/LICENSE` |
| ai-due-diligence-analyst | `Tanzil-Ali-Rizvi/ai-due-diligence-analyst` | `reference_code/ai-due-diligence-analyst/` | `reference_code/ai-due-diligence-analyst/LICENSE` |
| ai-ipo-research-analyst (code, and processed offer-document data) | `SunitSinghDhaliwal/ai-ipo-research-analyst` | `reference_code/ai-ipo-research-analyst/`, `datasets/offer_documents_processed/`, `datasets/offer_documents_eval_sets/` | `reference_code/ai-ipo-research-analyst/LICENSE` |
| LLM_table2db (code; the budget PDFs are separate) | `xKDR/LLM_table2db` | `reference_code/LLM_table2db/` | `reference_code/LLM_table2db/LICENSE` |
| FinQA (dev and test splits, scoring code) | `czyssrs/FinQA` | `datasets/finqa/` | `datasets/finqa/LICENSE` |
| TAT-QA (dev and test_gold splits, scoring code; data licence CC BY 4.0 per its README) | `NExTplusplus/TAT-QA` | `datasets/tatqa/` | `datasets/tatqa/LICENSE` |

The reviewed code was read, not run, and has not been security-tested. Use it as reference; adapt only what Annex K lists, with tests.

## Public documents

Offer documents, announcements and abridged prospectuses in `samples/` and the Karnataka budget volumes in `datasets/stress_tests/` are public documents obtained from SEBI, NSE, BSE, lead manager and government websites. The source URL and retrieval date of each is in `samples/MANIFEST.json`. Check the terms of use of each host before sharing outside the team. They are included for software testing only.

## Not bundled (licence reasons)

Thirteen reviewed repositories have no licence file, FinLongDocQA is non-commercial and financebench states no licence. They are listed with their pinned commits in `tools/reference_repos.json` and are fetched, not redistributed.
