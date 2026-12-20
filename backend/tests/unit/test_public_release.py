"""P15: public release check and single-commit public branch, on a temporary repository."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
TOOLS = (
    "public_release_check.py",
    "confidential_guard.py",
    "secret_scan.py",
)
GIT_ENV = {
    "GIT_AUTHOR_NAME": "Synthetic Builder",
    "GIT_AUTHOR_EMAIL": "builder@example.com",
    "GIT_COMMITTER_NAME": "Synthetic Builder",
    "GIT_COMMITTER_EMAIL": "builder@example.com",
}


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        env={**os.environ, **GIT_ENV},
        check=True,
    )
    return done.stdout.strip()


def _run(root: Path, tool: str, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, **GIT_ENV}
    env.pop("AURA_RELEASE_PRIVATE_NAMES", None)
    env.pop("BANK_PACKAGE_DIR", None)
    return subprocess.run(
        [sys.executable, str(root / "tools" / tool), *args],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=False,
    )


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    if shutil.which("git") is None:
        pytest.skip("git not available")
    root = tmp_path / "release_repo"
    (root / "tools").mkdir(parents=True)
    for name in TOOLS:
        shutil.copy2(REPO / "tools" / name, root / "tools" / name)
    (root / "README.md").write_text(
        "# Synthetic\n\n## What it is\n\nA test.\n\n## How to run\n\nNothing.\n\n"
        "## Limits\n\nNone.\n",
        encoding="utf-8",
    )
    (root / "datasets").mkdir()
    (root / "datasets" / "table.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (root / ".gitignore").write_text("reports/\n", encoding="utf-8")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "Synthetic start")
    return root


@pytest.mark.unit
def test_non_blocking_finding_is_listed_and_passes(repo: Path) -> None:
    done = _run(repo, "public_release_check.py", "--quiet")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "public-release: OK" in done.stdout
    report = (repo / "reports" / "public_release.md").read_text(encoding="utf-8")
    assert "NO BLOCKING FINDINGS" in report
    assert "`datasets/table.csv`" in report  # organiser-origin file listed, not blocking


@pytest.mark.unit
def test_blocking_findings_fail_the_check(repo: Path) -> None:
    address = "someone" + "@" + "gmail.com"  # built from parts: this file stays clean itself
    (repo / "docs").mkdir()
    (repo / "docs" / "note.md").write_text(
        f"Written on 2026-01-02 by {address}\n", encoding="utf-8"
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "Add a dated note")
    done = _run(repo, "public_release_check.py")
    assert done.returncode == 1
    assert "BLOCKING  dates: docs/note.md" in done.stdout
    assert "BLOCKING  people: docs/note.md:1 s***@gmail.com" in done.stdout
    report = (repo / "reports" / "public_release.md").read_text(encoding="utf-8")
    assert address not in report  # addresses are masked in the report


@pytest.mark.unit
def test_listed_private_name_blocks(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (repo / "notes.md").write_text("Reviewed by Synthetica Person.\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "Add notes")
    env = {**os.environ, **GIT_ENV, "AURA_RELEASE_PRIVATE_NAMES": "Synthetica Person"}
    done = subprocess.run(
        [sys.executable, str(repo / "tools" / "public_release_check.py"), "--quiet"],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=False,
    )
    assert done.returncode == 1
    report = (repo / "reports" / "public_release.md").read_text(encoding="utf-8")
    assert "Synthetica Person" not in report  # the name itself is never written out


@pytest.mark.unit
def test_financial_figures_do_not_trigger_aadhaar_false_positive(repo: Path) -> None:
    (repo / "reports" / "bench").mkdir(parents=True, exist_ok=True)
    (repo / "reports" / "bench" / "predictions_sample.json").write_text(
        '{\n  "quote": "2026 2025 2024 Revenue from Operations '
        '360.08 3,626.48 4,690.80 4,281.89"\n}\n',
        encoding="utf-8",
    )
    (repo / ".gitignore").write_text("", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "Add synthetic prediction report")
    done = _run(repo, "public_release_check.py", "--quiet")
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.unit
def test_real_looking_12_digit_identifier_blocks_release(repo: Path) -> None:
    (repo / "docs").mkdir(exist_ok=True)
    (repo / "docs" / "id_leak.md").write_text(
        "Identifier: " + "2345" + " " + "6789" + " " + "0123\n",
        encoding="utf-8",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "Add identifier leak")
    done = _run(repo, "public_release_check.py")
    assert done.returncode == 1
    assert "BLOCKING  secrets: docs/id_leak.md:1 aadhaar_like" in done.stdout
