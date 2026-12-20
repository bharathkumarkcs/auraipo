"""Repository secret & PII scanner (T4 / P12.3): keys, tokens, privkeys, conn strings, PAN, Aadhaar."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SKIP_DIRS = {
    ".git",
    ".venv",
    "node_modules",
    ".next",
    "out",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "samples",
    "datasets",
    ".reference",
    "reference_code",
}

SKIP_FILES = {
    "docs/SBOM.json",
    "web/package-lock.json",
    "backend/requirements.lock",
}

TEXT_EXTENSIONS = {
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".mjs",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".md",
    ".txt",
    ".env",
    ".example",
    ".ini",
    ".css",
    ".ps1",
    ".sh",
}

PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("api_key_openai", re.compile(r"\bsk-[A-Za-z0-9]{16,}\b")),
    ("api_key_google", re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b")),
    ("token_github", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    (
        "private_key",
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----"),
    ),
    (
        "connection_string_creds",
        re.compile(
            r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)://[^:\s/'\"]+:[^@\s'\"]+@"
        ),
    ),
    ("pan_like", re.compile(r"(?<![A-Za-z0-9])[A-Z]{5}[0-9]{4}[A-Z](?![A-Za-z0-9])")),
    (
        "aadhaar_like",
        re.compile(
            r"(?<![A-Za-z0-9_.,-])\b[2-9][0-9]{3}[\s-][0-9]{4}[\s-][0-9]{4}\b(?![A-Za-z0-9_.,-])"
        ),
    ),
    (
        "aadhaar_12digit",
        re.compile(r"(?<![A-Za-z0-9_.,-])\b[2-9][0-9]{11}\b(?![A-Za-z0-9_.,-])"),
    ),
)

# Verhoeff tables: every Aadhaar number ends in a Verhoeff check digit, so a bare 12-digit run
# that fails the check (such as a round rupee limit) is an amount, not an identifier.
_VERHOEFF_D = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)
_VERHOEFF_P = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)


_LONG_REPEAT = re.compile(r"(\d)\1{5}")


def looks_like_identifier(digits: str) -> bool:
    """A bare 12-digit run is treated as an Aadhaar-like id only when it is not a round or
    boundary amount (six identical digits in a row) and it passes the Verhoeff check."""
    return not _LONG_REPEAT.search(digits) and passes_verhoeff(digits)


def passes_verhoeff(digits: str) -> bool:
    """Return True when the digit string carries a valid Verhoeff check digit."""
    check = 0
    for index, char in enumerate(reversed(digits)):
        check = _VERHOEFF_D[check][_VERHOEFF_P[index % 8][int(char)]]
    return check == 0


_YEAR_TRIPLE = re.compile(r"^(?:19|20)\d{2}[\s-](?:19|20)\d{2}[\s-](?:19|20)\d{2}$")


def _is_quoted_financial_report_false_positive(
    rel: str, line: str, match_text: str
) -> bool:
    if _YEAR_TRIPLE.fullmatch(match_text):
        return True
    if rel.startswith("reports/") and '"quote":' in line:
        return True
    return False


def scan_repo(root: Path = ROOT) -> tuple[int, list[tuple[str, int, str]]]:
    files_scanned = 0
    findings: list[tuple[str, int, str]] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        parts = set(path.relative_to(root).parts[:-1])
        if parts & SKIP_DIRS or rel in SKIP_FILES:
            continue
        if path.suffix.lower() not in TEXT_EXTENSIONS and path.name not in {
            "Makefile",
            "Dockerfile",
        }:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        files_scanned += 1
        for lineno, line in enumerate(text.splitlines(), start=1):
            for rule_name, pattern in PATTERNS:
                for match in pattern.finditer(line):
                    if (
                        rule_name == "aadhaar_like"
                        and _is_quoted_financial_report_false_positive(
                            rel, line, match.group(0)
                        )
                    ):
                        continue
                    if rule_name == "aadhaar_12digit" and not looks_like_identifier(
                        match.group(0)
                    ):
                        continue
                    findings.append((rel, lineno, rule_name))
                    break
    return files_scanned, findings


def main() -> int:
    scanned, findings = scan_repo()
    print(f"secret-scan: scanned {scanned} files, raw regex matches={len(findings)}")
    for rel, lineno, rule in findings:
        print(f"  MATCH {rel}:{lineno} [{rule}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
