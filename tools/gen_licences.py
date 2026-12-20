"""Generate LICENCES.md from the installed Python environment (pip-licenses)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "LICENCES.md"


def main() -> int:
    proc = subprocess.run(
        [sys.executable, "-m", "piplicenses", "--format=json", "--with-urls"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
        return 1

    rows = sorted(json.loads(proc.stdout), key=lambda r: str(r.get("Name", "")).lower())
    lines = [
        "# Third-Party Python Package Licences",
        "",
        "Generated from `backend/requirements.lock` via `pip-licenses`.",
        "",
        f"Total packages: **{len(rows)}**",
        "",
        "| Package | Version | Licence |",
        "| --- | --- | --- |",
    ]
    for row in rows:
        name = row.get("Name", "")
        version = row.get("Version", "")
        lic = row.get("License", "")
        lines.append(f"| `{name}` | `{version}` | {lic} |")
    lines.append("")
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {OUT} ({len(rows)} packages)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
