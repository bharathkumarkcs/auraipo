"""Common names for offer documents map to the type the content rules give them."""

from __future__ import annotations

import pytest
from app.vault.registry import DocType, parse_doc_type

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("RHP", DocType.RHP),
        ("rhp", DocType.RHP),
        ("ABRIDGED_PROSPECTUS", DocType.EXCHANGE_FILING),
        ("abridged prospectus", DocType.EXCHANGE_FILING),
        ("ANNOUNCEMENT", DocType.EXCHANGE_FILING),
        ("ADDENDUM", DocType.DRHP),
    ],
)
def test_known_names_and_common_names_are_accepted(name: str, expected: DocType) -> None:
    assert parse_doc_type(name) is expected


@pytest.mark.parametrize("name", ["", "PROSPECTUS_X", "../RHP"])
def test_other_names_are_refused(name: str) -> None:
    with pytest.raises(ValueError):
        parse_doc_type(name)
