"""P10.1 exact field scorer for caller-supplied draft gold CSV files."""

from __future__ import annotations

import csv
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

FIELDS = ("value", "unit", "period", "basis", "page")
HEADERS = ("id", "value", "unit", "period", "basis")


@dataclass(frozen=True)
class Prediction:
    value: Decimal | str | None
    unit: str | None
    period: str | None
    basis: str | None
    page: str | None

    def __post_init__(self) -> None:
        if self.value is not None and not isinstance(self.value, (Decimal, str)):
            raise TypeError("Prediction value must be Decimal or text")
        if isinstance(self.value, Decimal) and not self.value.is_finite():
            raise ValueError("Prediction Decimal must be finite")


@dataclass(frozen=True)
class ScoredField:
    field_id: str
    matches: dict[str, bool]

    @property
    def all_match(self) -> bool:
        return all(self.matches.values())


def score_gold_csv(
    path: Path, predictions: Mapping[str, Prediction]
) -> dict[str, ScoredField]:
    """Compare each dimension exactly; missing predictions fail every dimension."""
    scored: dict[str, ScoredField] = {}
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if (
            reader.fieldnames is None
            or not set(HEADERS) <= set(reader.fieldnames)
            or not {"page", "pdf_page_index0"} & set(reader.fieldnames)
        ):
            raise ValueError("Gold CSV needs id, value, unit, period, basis and page")
        for row in reader:
            field_id = row["id"].strip()
            if not field_id or field_id in scored:
                raise ValueError("Gold CSV needs unique nonempty ids")
            raw_value = row["value"].strip()
            try:
                value: Decimal | str = Decimal(raw_value)
            except InvalidOperation:
                value = raw_value
            if isinstance(value, Decimal) and not value.is_finite():
                raise ValueError(f"Nonfinite gold value for {field_id}")
            page = row.get("page", row.get("pdf_page_index0", "")).strip()
            found = predictions.get(field_id)
            matches = {
                "value": found is not None and found.value == value,
                "unit": found is not None and found.unit == row["unit"].strip(),
                "period": found is not None and found.period == row["period"].strip(),
                "basis": found is not None and found.basis == row["basis"].strip(),
                "page": found is not None and found.page == page,
            }
            scored[field_id] = ScoredField(field_id, matches)
    return scored
