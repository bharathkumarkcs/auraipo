"""Classification takes the document title that appears first on the cover (SYNTHETIC text)."""

from __future__ import annotations

import pytest
from app.vault.registry import DocType, classify_by_content

pytestmark = pytest.mark.unit

RHP_COVER = (
    "(Please scan this QR Code to view this Red Herring \nProspectus and the Abridged "
    "Prospectus)\nRED HERRING PROSPECTUS\nDated October 10, 2026\n"
)


def test_a_red_herring_cover_that_mentions_the_abridged_prospectus_is_an_rhp() -> None:
    assert classify_by_content(RHP_COVER).doc_type is DocType.RHP


def test_an_abridged_prospectus_that_mentions_the_rhp_later_is_the_abridged_one() -> None:
    text = "ABRIDGED PROSPECTUS\nThis is read with the Red Herring Prospectus dated 1 May 2026."
    assert classify_by_content(text).doc_type is DocType.EXCHANGE_FILING


def test_a_draft_rhp_is_not_mistaken_for_an_rhp() -> None:
    text = "DRAFT RED HERRING PROSPECTUS\nDated May 1, 2026\nRED HERRING PROSPECTUS later"
    assert classify_by_content(text).doc_type is DocType.DRHP


def test_the_rule_order_breaks_a_tie_at_the_same_position() -> None:
    assert classify_by_content("PRICE BAND notice").doc_type is DocType.PRICE_BAND_AD
