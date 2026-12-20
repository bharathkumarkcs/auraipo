"""Keep organiser and bank material out of Git.

Usage:
    python tools/confidential_guard.py            # check tracked files
    python tools/confidential_guard.py --history  # also check every commit ever made

Fails when a tracked file sits in a private folder, is a new office or PDF file that is not in
`tools/confidential_allowlist.txt`, or contains a marker phrase that only organiser documents
carry. Exit code 0 means clean.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWLIST = ROOT / "tools" / "confidential_allowlist.txt"
SELF = "tools/confidential_guard.py"

PRIVATE_PREFIXES = ("bank_package/", "policy/packs/local/", "eval/scoring/local/")
DOCUMENT_SUFFIXES = (".pdf", ".pptx", ".docx", ".xlsx", ".xls", ".doc", ".ppt")
TEXT_SUFFIXES = (
    ".md",
    ".py",
    ".yaml",
    ".yml",
    ".json",
    ".txt",
    ".csv",
    ".ts",
    ".tsx",
    ".mjs",
)
MAX_TEXT_BYTES = 2_000_000

# Phrases that appear only inside organiser documents. Built from parts so this file never
# contains them whole.
MARKERS = (
    "AU Bank " + "Investment Policy",
    "Capital Market Limits " + "and Exposure",
    "Treasury Front " + "Office",
)


def git(*args: str) -> str:
    done = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return done.stdout


def load_allowlist() -> set[str]:
    if not ALLOWLIST.is_file():
        return set()
    return {
        line.strip()
        for line in ALLOWLIST.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }


def forbidden_paths(paths: Iterable[str], allow: set[str]) -> list[str]:
    """Paths that must not be tracked: private folders and unlisted office or PDF files."""
    found = []
    for path in paths:
        if path.startswith(PRIVATE_PREFIXES):
            found.append(f"{path} (private folder)")
        elif path.lower().endswith(DOCUMENT_SUFFIXES) and path not in allow:
            found.append(f"{path} (office or PDF file not on the allowlist)")
    return found


def marker_hits(text: str) -> list[str]:
    lowered = text.lower()
    return [marker for marker in MARKERS if marker.lower() in lowered]


def scan_tracked(allow: set[str]) -> list[str]:
    paths = [line for line in git("ls-files").splitlines() if line]
    problems = forbidden_paths(paths, allow)
    for path in paths:
        if path == SELF or not path.lower().endswith(TEXT_SUFFIXES):
            continue
        file = ROOT / path
        if not file.is_file() or file.stat().st_size > MAX_TEXT_BYTES:
            continue
        for marker in marker_hits(file.read_text(encoding="utf-8", errors="ignore")):
            problems.append(f"{path} (contains organiser marker '{marker}')")
    return problems


def scan_history(allow: set[str]) -> list[str]:
    added = git(
        "log", "--all", "--diff-filter=A", "--name-only", "--format="
    ).splitlines()
    problems = [
        f"history: {item}" for item in forbidden_paths(sorted(set(added)), allow)
    ]
    for marker in MARKERS:
        commits = git("log", "--all", "-S" + marker, "--format=%h").split()
        if commits:
            problems.append(
                f"history: marker '{marker}' in commits {', '.join(commits[:5])}"
            )
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description="Keep organiser material out of Git")
    parser.add_argument("--history", action="store_true", help="also scan every commit")
    args = parser.parse_args()
    allow = load_allowlist()
    problems = scan_tracked(allow)
    if args.history:
        problems += scan_history(allow)
    for problem in problems:
        print(f"FOUND  {problem}")
    print("CLEAN" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
