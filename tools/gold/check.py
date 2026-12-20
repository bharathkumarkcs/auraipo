"""Check real gold files before scoring: format, statuses, a person and a page on each VERIFIED row.

Usage (from backend/, PYTHONPATH=.):  python ../tools/gold/check.py [files...]
Default: every file in eval/gold_real/. Exit 1 on the first broken file.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for extra in (ROOT, ROOT / "backend"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from eval.extract.real_gold import GOLD_DIR, GoldError, load_gold_csv  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    paths = [Path(a) for a in (argv if argv is not None else sys.argv[1:])]
    for path in paths or sorted(GOLD_DIR.glob("*.csv")):
        try:
            rows = load_gold_csv(path)
        except GoldError as err:
            print(f"BROKEN {err}")
            return 1
        status = Counter(r.status for r in rows)
        print(f"OK {path.name}: {status['VERIFIED']} verified, {status['PROVISIONAL']} provisional")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
