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
    ("private_key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----")),
    (
        "connection_string_creds",
        re.compile(r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)://[^:\s/'\"]+:[^@\s'\"]+@"),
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

_YEAR_TRIPLE = re.compile(r"^(?:19|20)\d{2}[\s-](?:19|20)\d{2}[\s-](?:19|20)\d{2}$")


def _is_quoted_financial_report_false_positive(rel: str, line: str, match_text: str) -> bool:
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
        if path.suffix.lower() not in TEXT_EXTENSIONS and path.name not in {"Makefile", "Dockerfile"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        files_scanned += 1
        for lineno, line in enumerate(text.splitlines(), start=1):
            for rule_name, pattern in PATTERNS:
                for match in pattern.finditer(line):
                    if rule_name == "aadhaar_like" and _is_quoted_financial_report_false_positive(
                        rel, line, match.group(0)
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
