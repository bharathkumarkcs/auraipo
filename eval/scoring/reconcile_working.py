"""Compare mapped workbook cells without reading unmapped worksheet values."""

from __future__ import annotations

import argparse
import csv
import json
import re
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

CELL = re.compile(r"^[A-Z]{1,3}[1-9][0-9]*$")


@dataclass(frozen=True)
class Reconciliation:
    metric: str
    our_value: str
    reference_value: str
    difference: str
    status: str


def _cell(book: Any, sheet: str, address: str) -> Any:
    if not CELL.fullmatch(address):
        raise ValueError(f"Invalid cell address: {address}")
    if sheet not in book.sheetnames:
        return None
    return book[sheet][address].value


def reconcile(
    ours_path: Path, reference_path: Path, mapping_path: Path
) -> list[Reconciliation]:
    mappings = json.loads(mapping_path.read_text(encoding="utf-8"))
    if not isinstance(mappings, list):
        raise TypeError("Mapping must be a JSON list")
    ours = load_workbook(ours_path, data_only=True, read_only=True)
    reference = load_workbook(reference_path, data_only=True, read_only=True)
    rows: list[Reconciliation] = []
    try:
        for item in mappings:
            our = _cell(ours, item["our_sheet"], item["our_cell"])
            ref = _cell(reference, item["reference_sheet"], item["reference_cell"])
            if our is None or ref is None:
                rows.append(
                    Reconciliation(
                        item["metric"],
                        "" if our is None else str(our),
                        "" if ref is None else str(ref),
                        "",
                        "NOT_MAPPED",
                    )
                )
                continue
            try:
                our_dec, ref_dec = Decimal(str(our)), Decimal(str(ref))
            except InvalidOperation:
                raise ValueError(
                    f"Mapped metric {item['metric']} is not numeric"
                ) from None
            difference = our_dec - ref_dec
            rows.append(
                Reconciliation(
                    item["metric"],
                    str(our_dec),
                    str(ref_dec),
                    str(difference),
                    "MATCH" if difference == 0 else "DIFFERENT",
                )
            )
    finally:
        ours.close()
        reference.close()
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("our_workbook", type=Path)
    parser.add_argument("reference_workbook", type=Path)
    parser.add_argument(
        "mapping", type=Path, help="JSON list of metric/sheet/cell mappings"
    )
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = reconcile(args.our_workbook, args.reference_workbook, args.mapping)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=(
                list(asdict(rows[0]).keys())
                if rows
                else list(Reconciliation.__dataclass_fields__)
            ),
        )
        writer.writeheader()
        writer.writerows(asdict(row) for row in rows)


if __name__ == "__main__":
    main()
