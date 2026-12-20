"""Score a SYNTHETIC extractor stub against the unverified draft gold CSV."""

from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path

from eval.scoring.fields import Prediction, score_gold_csv


def run(gold_path: Path, stub_path: Path, report_path: Path) -> None:
    raw = json.loads(stub_path.read_text(encoding="utf-8"))
    if raw.get("label") != "SYNTHETIC_EXTRACTOR_STUB_NOT_MODEL_OUTPUT":
        raise ValueError("Only labelled synthetic extractor stubs may be scored here")
    predictions = {
        field_id: Prediction(
            Decimal(item["value"]) if item["value"] is not None else None,
            item["unit"],
            item["period"],
            item["basis"],
            item["page"],
        )
        for field_id, item in raw["predictions"].items()
    }
    scored = score_gold_csv(gold_path, predictions)
    with report_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            ("id", "stub_has_prediction", "value", "unit", "period", "basis", "page")
        )
        for field_id, result in scored.items():
            writer.writerow(
                (
                    field_id,
                    field_id in predictions,
                    *(
                        result.matches[key]
                        for key in ("value", "unit", "period", "basis", "page")
                    ),
                )
            )
    print(
        f"draft_rows={len(scored)} stub_predictions={len(predictions)} report={report_path}"
    )
    for field_id in predictions:
        print(f"{field_id}: {scored[field_id].matches}")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    run(
        root / "eval/gold/tonbo_rhp_gold_draft.csv",
        root / "eval/scoring/extractor_stub.json",
        root / "eval/scoring/tonbo_draft_stub_scores.csv",
    )
