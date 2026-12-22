"""Unit tests for P0.3 governance gates (licence gate and no-float lint)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.unit
def test_licence_gate_fails_on_pymupdf(tmp_path: Path) -> None:
    """Adding PyMuPDF to a lock file must cause licence_gate.py to fail."""
    bad_lock = tmp_path / "requirements.lock"
    bad_lock.write_text("fastapi==0.115.0\nPyMuPDF==1.24.0\n", encoding="utf-8")

    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools" / "licence_gate.py"),
            "--lock-file",
            str(bad_lock),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode != 0
    assert "pymupdf" in (proc.stdout + proc.stderr).lower()


@pytest.mark.unit
def test_licence_gate_fails_on_mineru_and_docxtpl(tmp_path: Path) -> None:
    """Banned packages MinerU and docxtpl must also fail the licence gate."""
    for pkg in ("mineru==0.1.0", "docxtpl==0.18.0"):
        bad_lock = tmp_path / "requirements.lock"
        bad_lock.write_text(f"{pkg}\n", encoding="utf-8")
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT / "tools" / "licence_gate.py"),
                "--lock-file",
                str(bad_lock),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode != 0


@pytest.mark.unit
def test_no_float_lint_detects_float_and_round(tmp_path: Path) -> None:
    """AST no-float lint must catch float literals, float(), and round()."""
    bad_dir = tmp_path / "calc"
    bad_dir.mkdir()
    (bad_dir / "bad.py").write_text("x = 1.5\ny = round(10, 2)\n", encoding="utf-8")

    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools" / "no_float_lint.py"),
            "--paths",
            str(bad_dir),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode != 0
    assert "float" in (proc.stdout + proc.stderr).lower()


@pytest.mark.unit
def test_no_float_lint_passes_decimal(tmp_path: Path) -> None:
    """AST no-float lint must pass clean Decimal code."""
    good_dir = tmp_path / "calc"
    good_dir.mkdir()
    (good_dir / "good.py").write_text(
        'from decimal import Decimal\nx = Decimal("1.50")\n',
        encoding="utf-8",
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools" / "no_float_lint.py"),
            "--paths",
            str(good_dir),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0


def _float_lint(target: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "tools" / "no_float_lint.py"), "--paths", str(target)],
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.unit
def test_no_float_lint_layout_marker_allows_page_sizes(tmp_path: Path) -> None:
    """A layout-only renderer may use float page sizes and font points."""
    layout = tmp_path / "render.py"
    layout.write_text(
        "# no-float-lint: layout-only\nmargin: float = 1.8\nfont = 9.5\n", encoding="utf-8"
    )
    assert _float_lint(layout).returncode == 0


@pytest.mark.unit
def test_no_float_lint_layout_marker_still_blocks_conversions(tmp_path: Path) -> None:
    """The layout marker never allows float() or round(), so money cannot become a float."""
    layout = tmp_path / "render.py"
    layout.write_text(
        "# no-float-lint: layout-only\nx = float('1.5')\ny = round(2, 1)\n", encoding="utf-8"
    )
    proc = _float_lint(layout)
    assert proc.returncode != 0
    assert "float()" in proc.stderr
    assert "round()" in proc.stderr
