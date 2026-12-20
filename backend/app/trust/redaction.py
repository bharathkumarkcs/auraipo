"""Redaction of personal identifiers before text derived from documents is stored (Spec 11.8).

PAN, Aadhaar (checked with the Verhoeff checksum so ordinary 12-digit figures are left alone),
e-mail addresses and +91 phone numbers. Secret-looking tokens are masked for logs.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable

from pydantic import BaseModel, ConfigDict

_PAN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_AADHAAR = re.compile(r"(?<![\d,.])[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?![\d,]|\.\d)")
_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE = re.compile(r"(?<!\d)(?:\+91[\s-]?)[6-9]\d{4}[\s-]?\d{5}(?!\d)")
_SECRET = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{20,}|sk-ant-[A-Za-z0-9_-]{16,})"
)

_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
    [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
    [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
    [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
    [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
    [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
    [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5],
    [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]


def verhoeff_valid(number: str) -> bool:
    check = 0
    for position, char in enumerate(reversed(number)):
        check = _D[check][_P[position % 8][int(char)]]
    return check == 0


class RedactionResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    counts: dict[str, int]


def _aadhaar_sub(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group(0))
    return "[AADHAAR REDACTED]" if verhoeff_valid(digits) else match.group(0)


def redact(text: str) -> RedactionResult:
    """Return the text with identifiers replaced and a count per kind (never the values)."""
    counts: Counter[str] = Counter()

    def make(label: str, token: str) -> Callable[[re.Match[str]], str]:
        def repl(_: re.Match[str]) -> str:
            counts[label] += 1
            return token

        return repl

    out = _PAN.sub(make("PAN", "[PAN REDACTED]"), text)
    out = _EMAIL.sub(make("EMAIL", "[EMAIL REDACTED]"), out)
    out = _PHONE.sub(make("PHONE", "[PHONE REDACTED]"), out)

    def aadhaar(match: re.Match[str]) -> str:
        replaced = _aadhaar_sub(match)
        if replaced != match.group(0):
            counts["AADHAAR"] += 1
        return replaced

    out = _AADHAAR.sub(aadhaar, out)
    return RedactionResult(text=out, counts=dict(counts))


def mask_secrets(text: str) -> str:
    """Mask API-key-shaped tokens so they never reach a log line."""
    return _SECRET.sub("[SECRET REDACTED]", text)
