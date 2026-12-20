"""Coverage of the 25 bank mandatory fields per real offer document (ACCURACY_PLAN step 0).

Counts which bank fields the reader FOUND a value for, after reader keys are joined to the
dictionary keys (fields/key_aliases.yaml). A found field is not a correct field: this is
coverage only, never accuracy. Hold-out documents print their total only, so no one writes
rules from their misses (ACCURACY_PLAN section 7).

Run from backend/:  PYTHONPATH=. python ../eval/extract/coverage_by_doc.py [--out reports/x.md]
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for extra in (ROOT, ROOT / "backend"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from app.extract.bank_fields import (  # noqa: E402
    FOUND,
    BankFieldMapping,
    BankFieldStatus,
    bank_field_coverage,
)
from eval.extract.splits import load_splits  # noqa: E402

_MARK = {FOUND: "Y", "NOT_IN_DOCUMENT_TYPE": "n/a", "BLANK_IN_DOCUMENT": "[●]"}
MAIN_TYPES = frozenset({"DRHP", "RHP", "PROSPECTUS"})
HOLDOUT = "holdout"


@dataclass(frozen=True)
class DocumentCoverage:
    name: str
    split: str
    rows: tuple[BankFieldStatus, ...]

    @property
    def found(self) -> int:
        return sum(1 for r in self.rows if r.status == FOUND)

    @property
    def total(self) -> int:
        return len(self.rows)

    def count(self, status: str) -> int:
        return sum(1 for r in self.rows if r.status == status)


def coverage_for_keys(
    name: str,
    split: str,
    found_keys: Iterable[str],
    *,
    blank_keys: Iterable[str] = (),
    document_type: str | None = None,
    mappings: Sequence[BankFieldMapping] | None = None,
    aliases: Mapping[str, str] | None = None,
) -> DocumentCoverage:
    return DocumentCoverage(
        name,
        split,
        bank_field_coverage(
            found_keys,
            blank_keys=blank_keys,
            document_type=document_type,
            mappings=mappings,
            aliases=aliases,
        ),
    )


def render_markdown(docs: Sequence[DocumentCoverage]) -> str:
    """Per-field table for train and validation documents; totals for every document."""
    open_docs = [d for d in docs if d.split != HOLDOUT]
    lines = ["# Bank mandatory fields found per document (coverage, not accuracy)", ""]
    if open_docs:
        head = " | ".join(d.name for d in open_docs)
        lines += [
            f"| Bank field | Sev. | {head} |",
            "|---|---|" + "---|" * len(open_docs),
        ]
        for i, row in enumerate(open_docs[0].rows):
            cells = " | ".join(_MARK.get(d.rows[i].status, "-") for d in open_docs)
            sev = "CRITICAL" if row.severity == "CRITICAL" else "NON"
            lines.append(f"| {row.bank_name} | {sev} | {cells} |")
        lines.append("")
    lines += [
        "| Document | Split | Found | Not in this document type | Printed blank |"
    ]
    lines += ["|---|---|---|---|---|"]
    lines += [
        f"| {d.name} | {d.split} | {d.found}/{d.total} | {d.count('NOT_IN_DOCUMENT_TYPE')} "
        f"| {d.count('BLANK_IN_DOCUMENT')} |"
        for d in docs
    ]
    lines += [
        "",
        "Y = found; n/a = this document type never holds the field; [●] = printed blank;",
        "- = missed. Hold-out documents show the totals only (ACCURACY_PLAN section 7).",
    ]
    return "\n".join(lines) + "\n"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def measure(paths: Sequence[Path]) -> list[DocumentCoverage]:
    from app.reading.pipeline import FOUND as READ_FOUND
    from app.reading.pipeline import read_text_layer

    registered = {d.sha256: d for d in load_splits()}
    out: list[DocumentCoverage] = []
    for path in paths:
        result = read_text_layer(path)
        keys = [c.field_key for c in result.candidates if c.status == READ_FOUND]
        blank = [c.field_key for c in result.candidates if c.status == "NOT_DISCLOSED"]
        doc = registered.get(_sha256(path))
        out.append(
            coverage_for_keys(
                path.name,
                doc.split if doc else "unregistered",
                keys,
                blank_keys=blank,
                document_type=doc.doc_type if doc else None,
            )
        )
        print(f"{path.name}: {out[-1].found}/{out[-1].total}", flush=True)
    return out


def _default_paths() -> list[Path]:
    paths = [ROOT / d.path for d in load_splits() if d.doc_type in MAIN_TYPES]
    return [p for p in paths if p.is_file()]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "pdfs", nargs="*", type=Path, help="default: DRHP/RHP files in HOLDOUT.yaml"
    )
    parser.add_argument(
        "--out", type=Path, default=None, help="write the markdown table here"
    )
    args = parser.parse_args(argv)
    paths = list(args.pdfs) or _default_paths()
    if not paths:
        print(
            "no sample PDFs found; run python tools/fetch_samples.py", file=sys.stderr
        )
        return 1
    text = render_markdown(measure(paths))
    if args.out is not None:
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
