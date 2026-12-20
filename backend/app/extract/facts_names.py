"""A legal name that wraps over two cover lines.

The cover line next to the CIN may hold only the second half of the registered name ("INDUSTRIAL
PRODUCTS LIMITED"). The line above is joined to it only when the joined name is printed on ONE line
somewhere else in the document (a running footer, a heading, a definition). A brand line or a
title line above the name is never joined, because nothing else prints it as part of the name.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace

from app.extract.facts_common import Fact

_NAME_LINE = re.compile(r"^[A-Z][A-Z0-9&.,'’()-]*(?: [A-Z0-9&.,'’()-]+){0,6}$")
_TITLE_WORDS = re.compile(
    r"PROSPECTUS|HERRING|DRAFT|OFFER|ISSUE|BOOK BUILDING|CIN\b|IDENTITY|LIMITED|LLP|PRIVATE|PUBLIC",
    re.I,
)


def extend_wrapped_name(fact: Fact, pages: Sequence[str]) -> Fact:
    """The fact with its full name when the line above the printed name completes it."""
    if fact.key != "issuer.legal_name" or fact.value is None:
        return fact
    lines = pages[fact.page_index].splitlines()
    for i, line in enumerate(lines):
        if line.strip().upper() != fact.value.strip().upper() or i == 0:
            continue
        above = lines[i - 1].strip()
        if not _NAME_LINE.match(above) or _TITLE_WORDS.search(above):
            continue
        joined = f"{above} {fact.value.strip()}"
        single_line = re.compile(
            r"(?m)^[^\n]*?" + r"[ \t]+".join(map(re.escape, joined.split())) + r"\b", re.I
        )
        elsewhere = [p for j, p in enumerate(pages) if j != fact.page_index]
        if any(single_line.search(p) for p in elsewhere):
            return replace(fact, value=joined)
    return fact
