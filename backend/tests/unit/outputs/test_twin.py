"""T-TWN-01..20: own parser, saved workbook and tamper checks."""

from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from app.outputs.excel import (
    ExcelBuild,
    MetricSpec,
    SourceInput,
    build_workbook,
    save_workbook,
)
from app.outputs.twin import TwinMismatch, evaluate_formula, verify_workbook
from openpyxl import load_workbook


def test_twin_xml_reader_rejects_entity_declarations(tmp_path: Path) -> None:
    from app.outputs.twin import _xml_decimal

    path = tmp_path / "entity.xlsx"
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            '<!DOCTYPE x [<!ENTITY e "unsafe">]><worksheet/>',
        )
    with pytest.raises(TwinMismatch, match="DTD or entity"):
        _xml_decimal(path, 1, "A1")


def working(path: Path) -> ExcelBuild:
    build = build_workbook(
        (
            SourceInput(
                "post_issue_shares",
                Decimal("57282100"),
                "SYNTHETIC.rhp.pdf",
                140,
                "128",
                "A1",
            ),
            SourceInput("price", Decimal("700"), "SYNTHETIC.rhp.pdf", 15, "3", "B2"),
        ),
        (
            MetricSpec(
                "market_cap",
                "FM-16",
                {"post_issue_shares": "post_issue_shares", "price": "price"},
                "Valuation",
            ),
        ),
    )
    save_workbook(build, path)
    return build


def test_t_twn_01_saved_workbook_matches_registry(tmp_path: Path) -> None:
    path = tmp_path / "working.xlsx"
    build = working(path)
    assert verify_workbook(path, build).checked == ("market_cap",)


@pytest.mark.parametrize(
    ("formula", "expected"),
    [
        ("=SUM(1,2,3)", "6"),
        ("=MIN(3,1,2)", "1"),
        ("=MAX(3,1,2)", "3"),
        ("=ABS(-2)", "2"),
        ("=IF(1<2,3,4)", "3"),
        ("=IFERROR(1/0,5)", "5"),
        ("=ROUNDUP(1.234,2)", "1.24"),
        ("=CEILING(1.2,1)", "2"),
        ("=FLOOR(1.8,1)", "1"),
        ("=AVERAGE(1,2,3)", "2"),
        ("=AND(1,0)", "0"),
        ("=OR(1,0)", "1"),
    ],
    ids=[f"T-TWN-{n:02}" for n in range(2, 14)],
)
def test_supported_functions(formula: str, expected: str) -> None:
    assert evaluate_formula(formula, lambda name: Decimal(0)) == Decimal(expected)


@pytest.mark.parametrize(
    ("formula", "expected"),
    [("=1+2*3", "7"), ("=-(1+2)/3", "-1")],
    ids=["T-TWN-14", "T-TWN-15"],
)
def test_precedence(formula: str, expected: str) -> None:
    assert evaluate_formula(formula, lambda name: Decimal(0)) == Decimal(expected)


def test_t_twn_16_named_range() -> None:
    assert (
        evaluate_formula(
            "=IN_PRICE*2", lambda name: Decimal(7) if name == "IN_PRICE" else Decimal(0)
        )
        == 14
    )


def test_t_twn_17_tampered_formula(tmp_path: Path) -> None:
    path = tmp_path / "working.xlsx"
    build = working(path)
    book = load_workbook(path)
    book["Valuation"]["B2"] = "=Sources!$B$2*Sources!$B$3+1"
    book.save(path)
    with pytest.raises(TwinMismatch, match="TWIN_MISMATCH"):
        verify_workbook(path, build)


def test_t_twn_18_wrong_reference(tmp_path: Path) -> None:
    path = tmp_path / "working.xlsx"
    build = working(path)
    book = load_workbook(path)
    book["Valuation"]["B2"] = "=Sources!$B$2*Sources!$B$2"
    book.save(path)
    with pytest.raises(TwinMismatch, match="TWIN_MISMATCH"):
        verify_workbook(path, build)


def test_t_twn_19_unsupported_token(tmp_path: Path) -> None:
    path = tmp_path / "working.xlsx"
    build = working(path)
    book = load_workbook(path)
    book["Valuation"]["B2"] = "=Sources!$B$2^2"
    book.save(path)
    with pytest.raises(TwinMismatch, match="TWIN_MISMATCH"):
        verify_workbook(path, build)


def test_t_twn_20_cached_value_mismatch(tmp_path: Path) -> None:
    path = tmp_path / "working.xlsx"
    build = working(path)
    with ZipFile(path) as source:
        files = {item.filename: (item, source.read(item.filename)) for item in source.infolist()}
    name = "xl/worksheets/sheet5.xml"
    info, payload = files[name]
    root = ET.fromstring(payload)
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    for cell in root.iter(f"{{{ns}}}c"):
        if cell.attrib.get("r") == "B2":
            value_element = cell.find(f"{{{ns}}}v")
            assert value_element is not None
            value_element.text = "40097470001"
    files[name] = (info, ET.tostring(root))
    with ZipFile(path, "w") as output:
        for item, payload in files.values():
            output.writestr(item, payload)
    with pytest.raises(TwinMismatch, match="TWIN_MISMATCH"):
        verify_workbook(path, build)


def test_formula_without_input_comment_fails(tmp_path: Path) -> None:
    path = tmp_path / "working.xlsx"
    build = working(path)
    book = load_workbook(path)
    book["Sources"]["B2"].comment = None
    book.save(path)
    with pytest.raises(TwinMismatch, match="TWIN_MISMATCH"):
        verify_workbook(path, build)


def test_twin_uses_registry_decimal_precision_for_repeating_ratio() -> None:
    from decimal import localcontext

    with localcontext() as context:
        context.prec = 50
        expected = Decimal("572820") / Decimal("57282100") * Decimal(100)
    assert evaluate_formula("=572820/57282100*100", lambda name: Decimal(0)) == expected


def test_libreoffice_cache_rounding_does_not_change_exact_twin_result(
    tmp_path: Path,
) -> None:
    path = tmp_path / "lo_cache.xlsx"
    build = build_workbook(
        (
            SourceInput("existing_holding_shares", Decimal(0), "SYNTHETIC.rhp.pdf", 0, "0", "A1"),
            SourceInput("proposed_shares", Decimal(572820), "SYNTHETIC.rhp.pdf", 0, "0", "A2"),
            SourceInput(
                "post_issue_shares",
                Decimal(57282100),
                "SYNTHETIC.rhp.pdf",
                0,
                "0",
                "A3",
            ),
        ),
        (
            MetricSpec(
                "holding",
                "FM-25",
                {
                    "existing_holding_shares": "existing_holding_shares",
                    "proposed_shares": "proposed_shares",
                    "post_issue_shares": "post_issue_shares",
                },
                "Limits and Headroom",
            ),
        ),
    )
    save_workbook(build, path)
    with ZipFile(path) as source:
        files = {item.filename: (item, source.read(item.filename)) for item in source.infolist()}
    name = "xl/worksheets/sheet7.xml"
    info, payload = files[name]
    root = ET.fromstring(payload)
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    for cell in root.iter(f"{{{ns}}}c"):
        if cell.attrib.get("r") == "B2":
            value_element = cell.find(f"{{{ns}}}v")
            assert value_element is not None
            value_element.text = "0.999998254253947"
    files[name] = (info, ET.tostring(root))
    with ZipFile(path, "w") as output:
        for item, payload in files.values():
            output.writestr(item, payload)
    assert verify_workbook(path, build).status == "PASS"
