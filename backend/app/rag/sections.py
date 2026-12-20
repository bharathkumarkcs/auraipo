"""Chapter recognition and canonical section codes (Annex D.1 chapter list).

Document headings are noisy (sub-headings, running heads), so only titles that match a known
chapter start a new section; every other heading inherits the current section.
"""

from __future__ import annotations

import re

_PATTERNS: list[tuple[str, str]] = [
    ("DEFINITIONS", r"DEFINITIONS AND ABBREVIATIONS"),
    ("SUMMARY_FINANCIAL_INFO", r"SUMMARY OF .*FINANCIAL"),
    ("SUMMARY", r"SUMMARY OF THE (OFFER|ISSUE|DRAFT|DOCUMENT)|^SUMMARY$"),
    ("RISK_FACTORS", r"RISK FACTORS|^(INTERNAL|EXTERNAL) RISK|^RISKS RELATING"),
    ("THE_OFFER", r"^THE (OFFER|ISSUE)$"),
    ("GENERAL_INFORMATION", r"^GENERAL INFORMATION"),
    ("CAPITAL_STRUCTURE", r"^CAPITAL STRUCTURE"),
    ("OBJECTS_OF_ISSUE", r"OBJECTS OF THE (OFFER|ISSUE)"),
    ("BASIS_FOR_PRICE", r"BASIS FOR (THE )?(OFFER|ISSUE) PRICE"),
    ("TAX_BENEFITS", r"STATEMENT OF (SPECIAL )?TAX BENEFITS"),
    ("INDUSTRY_OVERVIEW", r"^INDUSTRY OVERVIEW|^INDUSTRY$"),
    ("OUR_BUSINESS", r"^OUR BUSINESS"),
    ("REGULATIONS", r"KEY (INDUSTRY )?REGULATIONS"),
    ("HISTORY", r"^HISTORY AND CERTAIN CORPORATE"),
    ("MANAGEMENT", r"^OUR MANAGEMENT"),
    ("PROMOTERS", r"^OUR PROMOTERS?"),
    ("GROUP_COMPANIES", r"^(OUR )?GROUP COMPAN"),
    ("DIVIDEND_POLICY", r"^DIVIDEND POLICY"),
    ("MDA", r"MANAGEMENT.{0,3}S DISCUSSION"),
    ("INDEBTEDNESS", r"FINANCIAL INDEBTEDNESS"),
    ("LITIGATION", r"OUTSTANDING LITIGATION"),
    ("APPROVALS", r"GOVERNMENT AND OTHER APPROVALS"),
    ("REGULATORY_DISCLOSURES", r"OTHER REGULATORY AND STATUTORY"),
    ("TERMS_OF_OFFER", r"^TERMS OF THE (OFFER|ISSUE)"),
    ("OFFER_STRUCTURE", r"^(OFFER|ISSUE) STRUCTURE"),
    ("OFFER_PROCEDURE", r"^(OFFER|ISSUE) PROCEDURE"),
    ("DESCRIPTION_OF_SHARES", r"^DESCRIPTION OF EQUITY SHARES"),
    ("ARTICLES", r"MAIN PROVISIONS OF (THE )?ARTICLES"),
    (
        "RESTATED_FINANCIALS",
        r"^(RESTATED .*)?FINANCIAL INFORMATION|^EXAMINATION REPORT|^RESTATED "
        r"(CONSOLIDATED |STANDALONE )*FINANCIAL",
    ),
]
_COMPILED = [(code, re.compile(p)) for code, p in _PATTERNS]
_STATEMENT = re.compile(r"STATEMENT OF|STATEMENTS? OF (ASSETS|PROFIT|CASH)")
_NOISE = re.compile(r"[^A-Z0-9&' ]+")

UNKNOWN_SECTION = "UNKNOWN"


def _norm(title: str) -> str:
    return " ".join(_NOISE.sub(" ", title.upper().replace("’", "'")).split())


def canonical_section(title: str) -> str | None:
    """Section code for a heading or a dictionary section name; None when it is not a chapter."""
    text = _norm(title)
    if not text:
        return None
    if _STATEMENT.search(text) and "TAX BENEFITS" not in text and "SUMMARY" not in text:
        return None  # a statement inside a chapter, not a chapter
    for code, pattern in _COMPILED:
        if pattern.search(text):
            return code
    return None


def is_chapter_title(title: str) -> bool:
    return canonical_section(title) is not None
