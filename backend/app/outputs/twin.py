"""Annex D.12 Formula Twin: own restricted parser and exact Decimal evaluator."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import (
    ROUND_CEILING,
    ROUND_FLOOR,
    ROUND_HALF_EVEN,
    ROUND_UP,
    Decimal,
    localcontext,
)
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from openpyxl import load_workbook

from app.outputs.excel import NS, SHEETS, ExcelBuild

TOKEN = re.compile(
    r"\s*(?:(?P<ref>(?:'[^']+'|[A-Za-z_][A-Za-z0-9_ ]*)!\$?[A-Z]+\$?[0-9]+|\$?[A-Z]+\$?[0-9]+)"
    r"|(?P<number>[0-9]+(?:\.[0-9]+)?)|(?P<name>[A-Za-z_][A-Za-z0-9_]*)"
    r"|(?P<op><=|>=|<>|[+\-*/<>=(),]))"
)
COMPARISONS = {"<", "<=", ">", ">=", "=", "<>"}
FUNCTIONS = {
    "SUM",
    "MIN",
    "MAX",
    "ABS",
    "IF",
    "IFERROR",
    "ROUNDUP",
    "CEILING",
    "FLOOR",
    "AVERAGE",
    "AND",
    "OR",
}


class TwinMismatch(ValueError):
    def __init__(self, reason: str) -> None:
        super().__init__(f"TWIN_MISMATCH: {reason}")


@dataclass(frozen=True)
class Expr:
    kind: str
    text: str
    args: tuple[Expr, ...] = ()


class Parser:
    def __init__(self, formula: str) -> None:
        if not formula.startswith("="):
            raise TwinMismatch("Not an Excel formula")
        source = formula[1:]
        self.tokens: list[str] = []
        position = 0
        while position < len(source):
            match = TOKEN.match(source, position)
            if match is None:
                raise TwinMismatch("Unsupported token")
            self.tokens.append(
                match.group("ref", "number", "name", "op")[
                    next(
                        index
                        for index, group in enumerate(("ref", "number", "name", "op"))
                        if match.group(group) is not None
                    )
                ]
            )
            position = match.end()
        self.position = 0

    def peek(self) -> str | None:
        return self.tokens[self.position] if self.position < len(self.tokens) else None

    def take(self) -> str:
        token = self.peek()
        if token is None:
            raise TwinMismatch("Incomplete formula")
        self.position += 1
        return token

    def parse(self) -> Expr:
        expression = self.comparison()
        if self.peek() is not None:
            raise TwinMismatch("Trailing formula token")
        return expression

    def comparison(self) -> Expr:
        left = self.expression()
        if self.peek() in COMPARISONS:
            operator = self.take()
            return Expr("compare", operator, (left, self.expression()))
        return left

    def expression(self) -> Expr:
        left = self.term()
        while self.peek() in {"+", "-"}:
            operator = self.take()
            left = Expr("binary", operator, (left, self.term()))
        return left

    def term(self) -> Expr:
        left = self.factor()
        while self.peek() in {"*", "/"}:
            operator = self.take()
            left = Expr("binary", operator, (left, self.factor()))
        return left

    def factor(self) -> Expr:
        token = self.take()
        if token == "-":
            return Expr("negate", "-", (self.factor(),))
        if token == "(":
            node = self.comparison()
            if self.take() != ")":
                raise TwinMismatch("Missing closing parenthesis")
            return node
        if token[0].isdigit():
            return Expr("number", token)
        if self.peek() == "(":
            if token.upper() not in FUNCTIONS:
                raise TwinMismatch("Unsupported function")
            self.take()
            args: list[Expr] = []
            if self.peek() != ")":
                args.append(self.comparison())
                while self.peek() == ",":
                    self.take()
                    args.append(self.comparison())
            if self.take() != ")":
                raise TwinMismatch("Missing function parenthesis")
            return Expr("call", token.upper(), tuple(args))
        return Expr("reference", token)


def _decimal(value: Decimal | bool) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(int(value))


def _evaluate(node: Expr, resolve: Callable[[str], Decimal]) -> Decimal | bool:
    if node.kind == "number":
        return Decimal(node.text)
    if node.kind == "reference":
        return resolve(node.text)
    if node.kind == "negate":
        return -_decimal(_evaluate(node.args[0], resolve))
    if node.kind == "binary":
        left, right = (_decimal(_evaluate(arg, resolve)) for arg in node.args)
        if node.text == "+":
            return left + right
        if node.text == "-":
            return left - right
        if node.text == "*":
            return left * right
        if right == 0:
            raise ZeroDivisionError
        return left / right
    if node.kind == "compare":
        left, right = (_decimal(_evaluate(arg, resolve)) for arg in node.args)
        return {
            "<": left < right,
            "<=": left <= right,
            ">": left > right,
            ">=": left >= right,
            "=": left == right,
            "<>": left != right,
        }[node.text]
    if node.kind == "call":
        if node.text == "IF":
            if len(node.args) != 3:
                raise TwinMismatch("IF arity")
            branch = 1 if _decimal(_evaluate(node.args[0], resolve)) != 0 else 2
            return _evaluate(node.args[branch], resolve)
        if node.text == "IFERROR":
            if len(node.args) != 2:
                raise TwinMismatch("IFERROR arity")
            try:
                return _evaluate(node.args[0], resolve)
            except (ArithmeticError, ZeroDivisionError):
                return _evaluate(node.args[1], resolve)
        values = [_decimal(_evaluate(arg, resolve)) for arg in node.args]
        if node.text == "SUM":
            return sum(values, Decimal(0))
        if node.text == "MIN" and values:
            return min(values)
        if node.text == "MAX" and values:
            return max(values)
        if node.text == "AVERAGE" and values:
            return sum(values, Decimal(0)) / Decimal(len(values))
        if node.text == "ABS" and len(values) == 1:
            return abs(values[0])
        if node.text == "AND":
            return all(value != 0 for value in values)
        if node.text == "OR":
            return any(value != 0 for value in values)
        if node.text == "ROUNDUP" and len(values) == 2:
            if values[1] != values[1].to_integral_value():
                raise TwinMismatch("ROUNDUP digits")
            return values[0].quantize(Decimal(1).scaleb(-int(values[1])), rounding=ROUND_UP)
        if node.text in {"CEILING", "FLOOR"} and len(values) == 2 and values[1] > 0:
            rounding = ROUND_CEILING if node.text == "CEILING" else ROUND_FLOOR
            return (values[0] / values[1]).to_integral_value(rounding=rounding) * values[1]
        raise TwinMismatch("Unsupported function arity")
    raise TwinMismatch("Unsupported expression")


def evaluate_formula(formula: str, resolve: Callable[[str], Decimal]) -> Decimal:
    try:
        with localcontext() as context:
            context.prec = 50
            return _decimal(_evaluate(Parser(formula).parse(), resolve))
    except (ArithmeticError, ValueError, ZeroDivisionError) as exc:
        if isinstance(exc, TwinMismatch):
            raise
        raise TwinMismatch(str(exc)) from exc


def _xml_decimal(path: Path, sheet_index: int, address: str) -> Decimal:
    with ZipFile(path) as archive:
        xml = archive.read(f"xl/worksheets/sheet{sheet_index}.xml")
    # Workbook XML is untrusted input; refuse declarations before using ElementTree.
    if re.search(rb"<!\s*(?:DOCTYPE|ENTITY)\b", xml, re.IGNORECASE):
        raise TwinMismatch("Workbook XML with DTD or entity declarations is not accepted")
    root = ET.fromstring(xml)  # nosec B314
    for cell in root.iter(f"{{{NS}}}c"):
        if cell.attrib.get("r") == address:
            value = cell.find(f"{{{NS}}}v")
            if value is None or value.text is None:
                raise TwinMismatch("Cell has no exact numeric value")
            return Decimal(value.text)
    raise TwinMismatch("Referenced cell absent")


@dataclass(frozen=True)
class TwinResult:
    checked: tuple[str, ...]
    status: str = "PASS"


def _cached_value_matches_display(expected: Decimal, cached: Decimal, number_format: str) -> bool:
    """Spreadsheet caches use binary arithmetic; compare at the cell's visible precision."""
    decimal_part = re.search(r"\.([0#]+)", number_format)
    places = len(decimal_part.group(1)) if decimal_part else 0
    quantum = Decimal(1).scaleb(-places)
    with localcontext() as context:
        context.prec = max(100, len(expected.as_tuple().digits) + places + 2)
        return expected.quantize(quantum, rounding=ROUND_HALF_EVEN) == cached.quantize(
            quantum, rounding=ROUND_HALF_EVEN
        )


