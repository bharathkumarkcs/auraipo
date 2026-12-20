"""Check whether the tracked tree could be published (P15).

Usage:
    python tools/public_release_check.py [--quiet] [--root PATH] [--out PATH]

Writes `reports/public_release.md` (or `--out`) and exits 1 only on blocking findings:

| Finding                                                        | Blocking |
|----------------------------------------------------------------|----------|
| Confidential guard failure (tracked files or history)          | yes      |
| Secret-scan match not on the known synthetic list              | yes      |
| Calendar date in a project-written document                    | yes      |
| Personal email address or a listed private name                | yes      |
| Organiser-origin files (`docs/research/`, `datasets/`)         | no       |
| Large tracked files                                            | no       |
| Missing README sections                                        | no       |

Personal email addresses are free-mail addresses and commit-author addresses; the report masks
them. Names of private people are never stored in Git: list them one per line in
`<BANK_PACKAGE_DIR>/release_private_names.txt` or in `AURA_RELEASE_PRIVATE_NAMES` (comma
separated). Standard library only; never pushes, never edits tracked files except the report.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import re
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

TOOLS = Path(__file__).resolve().parent
DEFAULT_ROOT = TOOLS.parent
REPORT = Path("reports") / "public_release.md"
KNOWN_SYNTHETIC = Path("tools") / "public_release_known_synthetic.txt"
LARGE_BYTES = 5 * 1024 * 1024

DATE_PATTERN = re.compile(
    r"\b20\d\d-\d\d-\d\d\b|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+20\d\d\b"
)
EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
FREE_MAIL = (
    "gmail.",
    "googlemail.",
    "yahoo.",
    "hotmail.",
    "outlook.",
    "live.",
    "rediffmail.",
    "icloud.",
    "proton.",
    "protonmail.",
    "aol.",
)
SAFE_EMAIL_DOMAINS = (
    "example.com",
    "example.org",
    "example.net",
    "localhost",
    "invalid",
    "test",
)

# Data copied from public offer documents and third-party study material: contact details and
# period dates there are part of the source, not something the project wrote.
SOURCE_PREFIXES = ("datasets/", "samples/", "reference_code/", ".reference/")
# Documents the project lead owns, that hold financial-period data tables, or that quote the
# dates of public regulations and decisions: dates listed only.
DATE_LISTED_PREFIXES = (
    "docs/specification/",
    "docs/research/",
    "docs/adr/",
    "docs/policy/",
    "reports/",
    "eval/",
)
ORGANISER_PREFIXES = ("docs/research/", "datasets/")
TEXT_SUFFIXES = {
    ".md",
    ".txt",
    ".py",
    ".ts",
    ".tsx",
    ".mjs",
    ".js",
    ".json",
    ".yaml",
    ".yml",
}
README_SECTIONS = {
    "what it is": ("what", "overview", "about"),
    "how to run": ("run", "start", "install", "quick"),
    "limits": ("limit", "known issue", "not in scope"),
}


@dataclass(frozen=True)
class Finding:
    check: str
    path: str
    detail: str
    blocking: bool


def git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def tracked_files(root: Path) -> list[str]:
    return [line for line in git(root, "ls-files").stdout.splitlines() if line]


def read_text(path: Path) -> str | None:
    try:
        if path.stat().st_size > 2_000_000:
            return None
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def mask_email(address: str) -> str:
    local, _, domain = address.partition("@")
    return f"{local[:1]}***@{domain}"


# ----------------------------------------------------------------------------- blocking checks


def check_guard(root: Path) -> list[Finding]:
    guard = root / "tools" / "confidential_guard.py"
    if not guard.is_file():
        return [
            Finding("guard", "tools/confidential_guard.py", "guard tool missing", True)
        ]
    done = subprocess.run(
        [sys.executable, str(guard), "--history"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if done.returncode == 0:
        return []
    lines = [line for line in done.stdout.splitlines() if line.startswith("FOUND")]
    return [
        Finding("guard", "", line.removeprefix("FOUND").strip(), True) for line in lines
    ] or [Finding("guard", "", "confidential guard failed", True)]


def _load_secret_scan() -> ModuleType | None:
    path = TOOLS / "secret_scan.py"
    spec = importlib.util.spec_from_file_location("aura_secret_scan", path)
    if spec is None or spec.loader is None or not path.is_file():
        return None
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = (
        True  # never leave a __pycache__ folder in the checked tree
    )
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def load_known_synthetic(root: Path) -> set[tuple[str, str]]:
    path = root / KNOWN_SYNTHETIC
    known: set[tuple[str, str]] = set()
    if not path.is_file():
        return known
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if "|" in line:
            file_path, rule = (part.strip() for part in line.split("|", 1))
            known.add((file_path, rule))
    return known


def check_secrets(root: Path, tracked: set[str]) -> tuple[list[Finding], int]:
    scanner = _load_secret_scan()
    if scanner is None:
        return [
            Finding("secrets", "tools/secret_scan.py", "secret scanner missing", True)
        ], 0
    _, matches = scanner.scan_repo(root)
    known = load_known_synthetic(root)
    findings = []
    synthetic = 0
    for rel, lineno, rule in matches:
        if rel not in tracked:
            continue
        if (rel, rule) in known:
            synthetic += 1
            continue
        findings.append(Finding("secrets", f"{rel}:{lineno}", rule, True))
    return findings, synthetic


def check_dates(root: Path, files: Iterable[str]) -> list[Finding]:
    findings = []
    for rel in files:
        if not rel.endswith(".md") or rel.startswith(SOURCE_PREFIXES):
            continue
        if rel == REPORT.as_posix():
            continue
        text = read_text(root / rel)
        if text is None:
            continue
        hits = [
            n
            for n, line in enumerate(text.splitlines(), 1)
            if DATE_PATTERN.search(line)
        ]
        if not hits:
            continue
        blocking = not rel.startswith(DATE_LISTED_PREFIXES)
        detail = f"{len(hits)} line(s) with a calendar date, first at line {hits[0]}"
        if not blocking:
            detail += " (specification, research or data table: for the project lead)"
        findings.append(Finding("dates", rel, detail, blocking))
    return findings


def author_emails(root: Path) -> set[str]:
    emails = set()
    for line in git(root, "log", "--format=%ae%n%ce").stdout.splitlines():
        address = line.strip().lower()
        if (
            "@" in address
            and "noreply" not in address
            and not address.endswith("localhost")
        ):
            emails.add(address)
    return emails


def private_names(root: Path) -> list[str]:
    names = [n.strip() for n in os.getenv("AURA_RELEASE_PRIVATE_NAMES", "").split(",")]
    folder = Path(os.getenv("BANK_PACKAGE_DIR") or (root / "bank_package"))
    if not folder.is_absolute():
        folder = root / folder
    listing = folder / "release_private_names.txt"
    if listing.is_file():
        names += [
            line.strip() for line in listing.read_text(encoding="utf-8").splitlines()
        ]
    return sorted(
        {name for name in names if len(name) >= 3 and not name.startswith("#")}
    )


def is_personal(address: str, authors: set[str]) -> bool:
    lowered = address.lower()
    domain = lowered.partition("@")[2]
    if domain.endswith(SAFE_EMAIL_DOMAINS) or "noreply" in lowered:
        return False
    return lowered in authors or domain.startswith(FREE_MAIL)


def check_people(root: Path, files: Iterable[str]) -> tuple[list[Finding], int]:
    authors = author_emails(root)
    names = private_names(root)
    name_patterns = [
        re.compile(rf"\b{re.escape(name)}\b", re.IGNORECASE) for name in names
    ]
    findings = []
    for rel in files:
        if (
            rel.startswith(SOURCE_PREFIXES)
            or Path(rel).suffix.lower() not in TEXT_SUFFIXES
        ):
            continue
        if rel == REPORT.as_posix():
            continue
        text = read_text(root / rel)
        if text is None:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            for address in EMAIL_PATTERN.findall(line):
                if is_personal(address, authors):
                    findings.append(
                        Finding("people", f"{rel}:{number}", mask_email(address), True)
                    )
            for index, pattern in enumerate(name_patterns):
                if pattern.search(line):
                    findings.append(
                        Finding(
                            "people",
                            f"{rel}:{number}",
                            f"listed private name #{index + 1}",
                            True,
                        )
                    )
    return findings, len(names)


# ----------------------------------------------------------------------------- listed checks


def list_organiser(files: Iterable[str]) -> list[Finding]:
    return [
        Finding("organiser", rel, "organiser-origin file: project lead decides", False)
        for rel in files
        if rel.startswith(ORGANISER_PREFIXES)
    ]


def list_large(root: Path, files: Iterable[str]) -> list[Finding]:
    findings = []
    for rel in files:
        path = root / rel
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if size > LARGE_BYTES:
            findings.append(
                Finding("large", rel, f"{size / 1024 / 1024:.1f} MB", False)
            )
    return findings


def list_readme(root: Path) -> list[Finding]:
    readme = root / "README.md"
    text = read_text(readme) if readme.is_file() else None
    if text is None:
        return [Finding("readme", "README.md", "README.md missing", False)]
    headings = [
        line.lstrip("#").strip().lower()
        for line in text.splitlines()
        if line.startswith("#")
    ]
    missing = [
        section
        for section, words in README_SECTIONS.items()
        if not any(word in heading for heading in headings for word in words)
    ]
    return [
        Finding("readme", "README.md", f"no section for: {name}", False)
        for name in missing
    ]


# ----------------------------------------------------------------------------- report


def collect(root: Path) -> tuple[list[Finding], dict[str, int]]:
    files = tracked_files(root)
    tracked = set(files)
    secrets, synthetic = check_secrets(root, tracked)
    people, names = check_people(root, files)
    findings = (
        check_guard(root)
        + secrets
        + check_dates(root, files)
        + people
        + list_organiser(files)
        + list_large(root, files)
        + list_readme(root)
    )
    stats = {
        "tracked": len(files),
        "known_synthetic": synthetic,
        "private_names": names,
    }
    return findings, stats


CHECK_TITLES = {
    "guard": "Confidential guard (tracked files and history)",
    "secrets": "Secret scan (excluding the known synthetic list)",
    "dates": "Calendar dates in documents",
    "people": "Personal email addresses and listed private names",
    "organiser": "Organiser-origin files",
    "large": f"Large files (over {LARGE_BYTES // 1024 // 1024} MB)",
    "readme": "README sections",
}


def render(findings: list[Finding], stats: dict[str, int]) -> str:
    blocking = [f for f in findings if f.blocking]
    lines = [
        "# Public release check",
        "",
        (
            f"Result: **{'BLOCKED' if blocking else 'NO BLOCKING FINDINGS'}**. "
            f"{len(blocking)} blocking, {len(findings) - len(blocking)} listed for the project lead."
        ),
        "",
        (
            f"Tracked files checked: {stats['tracked']}. Known synthetic secret-scan matches "
            f"skipped: {stats['known_synthetic']}. Private names checked: {stats['private_names']}."
        ),
        "",
        (
            "Generated by `python tools/public_release_check.py`. Email addresses are masked. "
            "Contact details and period dates inside `datasets/`, `samples/` and "
            "`reference_code/` come from the source documents and are not scanned."
        ),
        "",
        "| Check | Blocking | Findings |",
        "|---|---|---|",
    ]
    for key, title in CHECK_TITLES.items():
        group = [f for f in findings if f.check == key]
        block = (
            "yes" if key in {"guard", "secrets", "dates", "people"} else "no (listed)"
        )
        lines.append(f"| {title} | {block} | {len(group)} |")
    for key, title in CHECK_TITLES.items():
        group = [f for f in findings if f.check == key]
        if not group:
            continue
        lines += [
            "",
            f"## {title}",
            "",
            "| Path | Detail | Blocking |",
            "|---|---|---|",
        ]
        for finding in group:
            path = finding.path.replace("|", "\\|")
            detail = finding.detail.replace("|", "\\|")
            lines.append(
                f"| `{path}` | {detail} | {'yes' if finding.blocking else 'no'} |"
            )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check the tree for a possible public release"
    )
    parser.add_argument(
        "--quiet", action="store_true", help="print only the result line"
    )
    parser.add_argument(
        "--root", type=Path, default=DEFAULT_ROOT, help="repository root"
    )
    parser.add_argument("--out", type=Path, default=None, help="report path")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    findings, stats = collect(root)
    out = args.out or (root / REPORT)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(findings, stats), encoding="utf-8", newline="\n")
    blocking = [f for f in findings if f.blocking]
    if not args.quiet:
        for finding in blocking:
            print(f"BLOCKING  {finding.check}: {finding.path} {finding.detail}")
        print(f"report: {out}")
    listed = len(findings) - len(blocking)
    print(
        f"public-release: {'BLOCKED' if blocking else 'OK'} "
        f"({len(blocking)} blocking, {listed} listed)"
    )
    return 1 if blocking else 0


if __name__ == "__main__":
    sys.exit(main())
