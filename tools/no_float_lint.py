"""AST lint enforcing BR-04 / AD-10: no float or round() in money-critical packages."""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIRS = [
    ROOT / "backend" / "app" / "calc",
    ROOT / "backend" / "app" / "policy",
    ROOT / "backend" / "app" / "outputs",
    ROOT / "backend" / "app" / "extract",
]


# A page-layout renderer (centimetres, font points) may opt in with this exact line.
# It allows float literals and the `float` name for layout sizes only; calls to
# float() and round() stay forbidden, so no money value can be turned into a float.
LAYOUT_MARKER = "# no-float-lint: layout-only"


def check_file(path: Path) -> list[str]:
    """Return a list of violation descriptions for a single Python file."""
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    violations: list[str] = []
    layout_only = any(line.startswith(LAYOUT_MARKER) for line in source.splitlines())

    for node in ast.walk(tree):
        if layout_only and (
            (isinstance(node, ast.Constant) and isinstance(node.value, float))
            or (isinstance(node, ast.Name) and node.id == "float")
        ):
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, float):
            violations.append(f"{path}:{node.lineno}: float literal {node.value!r} forbidden")
        elif isinstance(node, ast.Name) and node.id == "float":
            violations.append(f"{path}:{node.lineno}: reference to 'float' forbidden")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in {"float", "round"}:
                violations.append(
                    f"{path}:{node.lineno}: call to '{node.func.id}()' forbidden; use Decimal"
                )
    return violations


def main() -> int:
    parser = argparse.ArgumentParser(description="Check money-critical packages for float usage")
    parser.add_argument("--paths", nargs="*", help="Directories or files to scan")
    args = parser.parse_args()

    targets = [Path(p) for p in args.paths] if args.paths else DEFAULT_DIRS
    all_violations: list[str] = []

    for target in targets:
        if target.is_file():
            all_violations.extend(check_file(target))
        elif target.is_dir():
            for py_file in sorted(target.rglob("*.py")):
                all_violations.extend(check_file(py_file))

    if all_violations:
        for v in all_violations:
            print(f"ERROR: {v}", file=sys.stderr)
        return 1

    print("no-float-lint: OK (0 violations)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
