"""Train / validation / hold-out split of real offer documents, by company (datasets/HOLDOUT.yaml)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SPLITS_PATH = ROOT / "datasets" / "HOLDOUT.yaml"
SPLIT_NAMES = ("train", "validation", "holdout")


@dataclass(frozen=True)
class SplitDocument:
    company: str
    path: str
    doc_type: str
    sha256: str
    split: str


def load_splits(path: Path = SPLITS_PATH) -> tuple[SplitDocument, ...]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    docs: list[SplitDocument] = []
    for name in SPLIT_NAMES:
        for item in raw.get(name) or []:
            docs.append(
                SplitDocument(
                    company=str(item["company"]),
                    path=str(item["path"]),
                    doc_type=str(item["doc_type"]),
                    sha256=str(item["sha256"]),
                    split=name,
                )
            )
    companies: dict[str, str] = {}
    for d in docs:
        if companies.setdefault(d.company, d.split) != d.split:
            raise ValueError(
                f"company {d.company} is in two splits; split by company only"
            )
    return tuple(docs)


def split_of(sha256: str, path: Path = SPLITS_PATH) -> str | None:
    """The split of a document by its hash, or None when the document is not registered."""
    return next((d.split for d in load_splits(path) if d.sha256 == sha256), None)
