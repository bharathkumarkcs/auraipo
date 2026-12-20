"""NBFC and numbered-row label variants map to the headline keys (SYNTHETIC labels)."""

from __future__ import annotations

import pytest
from app.extract.financials import map_label
from app.extract.statements import Statement

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("label", "statement", "key"),
    [
        ("Profit after tax for the period/ year", Statement.PNL, "fin.pat"),
        ("Restated profit after tax for the year", Statement.PNL, "fin.pat"),
        ("I. Revenue from operations", Statement.PNL, "fin.revenue_from_operations"),
        ("Profit / (Loss) After Tax", Statement.SUMMARY, "fin.pat"),
        ("7. Profit / (Loss) After Tax", Statement.SUMMARY, "fin.pat"),
        ("Profit after tax for the period/ year", Statement.SUMMARY, "fin.pat"),
        ("Shareholders' Funds", Statement.BS, "bs.total_equity"),
    ],
)
def test_label_variant_maps(label: str, statement: Statement, key: str) -> None:
    assert map_label(label, statement) == key


@pytest.mark.parametrize("label", ["Profit before tax for the year", "Profit after tax margin"])
def test_near_misses_do_not_map_to_pat(label: str) -> None:
    assert map_label(label, Statement.SUMMARY) != "fin.pat"
