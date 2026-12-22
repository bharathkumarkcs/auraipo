"""Excel working with live formulas and exact OOXML Decimal inputs."""

from __future__ import annotations

import ast
import re
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import cast
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.workbook.defined_name import DefinedName

from app.calc.engine import FORMULA_REGISTRY, Fact, evaluate
from app.outputs.excel_metrics import label_for
from app.outputs.reproducible import normalise_ooxml

SHEETS = (
    "Summary",
    "Issue and Offer",
    "Financials",
    "Ratios",
    "Valuation",
    "Anchor",
    "Limits and Headroom",
    "Policy Tests",
    "Sources",
    "Exceptions",
)
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
CRORE = Decimal(10_000_000)
METRIC_HEADER = ("Metric", "Value (live formula)", "How it is calculated", "Formula", "₹ crore")


@dataclass(frozen=True)
class SourceInput:
    key: str
    value: Decimal
    file_name: str
    pdf_page_index: int
    printed_page: str
    source_cell: str
    as_on_date: date | None = None
    fact: Fact | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.value, Decimal) or not self.value.is_finite():
            raise TypeError("Source input must be finite Decimal")
        if self.pdf_page_index < 0 or not self.file_name or not self.source_cell:
            raise ValueError("Complete source citation required")


@dataclass(frozen=True)
class MetricSpec:
    metric_id: str
    formula_id: str
    inputs: Mapping[str, str]
    sheet: str


@dataclass(frozen=True)
class ExcelBuild:
    workbook: Workbook
    input_cells: Mapping[str, str]
    metric_cells: Mapping[str, tuple[str, str]]
    expected: Mapping[str, Decimal]
    inputs: Mapping[str, SourceInput]


