"""Licence and banned-package gate (Spec Section 6.2, Annex L.4, Annex N.2)."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOCK = ROOT / "backend" / "requirements.lock"

BANNED_PACKAGES = {
    "pymupdf",
    "fitz",
    "mineru",
    "magic-pdf",
    "docxtpl",
}

DENIED_LICENCE_PATTERNS = [
    re.compile(r"\bAGPL\b", re.I),
    re.compile(r"\bGPL\b", re.I),
    re.compile(r"\bLGPL\b", re.I),
    re.compile(r"\bSSPL\b", re.I),
    re.compile(r"\bUNKNOWN\b", re.I),
    re.compile(r"\bCOMMERCIAL\b", re.I),
]

# Packages whose metadata includes a dual/permissive option (e.g. "BSD or Apache-2.0")
# or whose classifier is permissive despite ambiguous PyPI string.
ALLOWLIST_DUAL_OR_VERIFIED = {
    "pypdfium2",       # Apache-2.0 or BSD-3-Clause
    "certifi",         # MPL-2.0
    "pathspec",        # MPL-2.0
    "pip-licenses",    # MIT (dev-only)
    "pip-audit",       # Apache-2.0 (dev-only)
    "cryptography",    # Apache-2.0 OR BSD-3-Clause
    "packaging",       # Apache-2.0 OR BSD-2-Clause
    "setuptools",      # MIT
    "aura-ipo-backend",  # Internal project package
}


def _parse_lock_names(lock_path: Path) -> list[str]:
    names: list[str] = []
    if not lock_path.is_file():
        return names
    for raw in lock_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("-"):
            continue
        pkg = re.split(r"[=<>!~\[\s;@]", line, maxsplit=1)[0].strip().lower()
        if pkg:
            names.append(pkg.replace("_", "-"))
    return names


def check_lock_file(lock_path: Path) -> list[str]:
    errors: list[str] = []
    for pkg in _parse_lock_names(lock_path):
        if pkg in BANNED_PACKAGES:
            errors.append(f"Banned package in {lock_path.name}: {pkg}")
    return errors


def check_installed_licences() -> list[str]:
    errors: list[str] = []
    proc = subprocess.run(
        [sys.executable, "-m", "piplicenses", "--format=json"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return [f"pip-licenses failed: {proc.stderr.strip()}"]

    rows = json.loads(proc.stdout)
    for row in rows:
        name = str(row.get("Name", "")).strip().lower().replace("_", "-")
        lic = str(row.get("License", "")).strip()
        if name in BANNED_PACKAGES:
            errors.append(f"Banned package installed: {name} ({lic})")
            continue
        if name in ALLOWLIST_DUAL_OR_VERIFIED:
            continue
        # If a package lists GPL/LGPL alongside MIT/BSD/Apache (dual-licensed), allow only if permissive is explicit
        has_permissive = bool(re.search(r"\b(MIT|BSD|Apache|PSF|ISC|MPL)\b", lic, re.I))
        for pat in DENIED_LICENCE_PATTERNS:
            if pat.search(lic) and not (has_permissive and " or " in lic.lower()):
                errors.append(f"Denied/unknown licence for {name}: {lic}")
                break
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify no banned packages or denied licences")
    parser.add_argument("--lock-file", type=Path, default=DEFAULT_LOCK)
    parser.add_argument("--skip-installed", action="store_true", help="Check lock file only")
    args = parser.parse_args()

    errors = check_lock_file(args.lock_file)
    if not args.skip_installed and args.lock_file == DEFAULT_LOCK:
        errors.extend(check_installed_licences())

    if errors:
        for err in errors:
            print(f"LICENCE GATE FAIL: {err}", file=sys.stderr)
        return 1

    print("licence-gate: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
