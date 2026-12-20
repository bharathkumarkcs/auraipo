"""Refresh measured quality reports from local files and tests."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from eval.scoring.build_eval_report import build_report
from eval.scoring.build_scorecard import build_scorecard


def _run(*args: str) -> str:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "backend")
    result = subprocess.run(
        [sys.executable, *args],
        cwd=ROOT,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise RuntimeError(result.stdout[-1000:] + result.stderr[-1000:])
    return result.stdout


def count_hand_formulas(collected: str) -> tuple[int, int]:
    """Count distinct formula IDs with a collected hand-calculated case."""
    found: set[str] = set()
    for line in collected.splitlines():
        if "test_every_fm_formula_matches_hand_computed_decimal[" in line or (
            "test_full_book_application_allotment_cost_and_return_formulas[" in line
        ):
            match = re.search(r"FM-[0-9]{2}", line)
            if match:
                found.add(match.group())
        elif "test_category_split_formulas_hand_calculated[" in line:
            match = re.search(r"\[([0-9]+)\]", line)
            if match:
                found.add(f"FM-{int(match.group(1)):02}")
    target = {f"FM-{number:02}" for number in range(1, 77)}
    return len(found & target), len(target)


def refresh() -> tuple[Path, ...]:
    traps = ROOT / "reports/quality_traps.md"
    scorecard = ROOT / "reports/scorecard.md"
    evaluation = ROOT / "reports/evaluation_report.md"
    _run(
        "eval/scoring/quality_traps.py",
        "--out",
        str(traps),
        "--json-out",
        str(ROOT / "eval/scoring/quality_traps.json"),
    )
    print(f"refreshed {traps.relative_to(ROOT)}")
    _run("eval/scoring/ai_decision_probe.py")
    _run("eval/scoring/run_cell_check.py")
    formula_tests = (
        "backend/tests/unit/quality/test_fm_formulas_hand.py",
        "backend/tests/unit/calc/test_bank_working_formulas.py",
    )
    _run(
        "-m",
        "pytest",
        "-q",
        *formula_tests,
    )
    collected = _run("-m", "pytest", "--collect-only", "-q", *formula_tests)
    formula_counts = count_hand_formulas(collected)

    def scorecard_build(
        coverage: tuple[int, int] | None = None,
        reasoned: tuple[int, int] | None = None,
    ) -> None:
        build_scorecard(
            out_path=scorecard,
            thresholds_path=ROOT / "eval/thresholds.yaml",
            score_paths=[],
            traps_path=ROOT / "eval/scoring/quality_traps.json",
            prediction_source=(
                ROOT / "eval/gold/tonbo_rhp_gold_draft.csv",
                ROOT / "reports/bench/predictions_tonbo.json",
                ROOT / "fields/gold_key_map.yaml",
            ),
            formula_counts=formula_counts,
            note_coverage=coverage,
            note_coverage_reasoned=reasoned,
        )

    scorecard_build()
    print(f"refreshed {scorecard.relative_to(ROOT)}")
    from eval.scoring.build_real_sample import build_real_sample

    sample = build_real_sample()
    if sample:
        print("refreshed real sample outputs")
        summary = json.loads(
            (ROOT / "reports/sample_outputs/tonbo_real_candidate_draft_summary.json").read_text(
                encoding="utf-8"
            )
        )
        scorecard_build(
            (summary["sections_populated"], summary["sections_total"]),
            (summary["sections_with_stated_reasons"], summary["sections_total"]),
        )
    else:
        print("real sample outputs: not measured (public PDF absent)")
    evaluation.write_text(build_report(), encoding="utf-8")
    print(f"refreshed {evaluation.relative_to(ROOT)}")
    return traps, scorecard, evaluation


if __name__ == "__main__":
    refresh()
