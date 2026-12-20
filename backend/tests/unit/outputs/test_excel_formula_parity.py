"""Recalculate every SYNTHETIC workbook formula with Decimal from saved OOXML."""

from __future__ import annotations

import ast
import re
from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path
from zipfile import ZipFile

from app.calc.engine import FORMULA_REGISTRY
from app.outputs.excel import MetricSpec, SourceInput, build_workbook, save_workbook
from openpyxl import load_workbook


def _decimal_formula(formula: str, inputs: dict[str, Decimal]) -> Decimal:
    expression = re.sub(
        r"Sources!\$B\$(\d+)",
        lambda match: f"v{match.group(1)}",
        formula.removeprefix("="),
    )

    def calculate(node: ast.AST) -> Decimal:
        if isinstance(node, ast.Name):
            return inputs[node.id]
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return Decimal(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -calculate(node.operand)
        if isinstance(node, ast.BinOp):
            left, right = calculate(node.left), calculate(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            args = [calculate(arg) for arg in node.args]
            if node.func.id == "ABS":
                return abs(args[0])
            if node.func.id == "AVERAGE":
                return sum(args, Decimal(0)) / Decimal(len(args))
            if node.func.id == "MAX":
                return max(args)
            if node.func.id == "MIN":
                return min(args)
            if node.func.id == "CEILING":
                return args[0].to_integral_value(rounding="ROUND_CEILING")
        raise AssertionError(f"Unsupported saved formula: {ast.dump(node)}")

    with localcontext() as context:
        context.prec = 50
        return calculate(ast.parse(expression, mode="eval").body)


def test_all_saved_formula_cells_equal_python_decimal(tmp_path: Path) -> None:
    amounts = {
        "post_issue_shares": "1000",
        "price": "25",
        "net_worth": "30000",
        "fresh_shares": "300",
        "ofs_shares": "700",
    }
    sources = tuple(
        SourceInput(key, Decimal(value), "SYNTHETIC.pdf", 0, "1", f"A{row}")
        for row, (key, value) in enumerate(amounts.items(), 1)
    )
    metrics = (
        MetricSpec(
            "market_cap",
            "FM-16",
            {"post_issue_shares": "post_issue_shares", "price": "price"},
            "Valuation",
        ),
        MetricSpec(
            "nav",
            "FM-15",
            {"net_worth": "net_worth", "post_issue_shares": "post_issue_shares"},
            "Ratios",
        ),
        MetricSpec(
            "issue_size",
            "FM-21",
            {"price": "price", "fresh_shares": "fresh_shares", "ofs_shares": "ofs_shares"},
            "Issue and Offer",
        ),
    )
    build = build_workbook(sources, metrics)
    path = tmp_path / "SYNTHETIC.xlsx"
    save_workbook(build, path)
    book = load_workbook(path, data_only=False)
    with ZipFile(path) as archive:
        assert archive.testzip() is None
    inputs = {
        f"v{cell[1:]}": source.value
        for key, cell in build.input_cells.items()
        for source in (build.inputs[key],)
    }
    checked = 0
    equal = 0
    for metric, (sheet, cell) in build.metric_cells.items():
        formula = book[sheet][cell].value
        assert isinstance(formula, str) and formula.startswith("=")
        checked += 1
        equal += _decimal_formula(formula, inputs) == build.expected[metric]
    assert (checked, equal) == (3, 3)


def test_all_bank_working_formula_cells_equal_python_decimal(tmp_path: Path) -> None:
    formula_ids = [f"FM-{number}" for number in range(40, 77)]
    names = sorted(
        {
            node.id
            for formula_id in formula_ids
            for node in ast.walk(ast.parse(FORMULA_REGISTRY[formula_id].expression, mode="eval"))
            if isinstance(node, ast.Name)
        }
    )
    amounts = {name: Decimal(10) for name in names}
    amounts.update(
        {
            "issue_size": Decimal(1000),
            "anchor_amount": Decimal(200),
            "price_upper": Decimal(20),
            "price_lower": Decimal(15),
            "issue_price": Decimal(20),
            "listing_price": Decimal(25),
            "post_issue_shares": Decimal(1000),
            "face_value": Decimal(1),
            "blocked_days": Decimal(30),
            "proposal_amount": Decimal(120),
            "funding_cost": Decimal(1),
        }
    )
    sources = tuple(
        SourceInput(name, value, "SYNTHETIC.pdf", 0, "1", f"A{row}")
        for row, (name, value) in enumerate(amounts.items(), 1)
    )
    metrics = tuple(
        MetricSpec(
            formula_id,
            formula_id,
            {
                node.id: node.id
                for node in ast.walk(
                    ast.parse(FORMULA_REGISTRY[formula_id].expression, mode="eval")
                )
                if isinstance(node, ast.Name)
            },
            "Ratios",
        )
        for formula_id in formula_ids
    )
    build = build_workbook(sources, metrics)
    path = tmp_path / "SYNTHETIC-bank-working.xlsx"
    save_workbook(build, path)
    book = load_workbook(path, data_only=False)
    inputs = {f"v{cell[1:]}": build.inputs[key].value for key, cell in build.input_cells.items()}
    checked = 0
    equal = 0
    for metric, (sheet, cell) in build.metric_cells.items():
        formula = book[sheet][cell].value
        assert isinstance(formula, str) and formula.startswith("=")
        checked += 1
        equal += _decimal_formula(formula, inputs) == build.expected[metric]
    assert (checked, equal) == (37, 37)


def test_annex_b_saved_formula_cells_equal_python_decimal(tmp_path: Path) -> None:
    formula_ids = [
        *[f"FM-{number:02}" for number in range(1, 30)],
        "FM-31",
        "FM-36",
        "FM-37",
        "FM-38",
    ]
    names = sorted(
        {
            node.id
            for formula_id in formula_ids
            for node in ast.walk(ast.parse(FORMULA_REGISTRY[formula_id].expression, mode="eval"))
            if isinstance(node, ast.Name)
            and node.id not in {"abs", "average", "max", "min", "ceil"}
        }
    )
    amounts = {name: Decimal(10) for name in names}
    amounts.update(
        {
            "rev": Decimal(100),
            "rev_prior": Decimal(80),
            "pat": Decimal(20),
            "pat_prior": Decimal(10),
            "price": Decimal(25),
            "post_issue_shares": Decimal(1000),
            "days_in_period": Decimal(365),
            "limit": Decimal(1000),
            "existing_exposure": Decimal(100),
            "proposed_amount": Decimal(50),
            "max_shares": Decimal(100),
            "acquisition_price": Decimal(100),
            "stop_loss_pct": Decimal(5),
        }
    )
    sources = tuple(
        SourceInput(name, value, "SYNTHETIC.pdf", 0, "1", f"A{row}", date(2025, 3, 31))
        for row, (name, value) in enumerate(amounts.items(), 1)
    )
    metrics = tuple(
        MetricSpec(
            formula_id,
            formula_id,
            {
                node.id: node.id
                for node in ast.walk(
                    ast.parse(FORMULA_REGISTRY[formula_id].expression, mode="eval")
                )
                if isinstance(node, ast.Name)
                and node.id not in {"abs", "average", "max", "min", "ceil"}
            },
            "Ratios",
        )
        for formula_id in formula_ids
    )
    build = build_workbook(sources, metrics)
    path = tmp_path / "SYNTHETIC-annex-b.xlsx"
    save_workbook(build, path)
    book = load_workbook(path, data_only=False)
    inputs = {f"v{cell[1:]}": build.inputs[key].value for key, cell in build.input_cells.items()}
    checked = 0
    equal = 0
    for metric, (sheet, cell) in build.metric_cells.items():
        formula = book[sheet][cell].value
        assert isinstance(formula, str) and formula.startswith("=")
        checked += 1
        equal += _decimal_formula(formula, inputs) == build.expected[metric]
    assert (checked, equal) == (33, 33)
