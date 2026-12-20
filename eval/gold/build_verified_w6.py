"""Build the wave-6 FRESH UNSEEN answer keys from eval/gold/specs_w6/<stem>.txt.

Same anchoring as build_verified_w5.py (pypdfium2 text only; the reader is never run).
Keys were written before the reader saw these documents; the set is locked in
datasets/UNSEEN_W6.yaml. Output: eval/gold/verified_unseen_w6/. AI review, not a bank person.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_verified_w5 as _w5  # noqa: E402
from build_verified_w5 import ROOT, build  # noqa: E402

_w5.REVIEWER = "AI review (keys written before the reader ran), not a bank person"

SPECS = Path(__file__).resolve().parent / "specs_w6"
OUT = ROOT / "eval" / "gold" / "verified_unseen_w6"


def main() -> int:
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    bad = 0
    for spec in sorted(SPECS.glob("*.txt")):
        if only and spec.stem not in only:
            continue
        bad += build(spec, OUT)[1]
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
