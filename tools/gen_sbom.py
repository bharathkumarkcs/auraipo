"""Generate a CycloneDX-like lightweight SBOM (docs/SBOM.json) from pip and npm."""

from __future__ import annotations

import datetime as dt
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "web"
OUT_PATH = ROOT / "docs" / "SBOM.json"


def collect_pip_packages() -> list[dict[str, str]]:
    proc = subprocess.run(
        [sys.executable, "-m", "pip", "list", "--format=json"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    items = json.loads(proc.stdout)
    return [
        {
            "ecosystem": "pypi",
            "name": str(item["name"]),
            "version": str(item["version"]),
            "purl": f"pkg:pypi/{str(item['name']).lower()}@{item['version']}",
        }
        for item in sorted(items, key=lambda x: str(x["name"]).lower())
    ]


def collect_npm_packages() -> list[dict[str, str]]:
    npm_bin = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm_bin or not (WEB_DIR / "package.json").is_file():
        return []
    proc = subprocess.run(
        [npm_bin, "ls", "--json", "--depth=0"],
        cwd=WEB_DIR,
        capture_output=True,
        text=True,
        check=False,
    )
    if not proc.stdout.strip():
        return []
    data = json.loads(proc.stdout)
    deps: dict[str, Any] = data.get("dependencies", {})
    out: list[dict[str, str]] = []
    for name in sorted(deps):
        ver = str(deps[name].get("version", "unknown"))
        out.append(
            {
                "ecosystem": "npm",
                "name": name,
                "version": ver,
                "purl": f"pkg:npm/{name}@{ver}",
            }
        )
    return out


def main() -> int:
    pypi = collect_pip_packages()
    npm = collect_npm_packages()
    sbom = {
        "schema": "aura-ipo-sbom-v1",
        "generated_at": dt.datetime.now(dt.UTC).isoformat().replace("+00:00", "Z"),
        "python_executable": Path(sys.executable).name,
        "summary": {
            "pypi_count": len(pypi),
            "npm_count": len(npm),
            "total_components": len(pypi) + len(npm),
        },
        "components": pypi + npm,
    }
    OUT_PATH.write_text(json.dumps(sbom, indent=2) + "\n", encoding="utf-8")
    print(
        f"SBOM written to {OUT_PATH.relative_to(ROOT)}: "
        f"{len(pypi)} pypi + {len(npm)} npm = {len(pypi) + len(npm)} components"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
