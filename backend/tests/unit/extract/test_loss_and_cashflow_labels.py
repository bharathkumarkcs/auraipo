"""SYNTHETIC label shapes: a loss-making year printed as "Loss for the year" and the one-word
"cashflows". Same lines, different wording only."""

from __future__ import annotations

import pytest
from app.extract.financials import map_label
from app.extract.statements import Statement


@pytest.mark.unit
@pytest.mark.parametrize(
    "label",
    [
        "Loss for the year",
        "Loss for the period",
        "Restated loss for the year",
        "Loss after tax for the year",
    ],
)
def test_loss_for_the_year_is_profit_after_tax(label: str) -> None:
    assert map_label(label, Statement.PNL) == "fin.pat"


@pytest.mark.unit
def test_loss_attributable_to_owners_is_not_the_group_figure() -> None:
    label = "Loss for the year attributable to non-controlling interests"
    assert map_label(label, Statement.PNL) != "fin.pat"


@pytest.mark.unit
@pytest.mark.parametrize(
    "label",
    ["Net cashflows from operating activities", "Net cashflow generated from operating activities"],
)
def test_one_word_cashflows_is_operating_cash_flow(label: str) -> None:
    assert map_label(label, Statement.CF) == "cf.net_cash_operating"
