"""Score P2 benchmark outputs against draft gold with key mapping (P10.1)."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml
from eval.scoring.fields import FIELDS, Prediction, score_gold_csv
from eval.scoring.ipo_scorer import CitationStats, GroupStats, _fmt_pct

ALLOWED_TOTAL_KEYS = ("match", "mismatch", "no_prediction", "no_mapping")


@dataclass(frozen=True)
class PageMismatch:
    field_id: str
    key: str
    gold_page: str
    predicted_page: str
    quote_on_predicted_page: str
    note: str = ""


@dataclass(frozen=True)
class BenchRow:
    field_id: str
    key: str
    dictionary_key: str
    row_type: str
    value: str
    unit: str = "NO_PREDICTION"
    period: str = "NO_PREDICTION"
    basis: str = "NO_PREDICTION"
    page: str = "NO_PREDICTION"

    @property
    def dimensions(self) -> Mapping[str, str]:
        return {
            "value": self.value,
            "unit": self.unit,
            "period": self.period,
            "basis": self.basis,
            "page": self.page,
        }


@dataclass(frozen=True)
class BenchReport:
    rows: dict[str, BenchRow]
    extract_sha256: str
    facts_sha256: str
    key_map_sha256: str
    reported_extract_hits: str
    reported_facts_hits: str
    disclosed_totals: dict[str, int]
    not_disclosed_totals: dict[str, int]
    dimension_totals: dict[str, dict[str, int]]
    page_mismatches: tuple[PageMismatch, ...] = ()
    group_stats: dict[str, GroupStats] = field(default_factory=dict)
    citations: CitationStats = field(default_factory=lambda: CitationStats(0, 0, None, 0, 0, None))


def _reported_value(raw: str) -> Decimal | str:
    try:
        value = Decimal(raw)
    except InvalidOperation:
        return raw
    if not value.is_finite():
        raise ValueError("Nonfinite reported value")
    return value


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


def _parse_ratio(raw: object) -> tuple[int, int] | None:
    if not isinstance(raw, str) or "/" not in raw:
        return None
    left, right = raw.split("/", 1)
    try:
        return int(left.strip()), int(right.strip())
    except ValueError:
        return None


def _score_dimension(
    has_prediction: bool,
    matched: bool,
) -> str:
    if not has_prediction:
        return "NO_PREDICTION"
    return "MATCH" if matched else "MISMATCH"


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _check_quote_on_page(
    pdf_doc: object | None,
    predicted_page: str,
    gold_quote: str,
    gold_value: str,
) -> tuple[str, str]:
    if pdf_doc is None or not gold_quote.strip():
        return "UNSURE", ""
    try:
        page_idx = int(predicted_page)
        textpage = pdf_doc[page_idx].get_textpage()  # type: ignore[index]
        page_text = _norm_ws(textpage.get_text_bounded())
    except (ValueError, IndexError, AttributeError):
        return "UNSURE", ""
    if _norm_ws(gold_quote) in page_text:
        return "yes", "Quote also present on predicted page"
    val_clean = gold_value.strip()
    if val_clean and (
        val_clean.lower() in page_text
        or (val_clean.isdigit() and f"{int(val_clean):,}" in page_text)
    ):
        return (
            "no",
            "Exact gold quote not verbatim on predicted page; "
            "value/table appears in different wording",
        )
    return "no", "Gold quote not found on predicted page"


def score_bench_reports(
    gold_path: Path,
    extract_path: Path,
    facts_path: Path,
    *,
    gold_key_map_path: Path | None = None,
    predictions: Mapping[str, Prediction] | None = None,
    pdf_path: Path | None = None,
) -> BenchReport:
    """Compare P2 outputs against gold CSV using gold_key_map.yaml without tuning."""
    extract_bytes = extract_path.read_bytes()
    facts_bytes = facts_path.read_bytes()
    extract = json.loads(extract_bytes, parse_float=Decimal)
    facts = json.loads(facts_bytes, parse_float=Decimal)
    mapping, key_map_sha = _load_key_map(gold_key_map_path)

    with gold_path.open(encoding="utf-8-sig", newline="") as stream:
        gold_rows = list(csv.DictReader(stream))

    misses_by_id = {
        str(item["id"]): item for item in facts.get("misses", []) if isinstance(item, Mapping)
    }
    extract_miss_ids = {
        str(item["id"])
        for item in extract.get("misses", [])
        if isinstance(item, Mapping) and "id" in item
    }
    facts_rules = {str(r) for r in facts.get("rules", [])}
    not_disclosed_keys = {str(k) for k in facts.get("not_disclosed", [])}
    page_pairs_lower = {
        str(k).lower(): v
        for k, v in facts.get("page_agrees_with_gold", {}).items()
        if isinstance(v, list) and len(v) == 2
    }
    by_field = extract.get("by_field", {})

    effective_predictions: dict[str, Prediction] = dict(predictions or {})
    if predictions is None:
        for field_id, item in misses_by_id.items():
            got = str(item.get("got", "")).strip()
            if got:
                effective_predictions[field_id] = Prediction(
                    _reported_value(got), None, None, None, None
                )

    scored_exact = score_gold_csv(gold_path, effective_predictions)

    rows: dict[str, BenchRow] = {}
    disclosed_totals: dict[str, int] = dict.fromkeys(ALLOWED_TOTAL_KEYS, 0)
    not_disclosed_totals: dict[str, int] = dict.fromkeys(ALLOWED_TOTAL_KEYS, 0)
    mismatch_candidates: list[tuple[str, str, str, str, str, str]] = []
    page_predicted = 0
    page_matched = 0

    for row in gold_rows:
        field_id = row["id"].strip()
        key = row["key"].strip()
        row_type = row.get("type", "").strip()
        dict_key = _resolve_mapped_key(key, mapping) if gold_key_map_path is not None else key

        if dict_key is None:
            rows[field_id] = BenchRow(
                field_id=field_id,
                key=key,
                dictionary_key="NO_MAPPING",
                row_type=row_type,
                value="NO_MAPPING",
                unit="NO_MAPPING",
                period="NO_MAPPING",
                basis="NO_MAPPING",
                page="NO_MAPPING",
            )
            if row_type == "not_disclosed":
                not_disclosed_totals["no_mapping"] += 1
            else:
                disclosed_totals["no_mapping"] += 1
            continue

        pred = effective_predictions.get(field_id)
        exact = scored_exact[field_id]
        gold_page = row.get("pdf_page_index0", row.get("page", "")).strip()

        # Resolve page status (explicit Prediction overrides page_agrees_with_gold)
        predicted_page_str: str | None = None
        if pred is not None and pred.page is not None:
            predicted_page_str = pred.page
            page_status = _score_dimension(True, exact.matches["page"])
        else:
            pair = page_pairs_lower.get(key.lower())
            if pair is not None and pair[0] is not None:
                predicted_page_str = str(pair[0]).strip()
                page_status = _score_dimension(True, predicted_page_str == gold_page)
            else:
                page_status = "NO_PREDICTION"

        if predicted_page_str is not None:
            page_predicted += 1
            if page_status == "MATCH":
                page_matched += 1
            elif page_status == "MISMATCH":
                mismatch_candidates.append(
                    (
                        field_id,
                        key,
                        gold_page,
                        predicted_page_str,
                        row.get("quote", ""),
                        row.get("value", ""),
                    )
                )

        unit_status = (
            _score_dimension(True, exact.matches["unit"])
            if pred is not None and pred.unit is not None
            else "NO_PREDICTION"
        )
        period_status = (
            _score_dimension(True, exact.matches["period"])
            if pred is not None and pred.period is not None
            else "NO_PREDICTION"
        )
        basis_status = (
            _score_dimension(True, exact.matches["basis"])
            if pred is not None and pred.basis is not None
            else "NO_PREDICTION"
        )

        if row_type == "not_disclosed":
            if pred is not None and pred.value is not None:
                if str(pred.value).startswith("NOT_DISCLOSED"):
                    val_status = "NOT_DISCLOSED_MATCH"
                    not_disclosed_totals["match"] += 1
                else:
                    val_status = "NOT_DISCLOSED_MISMATCH"
                    not_disclosed_totals["mismatch"] += 1
            elif key in not_disclosed_keys:
                val_status = "NOT_DISCLOSED_MATCH"
                not_disclosed_totals["match"] += 1
            else:
                val_status = "NOT_DISCLOSED_NO_PREDICTION"
                not_disclosed_totals["no_prediction"] += 1

            rows[field_id] = BenchRow(
                field_id=field_id,
                key=key,
                dictionary_key=dict_key,
                row_type=row_type,
                value=val_status,
                unit=unit_status,
                period=period_status,
                basis=basis_status,
                page=page_status,
            )
            continue

        # Disclosed mapped rows
        if predictions is not None:
            if pred is None or pred.value is None:
                val_status = "NO_PREDICTION"
                disclosed_totals["no_prediction"] += 1
            elif exact.matches["value"]:
                val_status = "MATCH"
                disclosed_totals["match"] += 1
            else:
                val_status = "MISMATCH"
                disclosed_totals["mismatch"] += 1
        elif key in by_field:
            ratio = _parse_ratio(by_field[key])
            if field_id in extract_miss_ids:
                val_status = "MISMATCH"
                disclosed_totals["mismatch"] += 1
            elif (
                ratio is not None and ratio[1] > 0 and ratio[0] == ratio[1] and not extract_miss_ids
            ):
                val_status = "MATCH"
                disclosed_totals["match"] += 1
            else:
                val_status = "NO_PREDICTION"
                disclosed_totals["no_prediction"] += 1
        elif field_id in misses_by_id:
            if pred is not None and pred.value is not None:
                if exact.matches["value"]:
                    val_status = "MATCH"
                    disclosed_totals["match"] += 1
                else:
                    val_status = "MISMATCH"
                    disclosed_totals["mismatch"] += 1
            else:
                val_status = "NO_PREDICTION"
                disclosed_totals["no_prediction"] += 1
        elif key in facts_rules or key.lower() in page_pairs_lower:
            val_status = "MATCH"
            disclosed_totals["match"] += 1
        else:
            val_status = "NO_PREDICTION"
            disclosed_totals["no_prediction"] += 1

        rows[field_id] = BenchRow(
            field_id=field_id,
            key=key,
            dictionary_key=dict_key,
            row_type=row_type,
            value=val_status,
            unit=unit_status,
            period=period_status,
            basis=basis_status,
            page=page_status,
        )

    dim_totals: dict[str, dict[str, int]] = {}
    for dim in FIELDS:
        counts = Counter(row.dimensions[dim] for row in rows.values())
        dim_totals[dim] = dict(sorted(counts.items()))

    groups: dict[str, list[BenchRow]] = {}
    for row_item in rows.values():
        grp = row_item.key.split(".", 1)[0] if "." in row_item.key else "unknown"
        groups.setdefault(grp, []).append(row_item)

    group_stats: dict[str, GroupStats] = {}
    for grp in sorted(groups):
        items = groups[grp]
        mapped_items = [r for r in items if r.value != "NO_MAPPING"]
        disclosed_mapped = [r for r in mapped_items if r.row_type != "not_disclosed"]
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
            disclosed_rows=sum(1 for r in items if r.row_type != "not_disclosed"),
            not_disclosed_rows=sum(1 for r in items if r.row_type == "not_disclosed"),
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
        cell_predicted=0,
        cell_matched=0,
        cell_correctness=None,
    )

    pdf_doc: object | None = None
    if pdf_path is not None:
        import pypdfium2 as pdfium

        pdf_doc = pdfium.PdfDocument(str(pdf_path))

    page_mismatches: list[PageMismatch] = []
    for fid, key_str, gp, pp, quote_str, val_str in mismatch_candidates:
        on_pred, note = _check_quote_on_page(pdf_doc, pp, quote_str, val_str)
        page_mismatches.append(
            PageMismatch(
                field_id=fid,
                key=key_str,
                gold_page=gp,
                predicted_page=pp,
                quote_on_predicted_page=on_pred,
                note=note,
            )
        )

    return BenchReport(
        rows=rows,
        extract_sha256=hashlib.sha256(extract_bytes).hexdigest(),
        facts_sha256=hashlib.sha256(facts_bytes).hexdigest(),
        key_map_sha256=key_map_sha,
        reported_extract_hits=(
            f"{extract.get('hits', 'UNSURE')}/{extract.get('gold_values', 'UNSURE')}"
        ),
        reported_facts_hits=f"{facts.get('hits', 'UNSURE')}/{facts.get('gold_rows', 'UNSURE')}",
        disclosed_totals=disclosed_totals,
        not_disclosed_totals=not_disclosed_totals,
        dimension_totals=dim_totals,
        page_mismatches=tuple(page_mismatches),
        group_stats=group_stats,
        citations=citations,
    )


def write_bench_csv(report: BenchReport, path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            ("id", "key", "dictionary_key", "type", "value", "unit", "period", "basis", "page")
        )
        for row in report.rows.values():
            writer.writerow(
                (
                    row.field_id,
                    row.key,
                    row.dictionary_key,
                    row.row_type,
                    *row.dimensions.values(),
                )
            )


def write_bench_json(report: BenchReport, path: Path) -> None:
    payload = {
        "caveat": "Gold sets are UNVERIFIED DRAFTS; hold-out result is single-shot.",
        "ipo_name": "tonbo",
        "split": "dev",
        "extract_sha256": report.extract_sha256,
        "facts_sha256": report.facts_sha256,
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
            "cell_correctness": None,
        },
        "field_groups": {
            grp: {
                "total_rows": gs.total_rows,
                "mapped_rows": gs.mapped_rows,
                "unmapped_rows": gs.unmapped_rows,
                "value_match": gs.value_match,
                "value_mismatch": gs.value_mismatch,
                "value_no_prediction": gs.value_no_prediction,
                "disclosed_accuracy": (
                    str(gs.disclosed_accuracy) if gs.disclosed_accuracy is not None else None
                ),
            }
            for grp, gs in report.group_stats.items()
        },
        "page_mismatches": [
            {
                "id": mm.field_id,
                "key": mm.key,
                "gold_page": mm.gold_page,
                "predicted_page": mm.predicted_page,
                "quote_on_predicted_page": mm.quote_on_predicted_page,
                "note": mm.note,
            }
            for mm in report.page_mismatches
        ],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def write_real_scores_md(report: BenchReport, path: Path) -> None:
    d = report.disclosed_totals
    nd = report.not_disclosed_totals
    c = report.citations
    total_rows = len(report.rows)
    lines = [
        "# Tonbo RHP Real Bench Score (`eval/scoring/tonbo_real_scores.md`)",
        "",
        (
            "> **CAVEAT:** `eval/gold/tonbo_rhp_gold_draft.csv` is an **unverified draft** "
            "(`DRAFT_UNVERIFIED` on every row). These numbers are measured against that unverified "
            "draft and are **not** a verified accuracy figure. Rules in P2/P3 were also written "
            "with sight of the Tonbo text."
        ),
        "",
        "## Inputs (Read-Only)",
        (
            f"- `extract.json` SHA-256: `{report.extract_sha256}` "
            f"(reported: `{report.reported_extract_hits}`)"
        ),
        (
            f"- `extract_facts.json` SHA-256: `{report.facts_sha256}` "
            f"(reported: `{report.reported_facts_hits}`)"
        ),
        f"- `gold_key_map.yaml` SHA-256: `{report.key_map_sha256}`",
        f"- Total draft gold rows scored: **{total_rows}**",
        "",
        "## Disclosed Rows — Value Totals",
        "",
        "| Outcome | Count |",
        "| --- | ---: |",
        f"| `MATCH` | {d['match']} |",
        f"| `MISMATCH` | {d['mismatch']} |",
        f"| `NO_PREDICTION` | {d['no_prediction']} |",
        f"| `NO_MAPPING` | {d['no_mapping']} |",
        f"| **Subtotal (Disclosed)** | **{sum(d.values())}** |",
        "",
        "## `NOT_DISCLOSED` Rows — Scored Separately",
        "",
        "| Outcome | Count |",
        "| --- | ---: |",
        f"| `NOT_DISCLOSED_MATCH` | {nd['match']} |",
        f"| `NOT_DISCLOSED_MISMATCH` | {nd['mismatch']} |",
        f"| `NOT_DISCLOSED_NO_PREDICTION` | {nd['no_prediction']} |",
        f"| `NO_MAPPING` | {nd['no_mapping']} |",
        f"| **Subtotal (`NOT_DISCLOSED`)** | **{sum(nd.values())}** |",
        "",
        "## Per-Dimension Breakdown (All Rows)",
        "",
        "| Dimension | Counts |",
        "| --- | --- |",
    ]
    for dim in FIELDS:
        counts_str = ", ".join(f"`{k}`: {v}" for k, v in report.dimension_totals[dim].items())
        lines.append(f"| `{dim}` | {counts_str} |")
    lines.extend(
        [
            "",
            "## Citation Correctness",
            "",
            (
                f"- Page correctness (mapped predicted pages): "
                f"**{c.page_matched}/{c.page_predicted}** ({_fmt_pct(c.page_correctness)})"
            ),
            (
                f"- Cell correctness: **{c.cell_matched}/{c.cell_predicted}** "
                f"({_fmt_pct(c.cell_correctness)})"
            ),
            "",
            "## Per-Field-Group Accuracy (Disclosed Mapped Rows)",
            "",
            "| Field Group | Total | Mapped | Disclosed Match | Mismatch | No Pred | Accuracy |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for grp, gs in report.group_stats.items():
        lines.append(
            f"| `{grp}` | {gs.total_rows} | {gs.mapped_rows} | "
            f"{gs.value_match} | {gs.value_mismatch} | {gs.value_no_prediction} | "
            f"{_fmt_pct(gs.disclosed_accuracy)} |"
        )
    lines.extend(
        [
            "",
            f"## Page Mismatches ({len(report.page_mismatches)} Rows)",
            "",
            "| Row ID | Gold Page | Predicted Page | Gold Quote Also on Predicted Page | Note |",
            "| --- | ---: | ---: | --- | --- |",
        ]
    )
    for mm in report.page_mismatches:
        lines.append(
            f"| `{mm.field_id}` | {mm.gold_page} | {mm.predicted_page} | "
            f"{mm.quote_on_predicted_page} | {mm.note} |"
        )
    lines.extend(
        [
            "",
            "## Notes on Missing Per-Row Dimensions",
            (
                "- `extract.json` reports aggregate `by_field` (`4/4` exact Decimal) and "
                "`by_period` ISO dates, and does not emit per-row `unit`, `period`, `basis`, or "
                "`pdf_page_index0` strings; those dimensions are scored `NO_PREDICTION` for "
                "mapped rows rather than tuned or guessed."
            ),
            (
                "- `extract_facts.json` reports `page_agrees_with_gold` as "
                "`[got_page, gold_page]` and omits `unit`, `period`, and `basis`; those omitted "
                "dimensions are scored `NO_PREDICTION`."
            ),
            (
                "- Rows whose gold key (or base key before `[...]`) has no `dictionary_key` in "
                "`gold_key_map.yaml` are scored `NO_MAPPING` across all dimensions."
            ),
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gold", type=Path, required=True)
    parser.add_argument("--extract", type=Path, required=True)
    parser.add_argument("--facts", type=Path, required=True)
    parser.add_argument("--key-map", type=Path, default=None)
    parser.add_argument("--pdf", type=Path, default=None)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--md-out", type=Path, default=None)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()
    report = score_bench_reports(
        args.gold,
        args.extract,
        args.facts,
        gold_key_map_path=args.key_map,
        pdf_path=args.pdf,
    )
    write_bench_csv(report, args.out)
    if args.md_out is not None:
        write_real_scores_md(report, args.md_out)
    if args.json_out is not None:
        write_bench_json(report, args.json_out)
    print(
        f"rows={len(report.rows)} extract_sha256={report.extract_sha256} "
        f"facts_sha256={report.facts_sha256} key_map_sha256={report.key_map_sha256}"
    )
    print(f"disclosed: {report.disclosed_totals}")
    print(f"not_disclosed: {report.not_disclosed_totals}")
    for dimension in FIELDS:
        print(f"{dimension}: {report.dimension_totals[dimension]}")


if __name__ == "__main__":
    main()
