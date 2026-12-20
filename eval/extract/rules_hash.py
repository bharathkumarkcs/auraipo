"""SHA-256 over the reading and extraction rules, used to freeze rules before an unseen set is scored."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RULE_DIRS = ("backend/app/reading", "backend/app/extract")
# Label and field rules read by the extractor (added for UNSEEN_W7; earlier locks hashed code only).
RULE_FILES = ("fields/*.yaml",)


def rules_hash() -> str:
    digest = hashlib.sha256()
    paths = [p for folder in RULE_DIRS for p in sorted((ROOT / folder).rglob("*.py"))]
    paths += [p for pattern in RULE_FILES for p in sorted(ROOT.glob(pattern))]
    for path in paths:
        digest.update(path.relative_to(ROOT).as_posix().encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def prompt_hash() -> str:
    """SHA-256 over the AI fallback reader's prompt text, prompt version and field meanings."""
    for extra in (ROOT, ROOT / "backend"):
        if str(extra) not in sys.path:
            sys.path.insert(0, str(extra))
    from app.reading.ai_fallback import PROMPT_VERSION, SYSTEM_PROMPT
    from app.reading.ai_verify import FIELD_SPECS

    digest = hashlib.sha256()
    digest.update(PROMPT_VERSION.encode())
    digest.update(SYSTEM_PROMPT.encode())
    for key in sorted(FIELD_SPECS):
        digest.update(f"{key}|{FIELD_SPECS[key].meaning}".encode())
    return digest.hexdigest()


def locked_value(dataset: Path, name: str) -> str | None:
    """A `name: value` line of a locked dataset file, or None."""
    text = dataset.read_text(encoding="utf-8")
    if "status: locked" not in text:
        return None
    for line in text.splitlines():
        if line.strip().startswith(f"{name}:"):
            return line.split(":", 1)[1].strip()
    return None


def locked_hash(dataset: Path) -> str | None:
    """The rules_sha256 recorded in a locked dataset file, or None if it is not locked."""
    text = dataset.read_text(encoding="utf-8")
    if "status: locked" not in text:
        return None
    for line in text.splitlines():
        if line.strip().startswith("rules_sha256:"):
            return line.split(":", 1)[1].strip()
    return None


if __name__ == "__main__":
    print(rules_hash())
    if "--prompt" in sys.argv:
        print(prompt_hash())
    sys.exit(0)


def keys_hash(key_dir: Path) -> str:
    """SHA-256 over an answer key: the key CSVs, then blanks/*.csv, each sorted by name (raw bytes)."""
    digest = hashlib.sha256()
    for path in [*sorted(key_dir.glob("*.csv")), *sorted((key_dir / "blanks").glob("*.csv"))]:
        digest.update(path.read_bytes())
    return digest.hexdigest()
