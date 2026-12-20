"""Bank figures for the public regulation checks: keys and value checks."""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.policy.bank_figures import (
    BankFigureError,
    bank_figure_keys,
    label_for,
    parse_percentage,
)
from app.policy.catalog import load_policy_catalog


def test_public_packs_need_six_bank_figures_each_with_a_label() -> None:
    keys = bank_figure_keys(source.pack for source in load_policy_catalog().values())
    assert len(keys) == 6
    assert all(label_for(key) != key for key in keys)


def test_an_unknown_key_is_shown_as_itself() -> None:
    assert label_for("bank.something_new") == "bank.something_new"


@pytest.mark.parametrize(("raw", "expected"), [("0", "0"), ("12.5", "12.5"), (" 100 ", "100")])
def test_plain_percentages_are_read_exactly(raw: str, expected: str) -> None:
    assert parse_percentage(raw) == Decimal(expected)


@pytest.mark.parametrize("raw", ["", ".", "-1", "100.01", "1e2", "1.2.3", "NaN", "12.1234567"])
def test_other_values_are_refused(raw: str) -> None:
    with pytest.raises(BankFigureError):
        parse_percentage(raw)