def _render_expression(expression: str, refs: Mapping[str, str]) -> str:
    """Compile registry arithmetic to the exact Annex D.12 Excel grammar."""
    try:
        parsed = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ValueError("Unsupported registry formula") from exc

    functions = {
        "sum": "SUM",
        "min": "MIN",
        "max": "MAX",
        "abs": "ABS",
        "average": "AVERAGE",
        "ceil": "CEILING",
    }

    def render(node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            if node.id not in refs:
                raise ValueError(f"Unknown formula input: {node.id}")
            return refs[node.id]
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return str(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return "(-" + render(node.operand) + ")"
        if isinstance(node, ast.BinOp):
            operators = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/"}
            symbol = operators.get(type(node.op))
            if symbol is None:
                raise ValueError("Unsupported formula operator")
            return "(" + render(node.left) + symbol + render(node.right) + ")"
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            function = functions.get(node.func.id)
            if function is None or node.keywords:
                raise ValueError("Unsupported formula function")
            args = [render(arg) for arg in node.args]
            if function == "CEILING":
                args.append("1")
            return function + "(" + ",".join(args) + ")"
        raise ValueError("Unsupported formula token")

    return "=" + render(parsed.body)


def build_workbook(sources: tuple[SourceInput, ...], metrics: tuple[MetricSpec, ...]) -> ExcelBuild:
    book = Workbook()
    book.remove(book.active)
    for title in SHEETS:
        book.create_sheet(title)
    input_cells: dict[str, str] = {}
    input_map: dict[str, SourceInput] = {}
    source_sheet = book["Sources"]
    source_sheet.append(("Field key", "Accepted value", "Source"))
    for row, source in enumerate(sources, start=2):
        if source.key in input_map:
            raise ValueError("Duplicate source key")
        input_map[source.key] = source
        address = f"B{row}"
        input_cells[source.key] = address
        source_sheet.cell(row, 1, source.key)
        cell = source_sheet.cell(row, 2, str(source.value))
        cell.number_format = "#,##0.00########"
        cell.comment = Comment(
            f"File: {source.file_name}\nPDF page: {source.pdf_page_index}\n"
            f"Printed page: {source.printed_page}\nCell: {source.source_cell}",
            "AURA-IPO",
        )
        # The citation is also visible in a column, not only in the comment (R9).
        source_sheet.cell(
            row,
            3,
            f"{source.file_name}, PDF page {source.pdf_page_index}, "
            f"printed page {source.printed_page or 'Not available'}",
        )
        range_name = "IN_" + re.sub(r"[^A-Z0-9_]", "_", source.key.upper())
        if range_name in book.defined_names:
            raise ValueError("Duplicate named range")
        book.defined_names.add(DefinedName(range_name, attr_text=f"Sources!$B${row}"))

    metric_cells: dict[str, tuple[str, str]] = {}
    expected: dict[str, Decimal] = {}
    rows: dict[str, int] = {}
    for metric in metrics:
        if metric.metric_id in metric_cells:
            raise ValueError("Duplicate metric id")
        if metric.formula_id not in FORMULA_REGISTRY:
            raise ValueError("Unknown formula")
        if metric.sheet not in SHEETS or metric.sheet == "Sources":
            raise ValueError("Invalid metric sheet")
        refs = {
            operand: f"Sources!${input_cells[key][0]}${input_cells[key][1:]}"
            for operand, key in metric.inputs.items()
        }
        formula = _render_expression(FORMULA_REGISTRY[metric.formula_id].expression, refs)
        facts = {
            operand: input_map[key].fact
            or Fact(input_map[key].value, key, as_on_date=input_map[key].as_on_date)
            for operand, key in metric.inputs.items()
        }
        result = evaluate(metric.formula_id, facts)
        if result.status != "OK" or not isinstance(result.value, Decimal):
            raise ValueError(f"Formula blocked: {metric.formula_id}: {result.reason}")
        row = rows.get(metric.sheet, 1) + 1
        rows[metric.sheet] = row
        sheet = book[metric.sheet]
        if row == 2:
            for column, title in enumerate(METRIC_HEADER, start=1):
                sheet.cell(1, column, title)
        label, how = label_for(metric.metric_id)
        sheet.cell(row, 1, label)
        sheet.cell(row, 3, how)
        sheet.cell(row, 4, metric.formula_id)
        cell = sheet.cell(row, 2, formula)
        cell.number_format = '0.00"%"' if result.unit == "PERCENT" else "#,##0.00########"
        if result.flags:
            cell.comment = Comment("; ".join(result.flags), "AURA-IPO")
        metric_cells[metric.metric_id] = (metric.sheet, cell.coordinate)
        expected[metric.metric_id] = result.value
        if label.endswith("(₹)"):  # a rupee amount: also shown in crore for reading
            crore = (result.value / CRORE).quantize(Decimal("0.01"), ROUND_HALF_UP)
            crore_cell = sheet.cell(row, 5, crore)
            crore_cell.number_format = "#,##0.00"
    book["Summary"]["A1"] = (
        "SYNTHETIC working" if any("SYNTHETIC" in s.file_name for s in sources) else "IPO Working"
    )
    return ExcelBuild(book, input_cells, metric_cells, expected, input_map)


def _patch_numeric_xml(xml: bytes, values: Mapping[str, Decimal]) -> bytes:
    # This XML comes from an XLSX supplied to this utility, so reject DTD/entity declarations.
    if re.search(rb"<!\s*(?:DOCTYPE|ENTITY)\b", xml, re.IGNORECASE):
        raise ValueError("Workbook XML with DTD or entity declarations is not accepted")
    root = ET.fromstring(xml)  # nosec B314
    for cell in root.iter(f"{{{NS}}}c"):
        address = cell.attrib.get("r")
        if address is None or address not in values:
            continue
        cell.attrib["t"] = "n"
        for child in list(cell):
            if child.tag in {f"{{{NS}}}is", f"{{{NS}}}v"}:
                cell.remove(child)
        value = ET.SubElement(cell, f"{{{NS}}}v")
        value.text = str(values[address])
    return cast(bytes, ET.tostring(root, encoding="utf-8", xml_declaration=True))


def save_workbook(build: ExcelBuild, path: Path) -> None:
    """Save and replace openpyxl's 16-digit serialisation with exact Decimal XML."""
    if path.suffix.lower() != ".xlsx":
        raise ValueError("Excel path must end in .xlsx")
    path.parent.mkdir(parents=True, exist_ok=True)
    build.workbook.save(path)
    patches: dict[str, dict[str, Decimal]] = {
        "xl/worksheets/sheet9.xml": {
            address: build.inputs[key].value for key, address in build.input_cells.items()
        }
    }
    for metric_id, (sheet, address) in build.metric_cells.items():
        index = SHEETS.index(sheet) + 1
        patches.setdefault(f"xl/worksheets/sheet{index}.xml", {})[address] = build.expected[
            metric_id
        ]
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".xlsx", delete=False) as handle:
        temp_path = Path(handle.name)
    try:
        with ZipFile(path, "r") as source, ZipFile(temp_path, "w") as output:
            for info in source.infolist():
                payload = source.read(info.filename)
                if info.filename in patches:
                    payload = _patch_numeric_xml(payload, patches[info.filename])
                output.writestr(info, payload)
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)
    normalise_ooxml(path)
