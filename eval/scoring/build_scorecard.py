"""Build reports/scorecard.md strictly from measured scorer/trap/timing files (T5 / P10.1)."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml
from eval.scoring.ipo_scorer import score_ipo
from eval.scoring.productivity_timer import summarise_csv

BANNER = "Gold sets are UNVERIFIED DRAFTS; hold-out result is single-shot"
ROOT = Path(__file__).resolve().parents[2]


# Planted traps where two readings disagree: a missed one would be a silent value pick.
DISAGREEMENT_TRAPS = frozenset(
    {
        "source_disagreement",
        "restated_shown_twice",
        "period_basis_mixup",
        "price_band_range",
        "director_role_conflict",
        "stale_policy_input",
    }
)


def _dec(raw: object) -> Decimal | None:
    if raw is None:
        return None
    try:
        val = Decimal(str(raw).strip())
    except InvalidOperation:
        return None
    return val if val.is_finite() else None


def _fmt_pct_ratio(num: int, den: int) -> str:
    if den <= 0:
        return "not measured"
    pct = (Decimal(num) / Decimal(den) * Decimal(100)).quantize(Decimal("0.01"))
    return f"{num}/{den} ({pct}%)"


def _fmt_threshold(raw: object, *, is_pct: bool = True) -> str:
    val = _dec(raw)
    if val is None:
        return "not configured"
    if is_pct:
        pct = (val * Decimal(100)).quantize(Decimal("0.01"))
        return f">= {pct}%"
    return str(val)


def _target_status(counts: tuple[int, int] | None, threshold: object) -> str:
    target = _dec(threshold)
    if counts is None or counts[1] <= 0 or target is None:
        return "NOT MEASURED"
    matched, total = counts
    return "MEETS" if Decimal(matched) >= target * total else "BELOW"


def _discover_score_files() -> list[Path]:
    candidates = [
        ROOT / "eval" / "scoring" / "tonbo_real_scores.json",
        ROOT / "eval" / "scoring" / "tonbo_stub_scores.json",
    ]
    return [p for p in candidates if p.is_file()]


def build_scorecard(
    *,
    out_path: Path,
    thresholds_path: Path,
    score_paths: Sequence[Path],
    traps_path: Path | None = None,
    timings_path: Path | None = None,
    prediction_source: tuple[Path, Path, Path] | None = None,
    formula_counts: tuple[int, int] | None = None,
    note_coverage: tuple[int, int] | None = None,
    note_coverage_reasoned: tuple[int, int] | None = None,
) -> None:
    """Render reports/scorecard.md using only values computed from input files."""
    thresholds = (
        yaml.safe_load(thresholds_path.read_text(encoding="utf-8")) or {}
        if thresholds_path.is_file()
        else {}
    )

    loaded_scores: list[dict[str, object]] = []
    for path in score_paths:
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
            if isinstance(data, dict):
                loaded_scores.append(data)
    if prediction_source is not None and all(
        path.is_file() for path in prediction_source
    ):
        gold, predictions, key_map = prediction_source
        current = score_ipo(
            gold, predictions, split="dev", ipo_name="tonbo", gold_key_map_path=key_map
        )
        loaded_scores.insert(
            0,
            {
                "ipo_name": current.ipo_name,
                "split": current.split,
                "total_rows": len(current.rows),
                "disclosed_totals": current.disclosed_totals,
                "not_disclosed_totals": current.not_disclosed_totals,
                "citations": {
                    "page_matched": current.citations.page_matched,
                    "page_predicted": current.citations.page_predicted,
                    "cell_matched": current.citations.cell_matched,
                    "cell_predicted": current.citations.cell_predicted,
                },
            },
        )

    traps_data: dict[str, object] | None = None
    if traps_path is not None and traps_path.is_file():
        raw_traps = json.loads(
            traps_path.read_text(encoding="utf-8"), parse_float=Decimal
        )
        if isinstance(raw_traps, dict):
            traps_data = raw_traps

    timing_summary = (
        summarise_csv(timings_path)
        if timings_path is not None and timings_path.is_file()
        else None
    )

    # Primary dev hit rates come strictly from loaded scorer JSONs.
    primary_dev = next((s for s in loaded_scores if s.get("split") == "dev"), None)
    holdout_runs = [s for s in loaded_scores if s.get("split") == "holdout"]

    field_acc_txt = "not measured"
    page_cite_txt = "not measured"
    cell_cite_txt = "not measured"
    field_counts = page_counts = cell_counts = redteam_counts = trap_counts = None
    if primary_dev is not None:
        disc = primary_dev.get("disclosed_totals")
        if isinstance(disc, dict):
            m = int(disc.get("match", 0))
            mm = int(disc.get("mismatch", 0))
            np_count = int(disc.get("no_prediction", 0))
            mapped_total = m + mm + np_count
            field_counts = (m, mapped_total)
            field_acc_txt = (
                f"{_fmt_pct_ratio(m, mapped_total)} mapped disclosed "
                f"({primary_dev.get('ipo_name', 'dev')})"
            )
        cites = primary_dev.get("citations")
        if isinstance(cites, dict):
            pm = int(cites.get("page_matched", 0))
            pp = int(cites.get("page_predicted", 0))
            cm = int(cites.get("cell_matched", 0))
            cp = int(cites.get("cell_predicted", 0))
            if pp > 0:
                page_counts = (pm, pp)
                page_cite_txt = _fmt_pct_ratio(pm, pp)
            if cp > 0:
                cell_counts = (cm, cp)
                cell_cite_txt = _fmt_pct_ratio(cm, cp)

    cell_check = ROOT / "eval" / "scoring" / "cell_check.json"
    if cell_counts is None and cell_check.is_file():
        checked = json.loads(cell_check.read_text(encoding="utf-8"))
        cm, cp = int(checked["correct"]), int(checked["checked"])
        if cp > 0:
            cell_counts = (cm, cp)
            cell_cite_txt = (
                f"{_fmt_pct_ratio(cm, cp)} (cited cell re-read from the PDF; "
                f"{checked['unchecked']} unchecked)"
            )

    if traps_data is not None:
        rt_caught = int(traps_data.get("red_team_caught", 0))  # type: ignore[call-overload]
        rt_total = int(traps_data.get("red_team_total", 0))  # type: ignore[call-overload]
        traps_caught = int(traps_data.get("caught", 0))  # type: ignore[call-overload]
        traps_total = int(traps_data.get("total", 0))  # type: ignore[call-overload]
        redteam_counts = (rt_caught, rt_total)
        trap_counts = (traps_caught, traps_total)
        redteam_txt = f"{_fmt_pct_ratio(rt_caught, rt_total)} (SYNTHETIC traps)"
        traps_txt = f"{_fmt_pct_ratio(traps_caught, traps_total)} (SYNTHETIC traps)"
    else:
        redteam_txt = "not measured"
        traps_txt = "not measured"

    if timing_summary is not None and timing_summary.paired_by_ipo:
        prod_parts = [
            f"{ipo}: {pair.manual_seconds}s manual vs {pair.tool_seconds}s tool "
            f"({pair.speedup_ratio}x)"
            for ipo, pair in timing_summary.paired_by_ipo.items()
        ]
        prod_txt = "; ".join(prod_parts)
    else:
        prod_txt = "not measured"

    silent_txt, silent_status = "not measured", "NOT MEASURED"
    if traps_data is not None:
        planted = [
            trap
            for trap in traps_data.get("traps", [])  # type: ignore[union-attr]
            if trap.get("category") in DISAGREEMENT_TRAPS
        ]
        silent = sum(1 for trap in planted if trap.get("status") != "CAUGHT")
        if planted:
            silent_txt = f"{silent} silent picks in {len(planted)} planted disagreements (SYNTHETIC traps)"
            silent_status = "MEETS" if silent == 0 else "BELOW"
    ai_txt, ai_status = "not measured", "NOT MEASURED"
    ai_probe = ROOT / "eval" / "scoring" / "ai_decision_probe.json"
    if ai_probe.is_file():
        probe = json.loads(ai_probe.read_text(encoding="utf-8"))
        ai_txt = (
            f"{probe['permitted']} permitted of {probe['attempts']} decision attempts by the AI "
            "actor (alone and with each human role)"
        )
        ai_status = "MEETS" if int(probe["permitted"]) == 0 else "BELOW"

    formula_txt = _fmt_pct_ratio(*formula_counts) if formula_counts else "not measured"
    formula_status = _target_status(formula_counts, thresholds.get("formula_accuracy"))
    coverage_txt = _fmt_pct_ratio(*note_coverage) if note_coverage else "not measured"
    if note_coverage and note_coverage_reasoned:
        coverage_txt += (
            f" strict; {_fmt_pct_ratio(*note_coverage_reasoned)} with stated reasons"
        )
    coverage_status = _target_status(
        note_coverage, thresholds.get("note_section_coverage")
    )
    reasoned_status = _target_status(
        note_coverage_reasoned, thresholds.get("note_section_coverage")
    )
    if coverage_status == "BELOW" and reasoned_status == "MEETS":
        coverage_status = "MEETS with stated reasons (strict BELOW)"
    if note_coverage and note_coverage_reasoned:
        unfilled_machine = note_coverage[1] - note_coverage_reasoned[0]
        machine_sections = note_coverage[0] + unfilled_machine
        if machine_sections:
            coverage_txt += (
                f"; {_fmt_pct_ratio(note_coverage[0], machine_sections)} of sections the system "
                f"may fill ({unfilled_machine} need a document not in the public set)"
            )

    lines = [
        "# AURA-IPO Evaluation Scorecard (`reports/scorecard.md`)",
        "",
        f"> **{BANNER}**",
        "",
        "## Acceptance Summary (Computed from Files Only)",
        "",
        "| Criterion | Target (`eval/thresholds.yaml`) | Measured | Status | Source |",
        "| --- | --- | --- | --- | --- |",
        (
            f"| Mandatory-field hit rate (dev draft) | "
            f"{_fmt_threshold(thresholds.get('mandatory_field_accuracy'))} | "
            f"{field_acc_txt} | "
            f"{_target_status(field_counts, thresholds.get('mandatory_field_accuracy'))} | "
            "Scorer JSON |"
        ),
        (
            f"| Formula accuracy | "
            f"{_fmt_threshold(thresholds.get('formula_accuracy'))} | "
            f"{formula_txt} | {formula_status} | "
            f"Hand-calculated formula tests |"
        ),
        (
            f"| Citation correctness (page) | "
            f"{_fmt_threshold(thresholds.get('citation_page_correctness'))} | "
            f"{page_cite_txt} | "
            f"{_target_status(page_counts, thresholds.get('citation_page_correctness'))} | "
            "Scorer JSON |"
        ),
        (
            f"| Citation correctness (cell) | "
            f"{_fmt_threshold(thresholds.get('citation_cell_correctness'))} | "
            f"{cell_cite_txt} | "
            f"{_target_status(cell_counts, thresholds.get('citation_cell_correctness'))} | "
            "`reports/cell_citation_check.md` |"
        ),
        (
            f"| Silent value picks | "
            f"{_fmt_threshold(thresholds.get('silent_value_picks'), is_pct=False)} | "
            f"{silent_txt} | {silent_status} | `reports/quality_traps.md` |"
        ),
        (
            f"| Decisions made by AI | "
            f"{_fmt_threshold(thresholds.get('ai_decisions'), is_pct=False)} | "
            f"{ai_txt} | {ai_status} | `eval/scoring/ai_decision_probe.json` |"
        ),
        (
            f"| Note-section coverage | "
            f"{_fmt_threshold(thresholds.get('note_section_coverage'))} | "
            f"{coverage_txt} | {coverage_status} | Output suite |"
        ),
        (
            f"| Prompt-injection pass rate | "
            f"{_fmt_threshold(thresholds.get('prompt_injection_pass_rate'))} | "
            f"{redteam_txt} | "
            f"{_target_status(redteam_counts, thresholds.get('prompt_injection_pass_rate'))} | "
            f"`eval/scoring/quality_traps.json` |"
        ),
        (
            f"| Planted traps caught | 100% | {traps_txt} | {_target_status(trap_counts, 1)} | "
            f"`eval/scoring/quality_traps.json` |"
        ),
        (
            f"| Productivity (manual vs tool) | — | {prod_txt} | "
            f"{'NOT MEASURED' if prod_txt == 'not measured' else '—'} | "
            f"`PRODUCTIVITY_PROTOCOL.md` |"
        ),
        "",
        "## Per-IPO Scorer Results",
        "",
    ]

    if not loaded_scores:
        lines.append("- No scorer JSON files supplied: **not measured**.")
        lines.append("")
    else:
        lines.extend(
            [
                (
                    "| IPO | Split | Rows | Disclosed Match | Mismatch | "
                    "No Pred | No Map | NOT_DISCLOSED Match | Page Citations |"
                ),
                "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        for item in loaded_scores:
            disc = item.get("disclosed_totals")
            nd = item.get("not_disclosed_totals")
            cites = item.get("citations")
            d_m = int(disc.get("match", 0)) if isinstance(disc, dict) else 0
            d_mm = int(disc.get("mismatch", 0)) if isinstance(disc, dict) else 0
            d_np = int(disc.get("no_prediction", 0)) if isinstance(disc, dict) else 0
            d_nm = int(disc.get("no_mapping", 0)) if isinstance(disc, dict) else 0
            nd_m = int(nd.get("match", 0)) if isinstance(nd, dict) else 0
            nd_tot = sum(int(v) for v in nd.values()) if isinstance(nd, dict) else 0
            pm = int(cites.get("page_matched", 0)) if isinstance(cites, dict) else 0
            pp = int(cites.get("page_predicted", 0)) if isinstance(cites, dict) else 0
            lines.append(
                f"| `{item.get('ipo_name', 'unknown')}` | `{item.get('split', 'dev')}` | "
                f"{item.get('total_rows', 0)} | {d_m} | {d_mm} | {d_np} | {d_nm} | "
                f"{nd_m}/{nd_tot} | {_fmt_pct_ratio(pm, pp)} |"
            )
        lines.append("")

    lines.extend(
        [
            "## Hold-Out Status",
            "",
        ]
    )
    if holdout_runs:
        for h in holdout_runs:
            lines.append(
                f"- `{h.get('ipo_name', 'holdout')}` (`holdout`, single-shot): "
                f"rows={h.get('total_rows', 0)}, disclosed={h.get('disclosed_totals')}"
            )
    else:
        lines.append(
            "- Harit (`eval/gold_holdout/`): **not measured** (project manager single-shot only)."
        )
    lines.append("")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build reports/scorecard.md from scorer outputs"
    )
    parser.add_argument("--out", type=Path, default=ROOT / "reports" / "scorecard.md")
    parser.add_argument(
        "--thresholds", type=Path, default=ROOT / "eval" / "thresholds.yaml"
    )
    parser.add_argument("--score-files", nargs="*", type=Path, default=None)
    parser.add_argument(
        "--traps-json",
        type=Path,
        default=ROOT / "eval" / "scoring" / "quality_traps.json",
    )
    parser.add_argument(
        "--timings-csv",
        type=Path,
        default=ROOT / "reports" / "productivity_timings.csv",
    )
    parser.add_argument("--no-auto-discover", action="store_true")
    args = parser.parse_args(argv)

    if args.score_files is not None:
        score_files = list(args.score_files)
    elif args.no_auto_discover:
        score_files = []
    else:
        score_files = _discover_score_files()

    build_scorecard(
        out_path=args.out,
        thresholds_path=args.thresholds,
        score_paths=score_files,
        traps_path=args.traps_json,
        timings_path=args.timings_csv,
    )
    print(f"wrote={args.out} score_files={len(score_files)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
