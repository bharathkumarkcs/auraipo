"""Owned read-only UTF-16 adapter for the shared handoff entry point."""

from __future__ import annotations

import codecs
import importlib.util
import sys
from pathlib import Path


def read_report_lines(path: Path, limit: int | None = None) -> list[str]:
    data = path.read_bytes()
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        lines = data.decode("utf-16").splitlines()
    else:
        lines = data.decode("utf-8").splitlines()
    return lines[:limit] if limit is not None else lines


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    tool_path = root / "tools" / "handoff.py"
    spec = importlib.util.spec_from_file_location("aura_shared_handoff", tool_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Shared handoff tool unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    original_read = module.read
    report_path = root / "reports" / "last_test.txt"

    def read(path: str, limit: int | None = None) -> list[str]:
        if Path(path).resolve() == report_path.resolve() and report_path.exists():
            return read_report_lines(report_path, limit)
        return original_read(path, limit)

    module.read = read
    original_argv = sys.argv
    try:
        sys.argv = [str(tool_path), "--final"]
        module.main()
    finally:
        sys.argv = original_argv


if __name__ == "__main__":
    main()
