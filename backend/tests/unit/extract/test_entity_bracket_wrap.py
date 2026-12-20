"""A lead-manager name that wraps after a bracketed word is joined (SYNTHETIC names)."""

from __future__ import annotations

import pytest
from app.extract.facts_text import _entities

pytestmark = pytest.mark.unit


def test_name_wrapped_after_bracketed_country_is_joined() -> None:
    block = (
        "Alpha Capital Limited Person One Tel: +91 00 0000\n"
        "E-mail: x@alpha.example\n"
        "Beta Gamma (India)\n"
        "Securities Private Limited\n"
        "Person Two\n"
    )
    assert (
        _entities(block) == "Alpha Capital Limited; Beta Gamma (India) Securities Private Limited"
    )


def test_a_contact_line_above_is_never_joined() -> None:
    block = "Tel: +91 00 0000 (India)\nDelta Securities Limited\n"
    assert _entities(block) == "Delta Securities Limited"
