"""P3.2 on the real Tonbo RHP pages 91 to 94 against the DRAFT gold file (unverified).

Regression guard only: the gold file is an unverified draft and the label rules were written with
sight of these labels, so this is not an accuracy claim. Skips when the PDF or gold file is absent.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
GOLD = ROOT / "eval" / "gold" / "tonbo_rhp_gold_draft.csv"
PDF = ROOT / "samples" / "tonbo_imaging" / "Tonbo_RHP_2026-10_BSE.pdf"
pytestmark = pytest.mark.skipif(
    not (GOLD.is_file() and PDF.is_file()), reason="draft gold or Tonbo RHP not present"
)


@pytest.mark.module
def test_extractor_matches_every_draft_gold_value_on_pages_91_to_94() -> None:
    sys.path.insert(0, str(ROOT / "eval" / "extract"))
    import score_financials as sf
    from app.extract.financials import extract_financials
    from app.extract.scoring import score

    gold = sf.load_gold(GOLD)
    result = extract_financials(sf.read_pages(PDF, sf.PAGES))
    scored = score(gold, result.candidates)

    assert scored.total == 176
    assert scored.hits == 176, [(m.key, str(m.period_end), m.reason) for m in scored.misses]
