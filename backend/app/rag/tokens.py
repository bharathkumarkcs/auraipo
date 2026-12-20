"""Token counting, sentence splitting and search tokenisation. No model, no network."""

from __future__ import annotations

import re

_TOKEN = re.compile(r"\w+|[^\w\s]")
_WORD = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")
_SENT_BOUNDARY = re.compile(r"(?<=[.!?])\s+")
_ABBREV_END = re.compile(
    r"(?:\b(?:Rs|No|Nos|Mr|Mrs|Ms|Dr|Ltd|Pvt|Inc|Co|approx|vs|etc|Cr|Sr|Jr|Corp|Dept)|\be\.g|\bi\.e"
    r"|\b[A-Z])\.$"
)
_DIGIT = re.compile(r"\d")


def count_tokens(text: str) -> int:
    """Approximate model tokens: words and punctuation marks."""
    return len(_TOKEN.findall(text))


def has_number(text: str) -> bool:
    return bool(_DIGIT.search(text))


def split_sentences(text: str) -> list[str]:
    """Split on sentence ends, re-joining after abbreviations such as 'Rs.' and initials."""
    parts = [p for p in _SENT_BOUNDARY.split(text.strip()) if p]
    merged: list[str] = []
    for part in parts:
        if merged and _ABBREV_END.search(merged[-1]):
            merged[-1] = f"{merged[-1]} {part}"
        else:
            merged.append(part)
    return merged


def search_terms(text: str) -> list[str]:
    """Lower-case terms for BM25; digits grouped with commas removed; plural 's' folded."""
    words = _WORD.findall(text.lower().replace(",", ""))
    return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in words]


QUESTION_STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "have",
        "in",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "that",
        "the",
        "their",
        "this",
        "to",
        "was",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "whom",
        "whose",
        "why",
        "how",
        "with",
        "do",
        "does",
        "did",
    ]
)


def query_terms(text: str) -> list[str]:
    """Query terms without question and function words (kept if nothing else is left)."""
    terms = search_terms(text)
    content = [t for t in terms if t not in QUESTION_STOPWORDS]
    return content or terms
