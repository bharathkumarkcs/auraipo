"""P2.4: computed printed-page labels against 50 pages whose footers were read from rendered images.

The readings in eval/reading/label_gold_50.json were made by the AI from rendered header and footer
strips, not by a human. Pages with no printed footer number are reported, not counted as hits.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from app.reading.labels import vote_labels
from app.reading.pdf import PdfFile

ROOT = Path(__file__).resolve().parents[4]
PDF = ROOT / "samples" / "tonbo_imaging" / "Tonbo_RHP_2026-10_BSE.pdf"
GOLD = ROOT / "eval" / "reading" / "label_gold_50.json"
pytestmark = pytest.mark.skipif(not PDF.is_file(), reason="Tonbo RHP not present")


@pytest.mark.unit
def test_labels_match_50_checked_pages() -> None:
    gold = json.loads(GOLD.read_text(encoding="utf-8"))["pages"]
    with PdfFile(PDF) as pdf:
        texts = pdf.all_text()
        edges = [pdf.edges(i) for i in range(len(pdf))]
    labels = vote_labels(texts, edges).labels

    printed = {int(k): v for k, v in gold.items() if v != "NO_PRINTED_LABEL"}
    hits = [i for i, v in printed.items() if labels[i] == v]
    assert len(gold) == 50
    assert len(printed) == 45 and len(hits) == 45
