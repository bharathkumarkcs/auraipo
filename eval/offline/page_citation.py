"""Find the page of a model's quote by code.

A small model often copies a sentence correctly and then names the wrong page. The page of a
quote is therefore taken from the text that was shown, not from the model's number: the quote must
occur verbatim (after the usual normalisation) on exactly one shown page. A quote that is
paraphrased, or that occurs on two pages, gives no page.
"""

from __future__ import annotations

from collections.abc import Mapping

from app.trust.citation import quote_on_page


def find_quote_page(quote: str, pages: Mapping[int, str]) -> int | None:
    if not quote.strip():
        return None
    found = [page for page, text in pages.items() if quote_on_page(quote, text)]
    return found[0] if len(found) == 1 else None
