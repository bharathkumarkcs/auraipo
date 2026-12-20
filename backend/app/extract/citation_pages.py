"""Page citation verifier and verbatim multi-column quote resolver (Task A24).

Checks every candidate's quoted text against the cited page (ignoring case and whitespace).
Unverified citations are downgraded to status PROPOSED with a CITATION_UNVERIFIED flag and are
never auto-accepted. Zero floats; zero round().
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Any

CITATION_UNVERIFIED = "CITATION_UNVERIFIED"
_QUOTE_TRANSLATE = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "–": "-", "—": "-"})
_INVISIBLE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff\u00ad]")
_SPACE = re.compile(r"\s+")
_PUNCT_SPACE = re.compile(r"\s*([,;:/()])\s*")


def normalise_citation(text: str) -> str:
    """Case-fold and whitespace-normalise text for page citation checks."""
    cleaned = unicodedata.normalize("NFKC", text).translate(_QUOTE_TRANSLATE)
    cleaned = _INVISIBLE.sub("", cleaned)
    cleaned = _SPACE.sub(" ", cleaned).strip().casefold()
    return _PUNCT_SPACE.sub(r"\1", cleaned)


def quote_on_cited_page(quote: str, page_text: str) -> bool:
    """True when `quote` appears on `page_text` ignoring case and spacing."""
    wanted = normalise_citation(quote)
    if not wanted:
        return False
    return wanted in normalise_citation(page_text)


def _page_lookup(pages: Sequence[str] | Mapping[int, str], page_index: int) -> str | None:
    if isinstance(pages, Mapping):
        return pages.get(page_index)
    if 0 <= page_index < len(pages):
        return pages[page_index]
    return None


def find_verbatim_row_quote(label: str, raw: str, page_text: str | None) -> str:
    """Locate the verbatim printed line on `page_text` holding both `label` and `raw`.

    Falls back to `" ".join((label, raw))` when no page text is given or no single line matches.
    """
    fallback = " ".join(part for part in (label, raw) if part).strip()
    if not page_text or not raw:
        return fallback
    raw_norm = normalise_citation(raw)
    label_norm = normalise_citation(label)
    label_words = [w for w in re.findall(r"[a-z0-9]+", label_norm) if len(w) > 2]
    lines = page_text.splitlines()
    for idx, line in enumerate(lines):
        joined = line.strip()
        window = joined
        norm_line = normalise_citation(joined)
        if label_norm and label_norm in norm_line and raw_norm in norm_line:
            return joined[:300]
        if idx + 1 < len(lines):
            pair = f"{joined} {lines[idx + 1].strip()}"
            norm_pair = normalise_citation(pair)
            if label_norm and label_norm in norm_pair and raw_norm in norm_pair:
                return pair[:300]
            window = pair
        if label_words and raw_norm in norm_line and all(w in norm_line for w in label_words[:3]):
            return joined[:300]
        if label_words and idx + 1 < len(lines):
            norm_pair = normalise_citation(window)
            if raw_norm in norm_pair and all(w in norm_pair for w in label_words[:3]):
                return window[:300]
    # Also try finding label and raw on the page even if column alignment differs across text runs
    for line in lines:
        norm_line = normalise_citation(line)
        if raw_norm in norm_line and (not label_words or any(w in norm_line for w in label_words)):
            return line.strip()[:300]
    return fallback[:300]


def verify_prediction_citations(
    predictions: Mapping[str, Mapping[str, Any]],
    pages: Sequence[str] | Mapping[int, str],
) -> dict[str, dict[str, Any]]:
    """Verify every prediction quote on its cited page; downgrade unverified to PROPOSED."""
    verified: dict[str, dict[str, Any]] = {}
    for row_id, record in predictions.items():
        updated: dict[str, Any] = dict(record)
        existing_flags = list(updated.get("flags") or [])
        quote = str(updated.get("quote") or "").strip()
        page_raw = updated.get("page")
        page_idx = int(str(page_raw)) if str(page_raw or "").lstrip("-").isdigit() else None
        page_text = _page_lookup(pages, page_idx) if page_idx is not None else None
        if page_text is None or not quote_on_cited_page(quote, page_text):
            updated["status"] = "PROPOSED"
            if CITATION_UNVERIFIED not in existing_flags:
                existing_flags.append(CITATION_UNVERIFIED)
        if existing_flags:
            updated["flags"] = existing_flags
        verified[row_id] = updated
    return verified


def count_verified_citations(
    predictions: Mapping[str, Mapping[str, Any]],
    pages: Sequence[str] | Mapping[int, str],
) -> tuple[int, int]:
    """Return `(verified_count, total_with_quote)` against `pages`."""
    ok = 0
    total = 0
    for record in predictions.values():
        quote = str(record.get("quote") or "").strip()
        page_raw = record.get("page")
        if not quote or not str(page_raw or "").lstrip("-").isdigit():
            continue
        total += 1
        page_text = _page_lookup(pages, int(str(page_raw)))
        if page_text is not None and quote_on_cited_page(quote, page_text):
            ok += 1
    return ok, total