def verify_workbook(path: Path, build: ExcelBuild) -> TwinResult:
    book = load_workbook(path, data_only=False)
    metrics_by_location = {location: key for key, location in build.metric_cells.items()}
    found: list[str] = []
    for sheet in book.worksheets:
        for row in sheet:
            for cell in row:
                if cell.data_type != "f":
                    continue
                location = (sheet.title, cell.coordinate)
                metric_id = metrics_by_location.get(location)
                if metric_id is None:
                    raise TwinMismatch("Unregistered formula")

                def resolve(token: str, active_sheet: str = sheet.title) -> Decimal:
                    if "!" not in token and token in book.defined_names:
                        token = book.defined_names[token].attr_text
                    if "!" in token:
                        sheet_name, address = token.split("!", 1)
                        sheet_name = sheet_name.strip("'")
                    else:
                        sheet_name, address = active_sheet, token
                    address = address.replace("$", "")
                    if (
                        sheet_name not in book.sheetnames
                        or book[sheet_name][address].comment is None
                    ):
                        raise TwinMismatch("Reference lacks input comment")
                    return _xml_decimal(path, book.sheetnames.index(sheet_name) + 1, address)

                computed = evaluate_formula(str(cell.value), resolve)
                expected = build.expected[metric_id]
                cached = _xml_decimal(path, SHEETS.index(sheet.title) + 1, cell.coordinate)
                if computed != expected or not _cached_value_matches_display(
                    expected, cached, cell.number_format
                ):
                    raise TwinMismatch(f"{metric_id}: formula or cache differs from registry")
                found.append(metric_id)
    if set(found) != set(build.metric_cells):
        raise TwinMismatch("Missing formula")
    return TwinResult(tuple(found))
