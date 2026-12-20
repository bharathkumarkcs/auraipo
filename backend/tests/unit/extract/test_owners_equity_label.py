"""SYNTHETIC labels: consolidated net worth under Ind AS is the equity attributable to owners."""

from __future__ import annotations

import pytest
from app.extract.financials import map_label
from app.extract.statements import Statement


@pytest.mark.unit
@pytest.mark.parametrize(
    "label",
    [
        "Total equity attributable to owners",
        "Total equity attributable to owners of the Company",
        "Equity attributable to owners of the parent",
        "Equity attributable to equity holders of the parent",
    ],
)
def test_equity_attributable_to_owners_is_net_worth(label: str) -> None:
    assert map_label(label, Statement.BS) == "fin.net_worth"


@pytest.mark.unit
def test_non_controlling_interest_is_not_net_worth() -> None:
    assert map_label("Non-controlling interest", Statement.BS) != "fin.net_worth"
