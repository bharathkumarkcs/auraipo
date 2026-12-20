"""The price band advertisement stores dictionary names; price lookups must accept them."""

from __future__ import annotations

import pytest


@pytest.mark.unit
def test_calculation_price_basis_accepts_advertisement_price_band_names() -> None:
    from app.api.routes_calculations import _PRICE_BASIS_KEYS

    assert "issue.price_band_floor" in _PRICE_BASIS_KEYS["floor"]
    assert "issue.price_band_cap" in _PRICE_BASIS_KEYS["cap"]
    # The offer document name keeps priority over the advertisement name.
    cap = _PRICE_BASIS_KEYS["cap"]
    assert cap.index("issue.price_cap") < cap.index("issue.price_band_cap")


@pytest.mark.unit
def test_output_price_alias_accepts_advertisement_price_band_names() -> None:
    from app.api.routes_outputs import _OPERAND_ALIASES

    assert "issue.price_band_cap" in _OPERAND_ALIASES["price"]
    assert "issue.price_band_floor" in _OPERAND_ALIASES["price"]


@pytest.mark.unit
def test_post_issue_share_alias_accepts_dictionary_name() -> None:
    from app.api.routes_calculations import _OPERAND_KEYS

    assert "cap.post_issue_shares" in _OPERAND_KEYS["post_issue_shares"]
