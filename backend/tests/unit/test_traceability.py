"""Unit tests for P0.4 TRACEABILITY.md generator."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.unit
def test_gen_traceability_outputs_requirement_ids() -> None:
    """Running gen_traceability.py must generate docs/TRACEABILITY.md with requirement IDs."""
    proc = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "gen_traceability.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    out = ROOT / "docs" / "TRACEABILITY.md"
    assert out.is_file()
    content = out.read_text(encoding="utf-8")
    assert "FR-IN-01" in content
    assert "BR-04" in content
    assert "AC-IN-1" in content
