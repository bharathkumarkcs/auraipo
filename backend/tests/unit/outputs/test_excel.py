"""T-OUT-01..10: synthetic Excel working contract."""

from datetime import date
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

import pytest
from app.outputs.excel import (
    SHEETS,
    ExcelBuild,
    MetricSpec,
    SourceInput,
    build_workbook,
    save_workbook,
)
from openpyxl import load_workbook


def test_xml_patch_rejects_entity_declarations() -> None:
    from app.outputs.excel import _patch_numeric_xml

    with pytest.raises(ValueError, match="DTD or entity"):
        _patch_numeric_xml(b'<!DOCTYPE x [<!ENTITY e "unsafe">]><worksheet/>', {})


def sample() -> ExcelBuild:
    sources = (
        SourceInput(
            "post_issue_shares",
            Decimal("57282100"),
            "SYNTHETIC.rhp.pdf",
            140,
            "128",
            "A1",
            date(2026, 9, 30),
        ),
        SourceInput(
            "price",
            Decimal("700"),
            "SYNTHETIC.rhp.pdf",
            15,
            "3",
            "B2",
            date(2026, 9, 30),
        ),
        SourceInput(
            "precise",
            Decimal("12345678901234567890.123456789"),
            "SYNTHETIC.rhp.pdf",
            20,
            "8",
            "C4",
        ),
    )
    metrics = (
        MetricSpec(
            "market_cap",
            "FM-16",
            {"post_issue_shares": "post_issue_shares", "price": "price"},
            "Valuation",
        ),
    )
    return build_workbook(sources, metrics)


def test_t_out_01_required_sheets() -> None:
    assert sample().workbook.sheetnames == list(SHEETS)


def test_t_out_02_live_formula_references_input_cells() -> None:
    build = sample()
    sheet, cell = build.metric_cells["market_cap"]
    value = build.workbook[sheet][cell].value
    assert value.startswith("=")
    assert "Sources!$B$2" in value and "Sources!$B$3" in value


def test_t_out_03_every_input_has_full_citation_comment() -> None:
    build = sample()
    for key, cell in build.input_cells.items():
        comment = build.workbook["Sources"][cell].comment.text
        assert "SYNTHETIC.rhp.pdf" in comment, key
        assert "PDF page:" in comment and "Printed page:" in comment and "Cell:" in comment


def test_t_out_04_main_input_named_range() -> None:
    build = sample()
    assert "IN_POST_ISSUE_SHARES" in build.workbook.defined_names


def test_t_out_05_expected_metric_is_exact_decimal() -> None:
    assert sample().expected["market_cap"] == Decimal("40097470000")


def test_t_out_06_numeric_format_on_input_and_metric() -> None:
    build = sample()
    assert build.workbook["Sources"]["B2"].number_format != "General"
    assert build.workbook["Valuation"]["B2"].number_format != "General"


def test_t_out_07_saved_workbook_retains_formula(tmp_path: Path) -> None:
    path = tmp_path / "working.xlsx"
    save_workbook(sample(), path)
    assert load_workbook(path, data_only=False)["Valuation"]["B2"].value.startswith("=")


def test_t_out_08_saved_numeric_xml_keeps_full_precision(tmp_path: Path) -> None:
    path = tmp_path / "working.xlsx"
    save_workbook(sample(), path)
    with ZipFile(path) as archive:
        xml = archive.read("xl/worksheets/sheet9.xml").decode()
    assert "12345678901234567890.123456789" in xml


def test_t_out_09_source_objects_are_unchanged() -> None:
    source = SourceInput("price", Decimal("700"), "SYNTHETIC.rhp.pdf", 15, "3", "B2")
    build_workbook((source,), ())
    assert source.value == Decimal("700")


def test_t_out_10_unknown_formula_rejected() -> None:
    with pytest.raises(ValueError, match="formula"):
        build_workbook(
            (SourceInput("x", Decimal(1), "SYNTHETIC", 0, "0", "A1"),),
            (MetricSpec("m", "FM-99", {"x": "x"}, "Valuation"),),
        )
