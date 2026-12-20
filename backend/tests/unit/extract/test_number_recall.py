"""Number-recall gate on the real financial pages (digit level, Reader A rows vs word boxes)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
SCRIPT = ROOT / "eval" / "extract" / "number_recall.py"
PDF = ROOT / "samples" / "tonbo_imaging" / "Tonbo_RHP_2026-10_BSE.pdf"
pytestmark = pytest.mark.skipif(not PDF.is_file(), reason="Tonbo RHP not present")


@pytest.mark.module
def test_number_recall_meets_the_acceptance_mark_on_the_benchmark_pages() -> None:
    spec = importlib.util.spec_from_file_location("number_recall", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    result = module.run()

    assert result["gate"] == "PASS", result["misses"]
    assert result["printed_digits"] > 1500
    assert result["misses"] == []
