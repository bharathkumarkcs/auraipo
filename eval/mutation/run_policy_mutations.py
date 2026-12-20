"""Run the existing policy boundary tests against one operator mutation at a time."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SWAPS = {
    "GTE": "GT",
    "GT": "GTE",
    "LTE": "LT",
    "LT": "LTE",
    "EQ": "NE",
    "NE": "EQ",
    "IN": "NOT_IN",
    "NOT_IN": "IN",
    "GE_ORDINAL": "LE_ORDINAL",
    "LE_ORDINAL": "GE_ORDINAL",
    "BETWEEN": "BETWEEN_EXCLUSIVE",
}
TESTS = "tests/unit/policy/test_mutation_matrix.py"


def run_mutant(operator: str) -> int:
    import pytest
    from app.policy import engine

    original = engine._compare

    def compare(actual, op, threshold, scale):
        if op != operator:
            return original(actual, op, threshold, scale)
        replacement = SWAPS[op]
        if replacement == "BETWEEN_EXCLUSIVE":
            return original(actual, op, threshold, scale) and actual not in threshold
        return original(actual, replacement, threshold, scale)

    engine._compare = compare
    try:
        return int(pytest.main([TESTS, "-xq", "-p", "no:cacheprovider"]))
    finally:
        engine._compare = original


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mutant", choices=sorted(SWAPS))
    args = parser.parse_args()
    if args.mutant:
        return run_mutant(args.mutant)

    env = {**os.environ, "PYTHONPATH": str(ROOT / "backend"), "PYTHONIOENCODING": "utf-8"}
    base = subprocess.run(
        [sys.executable, "-m", "pytest", TESTS, "-q", "-p", "no:cacheprovider"],
        cwd=ROOT / "backend",
        env=env,
        check=False,
    )
    if base.returncode:
        return base.returncode
    killed = 0
    for operator in SWAPS:
        mutation = subprocess.run(
            [sys.executable, __file__, "--mutant", operator],
            cwd=ROOT / "backend",
            env=env,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        caught = mutation.returncode == 1 and "AssertionError" in mutation.stdout
        killed += caught
        print(f"{operator} -> {SWAPS[operator]}: {'CAUGHT' if caught else 'MISSED'}")
        if not caught:
            print(mutation.stdout + mutation.stderr)
    print(f"Policy operator mutations caught: {killed}/{len(SWAPS)}")
    return int(killed != len(SWAPS))


if __name__ == "__main__":
    raise SystemExit(main())
