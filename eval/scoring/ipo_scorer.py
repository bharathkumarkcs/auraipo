"""Generic multi-IPO scorer for AURA-IPO (P10.1 / T1).

Supports any IPO gold CSV and prediction file (JSON or CSV), optional key mapping,
dev/hold-out split tracking with single-shot non-overwrite enforcement for hold-out runs,
per-field-group accuracy, separate NOT_DISCLOSED scoring, and citation correctness.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml
from eval.scoring.fields import FIELDS, Prediction

ALLOWED_TOTAL_KEYS = ("match", "mismatch", "no_prediction", "no_mapping")
VALID_SPLITS = ("dev", "holdout")
DIMENSIONS = (*FIELDS, "cell")


@dataclass(frozen=True)
class RichPrediction:
    value: Decimal | str | None
    unit: str | None
    period: str | None
    basis: str | None
    page: str | None
    cell: str | None = None
    status: str | None = None
    quote: str | None = None

    def to_prediction(self) -> Prediction:
        return Prediction(
            value=self.value,
            unit=self.unit,
            period=self.period,
            basis=self.basis,
            page=self.page,
        )


@dataclass(frozen=True)
class RowScore:
    field_id: str
    key: str
    dictionary_key: str
    field_group: str
    row_type: str
    is_not_disclosed: bool
    value: str
    unit: str
    period: str
    basis: str
    page: str
    cell: str
    gold_page: str
    predicted_page: str | None

    @property
    def dimensions(self) -> dict[str, str]:
        return {
            "value": self.value,
            "unit": self.unit,
            "period": self.period,
            "basis": self.basis,
            "page": self.page,
        }


@dataclass(frozen=True)
class GroupStats:
    group: str
    total_rows: int
    mapped_rows: int
    unmapped_rows: int
    disclosed_rows: int
    not_disclosed_rows: int
    value_match: int
    value_mismatch: int
    value_no_prediction: int
    unit_match: int
    period_match: int
    basis_match: int
    page_match: int
    all_dimensions_match: int
    disclosed_accuracy: Decimal | None


@dataclass(frozen=True)
class CitationStats:
    page_predicted: int
    page_matched: int
    page_correctness: Decimal | None
    cell_predicted: int
    cell_matched: int
    cell_correctness: Decimal | None


@dataclass(frozen=True)
class IpoScoreReport:
    ipo_name: str
    split: str
    gold_sha256: str
    prediction_sha256: str
    key_map_sha256: str
    rows: dict[str, RowScore]
    disclosed_totals: dict[str, int]
    not_disclosed_totals: dict[str, int]
    dimension_totals: dict[str, dict[str, int]]
    group_stats: dict[str, GroupStats]
    citations: CitationStats


def _parse_value(raw: object) -> Decimal | str | None:
    if raw is None:
        return None
    if isinstance(raw, bool):
        return str(raw)
    if isinstance(raw, Decimal):
        if not raw.is_finite():
            raise ValueError("Nonfinite Decimal value")
        return raw
    if isinstance(raw, int):
        return Decimal(raw)
    if not isinstance(raw, str):
        raise TypeError("Numeric values must be Decimal, int, or string")
    text = raw.strip()
    if not text:
        return None
    try:
        dec = Decimal(text)
    except InvalidOperation:
        return text
    if not dec.is_finite():
        raise ValueError("Nonfinite numeric value")
    return dec


def _opt_str(raw: object) -> str | None:
    if raw is None:
        return None
    return str(raw).strip()


def _is_not_disclosed_gold(row_type: str, raw_value: str) -> bool:
    if row_type.strip().lower() == "not_disclosed":
        return True
    upper = raw_value.strip().upper()
    return upper == "NOT_DISCLOSED" or upper.startswith(("NOT_DISCLOSED ", "NOT_DISCLOSED("))


def _is_not_disclosed_pred(pred: RichPrediction) -> bool:
    if pred.status and pred.status.strip().upper() == "NOT_DISCLOSED":
        return True
    if isinstance(pred.value, str):
        upper = pred.value.strip().upper()
        return upper == "NOT_DISCLOSED" or upper.startswith("NOT_DISCLOSED")
    return False


def _load_key_map(path: Path | None) -> tuple[dict[str, str], str]:
    if path is None:
        return {}, "NONE"
    raw_bytes = path.read_bytes()
    data = yaml.safe_load(raw_bytes.decode("utf-8")) or {}
    mapped_raw = data.get("mapped", {})
    mapping: dict[str, str] = {}
    if isinstance(mapped_raw, Mapping):
        for gold_key, entry in mapped_raw.items():
            if isinstance(entry, Mapping) and entry.get("dictionary_key"):
                mapping[str(gold_key)] = str(entry["dictionary_key"])
    return mapping, hashlib.sha256(raw_bytes).hexdigest()


def _resolve_mapped_key(gold_key: str, mapping: Mapping[str, str]) -> str | None:
    if gold_key in mapping:
        return mapping[gold_key]
    base_key = gold_key.split("[", 1)[0]
    return mapping.get(base_key)


def _prediction_from_mapping(item: Mapping[str, object]) -> RichPrediction:
    status = _opt_str(item.get("status"))
    raw_val = item.get("value")
    val = _parse_value(raw_val)
    if val is None and status and status.upper() == "NOT_DISCLOSED":
        val = "NOT_DISCLOSED"
    page_raw = item.get("page", item.get("pdf_page_index0"))
    return RichPrediction(
        value=val,
        unit=_opt_str(item.get("unit")),
        period=_opt_str(item.get("period")),
        basis=_opt_str(item.get("basis")),
        page=_opt_str(page_raw),
        cell=_opt_str(item.get("cell")),
        status=status,
        quote=_opt_str(item.get("quote")),
    )


def load_predictions(path: Path) -> tuple[dict[str, RichPrediction], str]:
    """Load predictions from JSON or CSV without using float."""
    raw_bytes = path.read_bytes()
    sha = hashlib.sha256(raw_bytes).hexdigest()
    suffix = path.suffix.lower()
    predictions: dict[str, RichPrediction] = {}

    if suffix == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames is None or "id" not in reader.fieldnames:
                raise ValueError("Prediction CSV requires an 'id' column")
            for row in reader:
                field_id = row["id"].strip()
                if not field_id:
                    raise ValueError("Prediction CSV contains empty id")
                if field_id in predictions:
                    raise ValueError("Prediction CSV contains duplicate id")
                predictions[field_id] = _prediction_from_mapping(row)
        return predictions, sha

    if suffix == ".json":
        payload = json.loads(
            raw_bytes.decode("utf-8"),
            parse_float=Decimal,
        )
        if isinstance(payload, Mapping):
            items_map = payload.get("predictions", payload)
            if isinstance(items_map, Mapping):
                for field_id, entry in items_map.items():
                    if not isinstance(entry, Mapping):
                        raise TypeError("Prediction entry must be a mapping")
                    predictions[str(field_id).strip()] = _prediction_from_mapping(entry)
                return predictions, sha
            if isinstance(items_map, list):
                payload = items_map
            else:
                raise TypeError("Prediction JSON 'predictions' must be mapping or list")

        if isinstance(payload, list):
            for entry in payload:
                if not isinstance(entry, Mapping) or not entry.get("id"):
                    raise ValueError("Prediction list entry requires 'id'")
                field_id = str(entry["id"]).strip()
                if field_id in predictions:
                    raise ValueError("Prediction list contains duplicate id")
                predictions[field_id] = _prediction_from_mapping(entry)
            return predictions, sha

        raise ValueError("Unsupported prediction JSON structure")

    raise ValueError("Prediction file must be .json or .csv")


def _score_dim(predicted: str | None, expected: str) -> str:
    if predicted is None:
        return "NO_PREDICTION"
    return "MATCH" if predicted == expected else "MISMATCH"


def score_ipo(
    gold_path: Path,
    prediction_path: Path,
    *,
    split: str = "dev",
    ipo_name: str | None = None,
    gold_key_map_path: Path | None = None,
) -> IpoScoreReport:
    """Score predictions against a gold CSV for any IPO."""
    if split not in VALID_SPLITS:
        raise ValueError("split must be 'dev' or 'holdout'")
    if split == "dev" and "gold_holdout" in {part.lower() for part in gold_path.parts}:
        raise ValueError("Hold-out gold path requires split='holdout' (--holdout)")

    gold_bytes = gold_path.read_bytes()
    gold_sha = hashlib.sha256(gold_bytes).hexdigest()
    predictions, pred_sha = load_predictions(prediction_path)
    mapping, key_map_sha = _load_key_map(gold_key_map_path)

    with gold_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None:
            raise ValueError("Gold CSV is empty")
        required = {"id", "value", "unit", "period", "basis"}
        if not required <= set(reader.fieldnames) or not (
            {"page", "pdf_page_index0"} & set(reader.fieldnames)
        ):
            raise ValueError("Gold CSV needs id, value, unit, period, basis and page")
        gold_rows = list(reader)

    rows: dict[str, RowScore] = {}
    disclosed_totals: dict[str, int] = dict.fromkeys(ALLOWED_TOTAL_KEYS, 0)
    not_disclosed_totals: dict[str, int] = dict.fromkeys(ALLOWED_TOTAL_KEYS, 0)
    page_predicted = 0
    page_matched = 0
    cell_predicted = 0
    cell_matched = 0

    for row in gold_rows:
        field_id = row["id"].strip()
        if not field_id or field_id in rows:
            raise ValueError("Gold CSV needs unique nonempty ids")
        key = row.get("key", field_id).strip() or field_id
        field_group = key.split(".", 1)[0] if "." in key else "unknown"
        row_type = row.get("type", "").strip()
        raw_gold_val = row["value"].strip()
        is_nd = _is_not_disclosed_gold(row_type, raw_gold_val)
        gold_page = row.get("pdf_page_index0", row.get("page", "")).strip()
        gold_cell = row.get("cell", "").strip()

        dict_key = _resolve_mapped_key(key, mapping) if gold_key_map_path is not None else key
        if dict_key is None:
            rows[field_id] = RowScore(
                field_id=field_id,
                key=key,
                dictionary_key="NO_MAPPING",
                field_group=field_group,
                row_type=row_type,
                is_not_disclosed=is_nd,
                value="NO_MAPPING",
                unit="NO_MAPPING",
                period="NO_MAPPING",
                basis="NO_MAPPING",
                page="NO_MAPPING",
                cell="NO_MAPPING",
                gold_page=gold_page,
                predicted_page=None,
            )
            if is_nd:
                not_disclosed_totals["no_mapping"] += 1
            else:
                disclosed_totals["no_mapping"] += 1
            continue

        pred = predictions.get(field_id)
        unit_status = _score_dim(pred.unit if pred else None, row["unit"].strip())
        period_status = _score_dim(pred.period if pred else None, row["period"].strip())
        basis_status = _score_dim(pred.basis if pred else None, row["basis"].strip())
        page_status = _score_dim(pred.page if pred else None, gold_page)

        if pred is not None and pred.page is not None:
            page_predicted += 1
            if page_status == "MATCH":
                page_matched += 1

        if gold_cell and pred is not None and pred.cell is not None:
            cell_status = _score_dim(pred.cell, gold_cell)
            cell_predicted += 1
            if cell_status == "MATCH":
                cell_matched += 1
        elif pred is not None and pred.cell is not None and not gold_cell:
            cell_status = "NO_GOLD_CELL"
        else:
            cell_status = "NO_PREDICTION"

        if is_nd:
            if pred is None or (pred.value is None and not _is_not_disclosed_pred(pred)):
                val_status = "NOT_DISCLOSED_NO_PREDICTION"
                not_disclosed_totals["no_prediction"] += 1
            elif _is_not_disclosed_pred(pred):
                val_status = "NOT_DISCLOSED_MATCH"
                not_disclosed_totals["match"] += 1
            else:
                val_status = "NOT_DISCLOSED_MISMATCH"
                not_disclosed_totals["mismatch"] += 1
        else:
            gold_val = _parse_value(raw_gold_val)
            if pred is None or pred.value is None:
                val_status = "NO_PREDICTION"
                disclosed_totals["no_prediction"] += 1
            elif pred.value == gold_val:
                val_status = "MATCH"
                disclosed_totals["match"] += 1
            else:
                val_status = "MISMATCH"
                disclosed_totals["mismatch"] += 1

        rows[field_id] = RowScore(
            field_id=field_id,
            key=key,
            dictionary_key=dict_key,
            field_group=field_group,
            row_type=row_type,
            is_not_disclosed=is_nd,
            value=val_status,
            unit=unit_status,
            period=period_status,
            basis=basis_status,
            page=page_status,
            cell=cell_status,
            gold_page=gold_page,
            predicted_page=pred.page if pred else None,
        )

    dim_totals: dict[str, dict[str, int]] = {}
    for dim in FIELDS:
        counts = Counter(r.dimensions[dim] for r in rows.values())
        dim_totals[dim] = dict(sorted(counts.items()))

    groups: dict[str, list[RowScore]] = {}
    for r in rows.values():
        groups.setdefault(r.field_group, []).append(r)

    group_stats: dict[str, GroupStats] = {}
    for grp in sorted(groups):
        items = groups[grp]
        mapped_items = [r for r in items if r.value != "NO_MAPPING"]
        disclosed_mapped = [r for r in mapped_items if not r.is_not_disclosed]
        v_match = sum(1 for r in disclosed_mapped if r.value == "MATCH")
        v_mismatch = sum(1 for r in disclosed_mapped if r.value == "MISMATCH")
        v_nopred = sum(1 for r in disclosed_mapped if r.value == "NO_PREDICTION")
        denom = len(disclosed_mapped)
        acc = (Decimal(v_match) / Decimal(denom)) if denom > 0 else None
        group_stats[grp] = GroupStats(
            group=grp,
            total_rows=len(items),
            mapped_rows=len(mapped_items),
            unmapped_rows=len(items) - len(mapped_items),
            disclosed_rows=sum(1 for r in items if not r.is_not_disclosed),
            not_disclosed_rows=sum(1 for r in items if r.is_not_disclosed),
            value_match=v_match,
            value_mismatch=v_mismatch,
            value_no_prediction=v_nopred,
            unit_match=sum(1 for r in mapped_items if r.unit == "MATCH"),
            period_match=sum(1 for r in mapped_items if r.period == "MATCH"),
            basis_match=sum(1 for r in mapped_items if r.basis == "MATCH"),
            page_match=sum(1 for r in mapped_items if r.page == "MATCH"),
            all_dimensions_match=sum(
                1 for r in disclosed_mapped if all(v == "MATCH" for v in r.dimensions.values())
            ),
            disclosed_accuracy=acc,
        )

    citations = CitationStats(
        page_predicted=page_predicted,
        page_matched=page_matched,
        page_correctness=(
            Decimal(page_matched) / Decimal(page_predicted) if page_predicted > 0 else None
        ),
        cell_predicted=cell_predicted,
        cell_matched=cell_matched,
        cell_correctness=(
            Decimal(cell_matched) / Decimal(cell_predicted) if cell_predicted > 0 else None
        ),
    )

    resolved_name = ipo_name or gold_path.stem
    return IpoScoreReport(
        ipo_name=resolved_name,
        split=split,
        gold_sha256=gold_sha,
        prediction_sha256=pred_sha,
        key_map_sha256=key_map_sha,
        rows=rows,
        disclosed_totals=disclosed_totals,
        not_disclosed_totals=not_disclosed_totals,
        dimension_totals=dim_totals,
        group_stats=group_stats,
        citations=citations,
    )


def _fmt_pct(ratio: Decimal | None) -> str:
    if ratio is None:
        return "not measured"
    pct = (ratio * Decimal(100)).quantize(Decimal("0.01"))
    return f"{pct}%"


def _ensure_holdout_writable(paths: Sequence[Path | None], split: str) -> None:
    if split != "holdout":
        return
    for p in paths:
        if p is not None and p.exists():
            raise FileExistsError("Hold-out output already exists; refusing to overwrite")


def write_score_outputs(
    report: IpoScoreReport,
    *,
    csv_out: Path | None = None,
    json_out: Path | None = None,
    md_out: Path | None = None,
) -> None:
    """Write CSV, JSON, and Markdown outputs; hold-out runs refuse to overwrite."""
    _ensure_holdout_writable((csv_out, json_out, md_out), report.split)

    if csv_out is not None:
        csv_out.parent.mkdir(parents=True, exist_ok=True)
        with csv_out.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(
                (
                    "id",
                    "key",
                    "dictionary_key",
                    "field_group",
                    "type",
                    "is_not_disclosed",
                    "value",
                    "unit",
                    "period",
                    "basis",
                    "page",
                    "cell",
                    "gold_page",
                    "predicted_page",
                )
            )
            for row in report.rows.values():
                writer.writerow(
                    (
                        row.field_id,
                        row.key,
                        row.dictionary_key,
                        row.field_group,
                        row.row_type,
                        row.is_not_disclosed,
                        row.value,
                        row.unit,
                        row.period,
                        row.basis,
                        row.page,
                        row.cell,
                        row.gold_page,
                        row.predicted_page or "",
                    )
                )

    if json_out is not None:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "caveat": "Gold sets are UNVERIFIED DRAFTS; hold-out result is single-shot.",
            "ipo_name": report.ipo_name,
            "split": report.split,
            "gold_sha256": report.gold_sha256,
            "prediction_sha256": report.prediction_sha256,
            "key_map_sha256": report.key_map_sha256,
            "total_rows": len(report.rows),
            "disclosed_totals": report.disclosed_totals,
            "not_disclosed_totals": report.not_disclosed_totals,
            "dimension_totals": report.dimension_totals,
            "citations": {
                "page_predicted": report.citations.page_predicted,
                "page_matched": report.citations.page_matched,
                "page_correctness": (
                    str(report.citations.page_correctness)
                    if report.citations.page_correctness is not None
                    else None
                ),
                "cell_predicted": report.citations.cell_predicted,
                "cell_matched": report.citations.cell_matched,
                "cell_correctness": (
                    str(report.citations.cell_correctness)
                    if report.citations.cell_correctness is not None
                    else None
                ),
            },
            "field_groups": {
                grp: {
                    "total_rows": gs.total_rows,
                    "mapped_rows": gs.mapped_rows,
                    "unmapped_rows": gs.unmapped_rows,
                    "disclosed_rows": gs.disclosed_rows,
                    "not_disclosed_rows": gs.not_disclosed_rows,
                    "value_match": gs.value_match,
                    "value_mismatch": gs.value_mismatch,
                    "value_no_prediction": gs.value_no_prediction,
                    "unit_match": gs.unit_match,
                    "period_match": gs.period_match,
                    "basis_match": gs.basis_match,
                    "page_match": gs.page_match,
                    "all_dimensions_match": gs.all_dimensions_match,
                    "disclosed_accuracy": (
                        str(gs.disclosed_accuracy) if gs.disclosed_accuracy is not None else None
                    ),
                }
                for grp, gs in report.group_stats.items()
            },
        }
        json_out.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    if md_out is not None:
        md_out.parent.mkdir(parents=True, exist_ok=True)
        d = report.disclosed_totals
        nd = report.not_disclosed_totals
        c = report.citations
        lines = [
            f"# IPO Score Report: {report.ipo_name} (`{report.split}`)",
            "",
            "> **CAVEAT:** Gold sets are **UNVERIFIED DRAFTS**; hold-out result is single-shot.",
            "",
            f"- Split: `{report.split}`",
            f"- Gold SHA-256: `{report.gold_sha256}`",
            f"- Prediction SHA-256: `{report.prediction_sha256}`",
            f"- Key map SHA-256: `{report.key_map_sha256}`",
            f"- Total gold rows: **{len(report.rows)}**",
            "",
            "## Disclosed Rows",
            "",
            "| Outcome | Count |",
            "| --- | ---: |",
            f"| `MATCH` | {d['match']} |",
            f"| `MISMATCH` | {d['mismatch']} |",
            f"| `NO_PREDICTION` | {d['no_prediction']} |",
            f"| `NO_MAPPING` | {d['no_mapping']} |",
            f"| **Subtotal** | **{sum(d.values())}** |",
            "",
            "## `NOT_DISCLOSED` Rows (Scored Separately)",
            "",
            "| Outcome | Count |",
            "| --- | ---: |",
            f"| `NOT_DISCLOSED_MATCH` | {nd['match']} |",
            f"| `NOT_DISCLOSED_MISMATCH` | {nd['mismatch']} |",
            f"| `NOT_DISCLOSED_NO_PREDICTION` | {nd['no_prediction']} |",
            f"| `NO_MAPPING` | {nd['no_mapping']} |",
            f"| **Subtotal** | **{sum(nd.values())}** |",
            "",
            "## Citation Correctness",
            "",
            (
                f"- Page correctness: **{c.page_matched}/{c.page_predicted}** "
                f"({_fmt_pct(c.page_correctness)})"
            ),
            (
                f"- Cell correctness: **{c.cell_matched}/{c.cell_predicted}** "
                f"({_fmt_pct(c.cell_correctness)})"
            ),
            "",
            "## Per-Field-Group Accuracy (Disclosed Mapped Rows)",
            "",
            (
                "| Field Group | Total | Mapped | Disclosed Match | "
                "Mismatch | No Pred | Disclosed Accuracy |"
            ),
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for grp, gs in report.group_stats.items():
            lines.append(
                f"| `{grp}` | {gs.total_rows} | {gs.mapped_rows} | "
                f"{gs.value_match} | {gs.value_mismatch} | {gs.value_no_prediction} | "
                f"{_fmt_pct(gs.disclosed_accuracy)} |"
            )
        lines.append("")
        md_out.write_text("\n".join(lines), encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score any IPO gold CSV against predictions")
    parser.add_argument("--gold", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--key-map", type=Path, default=None)
    parser.add_argument("--ipo", type=str, default=None)
    split_group = parser.add_mutually_exclusive_group()
    split_group.add_argument("--dev", action="store_true", help="Score a dev IPO (default)")
    split_group.add_argument(
        "--holdout",
        action="store_true",
        help="Single-shot hold-out run; refuses to overwrite existing output files",
    )
    parser.add_argument("--split", choices=VALID_SPLITS, default=None)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--json-out", type=Path, default=None)
    parser.add_argument("--md-out", type=Path, default=None)
    args = parser.parse_args(argv)

    split = "holdout" if args.holdout else (args.split or "dev")
    try:
        _ensure_holdout_writable((args.out, args.json_out, args.md_out), split)
        report = score_ipo(
            args.gold,
            args.predictions,
            split=split,
            ipo_name=args.ipo,
            gold_key_map_path=args.key_map,
        )
        write_score_outputs(
            report,
            csv_out=args.out,
            json_out=args.json_out,
            md_out=args.md_out,
        )
    except (FileExistsError, ValueError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(
        f"ipo={report.ipo_name} split={report.split} rows={len(report.rows)} "
        f"disclosed={report.disclosed_totals} not_disclosed={report.not_disclosed_totals}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
