"""SYNTHETIC cover: the issuer name line starts with a space, and the lead manager's name with its
own CIN follows on a later page. The cover name is the issuer."""

from __future__ import annotations

import pytest
from app.extract.facts import extract_facts

pytestmark = pytest.mark.unit


def test_cover_name_with_a_leading_space_beats_a_later_lead_manager() -> None:
    cover = (
        "DRAFT RED HERRING PROSPECTUS\n SYNTHETIC WIDGETS LIMITED\n"
        "Corporate Identity Number (CIN): U00000XX0000PLC000000\n"
    )
    later = (
        "BOOK RUNNING LEAD MANAGER\nSample Capital Services Private Limited\n"
        "CIN: U00000XX0000PTC000000\n"
    )
    names = [f.value for f in extract_facts([cover, "", later]) if f.key == "issuer.legal_name"]
    assert names == ["SYNTHETIC WIDGETS LIMITED"]
