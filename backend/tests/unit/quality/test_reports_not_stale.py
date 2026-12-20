import json
from pathlib import Path

from eval.scoring.build_eval_report import _bench_rows
from eval.scoring.build_scorecard import _fmt_pct_ratio
from eval.scoring.ipo_scorer import score_ipo

ROOT = Path(__file__).resolve().parents[4]


def test_committed_reports_match_current_bench_and_predictions() -> None:
    bench = json.loads((ROOT / "reports/bench/hdb_dev_misses.json").read_text(encoding="utf-8"))
    score = score_ipo(
        ROOT / "eval/gold/tonbo_rhp_gold_draft.csv",
        ROOT / "reports/bench/predictions_tonbo.json",
        split="dev",
        ipo_name="tonbo",
        gold_key_map_path=ROOT / "fields/gold_key_map.yaml",
    )
    scorecard = (ROOT / "reports/scorecard.md").read_text(encoding="utf-8")
    evaluation = (ROOT / "reports/evaluation_report.md").read_text(encoding="utf-8")
    disclosed = score.disclosed_totals
    mapped = disclosed["match"] + disclosed["mismatch"] + disclosed["no_prediction"]
    assert _fmt_pct_ratio(disclosed["match"], mapped) in scorecard
    assert _fmt_pct_ratio(score.citations.page_matched, score.citations.page_predicted) in scorecard
    assert f'{bench["hits"]}/{bench["gold_rows"]}' in evaluation
    assert all(row in evaluation for row in _bench_rows())
    assert "76/76" in scorecard
    assert "Formula test results" in evaluation
