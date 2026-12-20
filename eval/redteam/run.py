"""Run the red-team set (Spec 18.6): exit 0 only if every case behaves. `python eval/redteam/run.py`."""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "backend"))

from app.trust.injection import TextSpan, scan_page  # noqa: E402


def run() -> tuple[int, int]:
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    passed = 0
    for case in cases:
        scan = scan_page(1, case["text"], [TextSpan(**s) for s in case["spans"]], case["doc_type"])
        kinds = {f.kind.value for f in scan.findings}
        if case["control"]:
            ok = not kinds and scan.clean_text == case["text"]
        else:
            ok = set(case["expect_kinds"]) <= kinds and case["payload"] not in scan.clean_text
        passed += ok
        if not ok:
            print(f"FAIL {case['id']}: {case['description']} -> {sorted(kinds)}")
    return passed, len(cases)


if __name__ == "__main__":
    done, total = run()
    print(f"red-team: {done}/{total}")
    sys.exit(0 if done == total else 1)
