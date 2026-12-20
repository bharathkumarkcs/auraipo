import json

import pytest
from docx import Document
from eval.scoring.build_real_sample import ROOT, build_real_sample
from openpyxl import load_workbook


def test_public_document_sample_carries_draft_and_provenance() -> None:
    if not list((ROOT / "samples/tonbo_imaging").glob("Tonbo_RHP_*_BSE.pdf")):
        pytest.skip("Public Tonbo PDF absent")
    paths = build_real_sample()
    assert len(paths) == 4
    assert all(path.is_file() for path in paths)
    working = load_workbook(paths[0], read_only=True)
    assert "UNVERIFIED CANDIDATES" in working["Summary"]["A1"].value
    working.close()
    note = Document(paths[1])
    assert any("BRIEF_STATED" in paragraph.text for paragraph in note.paragraphs)
    summary = json.loads(
        (paths[0].parent / "tonbo_real_candidate_draft_summary.json").read_text(encoding="utf-8")
    )
    assert summary["aggregate_status"] == "CONDITIONAL"
    assert summary["sections_populated"] < summary["sections_total"]
    assert summary["unpopulated_sections"]
