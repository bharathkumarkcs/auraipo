"""Cover legal-name variants (SYNTHETIC covers)."""

from __future__ import annotations

import pytest
from app.extract.facts import extract_facts

pytestmark = pytest.mark.unit


def _name(cover: str) -> list[str]:
    return [f.value for f in extract_facts([cover]) if f.key == "issuer.legal_name"]


@pytest.mark.parametrize(
    ("cover", "want"),
    [
        (
            "100% Book Built Issue\nSYNTHETIC INDUSTRIES LIMITED\n"
            "Corporate Identification Number: U31300MP2013PLC030767\n",
            "SYNTHETIC INDUSTRIES LIMITED",
        ),
        (
            "100% Book Built Issue\n"
            "SYNTHETIC LIMITED (FORMERLY KNOWN AS SYNTHETIC TECHNOLOGIES LIMITED)\n"
            "CORPORATE IDENTITY NUMBER: U72900KA2018PLC119297\n",
            "SYNTHETIC LIMITED",
        ),
    ],
)
def test_cover_name_variants(cover: str, want: str) -> None:
    assert _name(cover) == [want]
