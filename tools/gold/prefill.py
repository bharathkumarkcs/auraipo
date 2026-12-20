"""Pre-fill a real gold file for one offer document (ACCURACY_PLAN WS1.1; ADR-0043).

Every row is PROVISIONAL: the reader's value, its page and why it is there (one page, or several
pages that print the same value). A person then opens each page, corrects the value if needed,
sets status to VERIFIED and writes their initials in verified_by. Only VERIFIED rows are scored.

Usage (from backend/, PYTHONPATH=.):
    python ../tools/gold/prefill.py ../samples/<folder>/<file>.pdf [--doc-type DRHP] [--out path]
The document type comes from datasets/HOLDOUT.yaml when the file is registered there.
An existing gold file is never overwritten.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for extra in (ROOT, ROOT / "backend"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from eval.extract.real_gold import (  # noqa: E402
    GOLD_DIR,
    predictions_from_candidates,
    prefill_rows,
    write_gold_csv,
)
from eval.extract.splits import load_splits  # noqa: E402


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--doc-type", default=None, help="DRHP or RHP when not registered")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    from app.reading.pipeline import read_text_layer

    sha = _sha256(args.pdf)
    doc = next((d for d in load_splits() if d.sha256 == sha), None)
    doc_type = args.doc_type or (doc.doc_type if doc else None)
    if doc_type is None:
        print("unknown document type: register it in datasets/HOLDOUT.yaml or pass --doc-type")
        return 2
    out = args.out or GOLD_DIR / f"{args.pdf.stem}.csv"
    if out.exists():
        print(f"{out} exists; not overwritten (verified rows may be in it)")
        return 1
    preds = predictions_from_candidates(read_text_layer(args.pdf).candidates)
    rows = prefill_rows(sha, doc_type, preds)
    write_gold_csv(out, rows)
    filled = sum(1 for r in rows if r.value)
    print(f"wrote {out}: {len(rows)} PROVISIONAL rows, {filled} with a reader value")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
