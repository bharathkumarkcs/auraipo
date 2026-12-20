"""Source traceability per real offer document: found values whose excerpt is on their page.

Run from backend/ with PYTHONPATH=. : python ../eval/extract/traceability_by_doc.py [--out x.md]
Hold-out documents print the total only.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for extra in (ROOT, ROOT / "backend"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from app.reading.pdf import PdfFile  # noqa: E402
from app.reading.pipeline import read_text_layer  # noqa: E402
from app.reading.traceability import measure_traceability  # noqa: E402
from eval.extract.coverage_by_doc import _default_paths, _sha256  # noqa: E402
from eval.extract.splits import load_splits  # noqa: E402


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pdfs", nargs="*", type=Path)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--cache", type=Path, default=None, help="eval-only raw read cache")
    args = parser.parse_args(argv)
    if args.cache:
        from eval.extract.read_cache import install

        install(args.cache)
    paths = list(args.pdfs) or _default_paths()
    registered = {d.sha256: d for d in load_splits()}
    lines = [
        "# Source traceability per document (found values whose excerpt is on the cited page)",
        "",
        "| Document | Split | Found values | On the cited page | Rate | With cell box |",
        "|---|---|---|---|---|---|",
    ]
    for path in paths:
        result = read_text_layer(path)
        with PdfFile(path) as pdf:
            texts = [pdf.page_text(i) for i in range(len(pdf))]
        report = measure_traceability(result.candidates, texts)
        doc = registered.get(_sha256(path))
        rate = f"{report.rate * 100:.2f}%" if report.rate is not None else "n/a"
        lines.append(
            f"| {path.name} | {doc.split if doc else 'unregistered'} | {report.material} "
            f"| {report.traced} | {rate} | {report.with_cell} |"
        )
        if (doc is None or doc.split != "holdout") and report.untraced:
            lines.append(
                f"|  | untraced keys: {', '.join(sorted(set(report.untraced))[:12])} | | | | |"
            )
        print(lines[-1], flush=True)
    text = "\n".join(lines) + "\n"
    if args.out is not None:
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
