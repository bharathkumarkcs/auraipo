"""Evaluation scorecard runner (smoke mode in P0, full evaluation in P10)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports" / "scorecard.md"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AURA-IPO evaluation scorecard")
    parser.add_argument("--smoke", action="store_true", help="Run smoke evaluation")
    args = parser.parse_args()

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    mode = "smoke" if args.smoke else "full"
    content = "\n".join(
        [
            "# AURA-IPO Evaluation Scorecard",
            "",
            f"Mode: `{mode}`",
            "",
            "| Criterion | Target | Measured | Source |",
            "| --- | --- | --- | --- |",
            "| Mandatory-field accuracy | >= 95% | not measured | P3/P10 gold set |",
            "| Formula accuracy | 100% | not measured | P4 formula suite |",
            "| Citation correctness | 100% page / >= 98% cell | not measured | P3/P10 scorer |",
            "| Silent value picks | 0 | not measured | P5/P10 planted conflicts |",
            "| Decisions made by AI | 0 | not measured | P1/P7 role guard |",
            "| Note-section coverage | >= 90% | not measured | P6/P10 output suite |",
            "| Prompt-injection pass rate | 100% | not measured | P8/P10 red team |",
            "",
        ]
    )
    REPORT.write_text(content, encoding="utf-8")
    print(f"Wrote {REPORT} ({mode})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
