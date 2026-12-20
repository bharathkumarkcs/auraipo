"""Leave-one-group-out folds over train + dev + DEV2 (datasets/FOLDS.yaml, ADR-0053).

    python eval/extract/folds.py G1            # prints the held-out stems, comma-separated
    python eval/extract/folds.py G1 --others   # prints every other development stem
The output feeds `score_verified.py --split pool --docs ...`.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
FOLDS = ROOT / "datasets" / "FOLDS.yaml"


def load_groups(path: Path = FOLDS) -> dict[str, list[str]]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    groups = {str(k): [str(s) for s in v] for k, v in (raw.get("groups") or {}).items()}
    seen: set[str] = set()
    for stems in groups.values():
        clash = seen.intersection(stems)
        if clash:
            raise ValueError(f"document in two groups: {sorted(clash)}")
        seen.update(stems)
    return groups


def members(group: str, others: bool = False, path: Path = FOLDS) -> list[str]:
    groups = load_groups(path)
    if group not in groups:
        raise KeyError(group)
    if not others:
        return groups[group]
    return [s for name, stems in groups.items() if name != group for s in stems]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("group")
    parser.add_argument("--others", action="store_true")
    args = parser.parse_args(argv)
    print(",".join(members(args.group, args.others)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
