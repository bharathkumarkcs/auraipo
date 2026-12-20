from __future__ import annotations

import sys
from importlib import import_module
from pathlib import Path

from docx import Document
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

sample_outputs = import_module("eval.scoring.build_sample_outputs")
FILE_STAMP = sample_outputs.FILE_STAMP
STAMP = sample_outputs.STAMP
build_samples = sample_outputs.build_samples


def test_four_synthetic_tonbo_candidate_samples_are_stamped() -> None:
    paths = build_samples()

    assert len(paths) == 4
    assert all(FILE_STAMP in path.name for path in paths)
    working = load_workbook(paths[0], data_only=True)
    note_text = "\n".join(paragraph.text for paragraph in Document(paths[1]).paragraphs)
    exceptions = load_workbook(paths[2], data_only=True)
    audit = load_workbook(paths[3], data_only=True)
    try:
        assert working["Summary"]["A1"].value == STAMP
        assert STAMP in note_text
        assert exceptions["Exceptions"]["B1"].value == STAMP
        audit_sheet = audit["Audit Export"]
        assert audit_sheet["J1"].value == STAMP
        assert audit_sheet["C2"].value == "SYNTHETIC 10"
        assert audit_sheet["D2"].value == "SYNTHETIC 12"
        assert audit_sheet["F2"].value == "Corrected a synthetic sample value"
    finally:
        working.close()
        exceptions.close()
        audit.close()
