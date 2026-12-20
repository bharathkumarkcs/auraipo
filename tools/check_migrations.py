"""Verify Alembic migrations: single head, upgrade head -> downgrade base -> upgrade head."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
PY = sys.executable


def _run(cmd: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        db_path = (Path(tmp) / "migrations_check.sqlite").as_posix()
        env = dict(os.environ)
        env["DATABASE_URL"] = f"sqlite:///{db_path}"
        env["PYTHONPATH"] = os.pathsep.join([str(BACKEND), env.get("PYTHONPATH", "")]).rstrip(
            os.pathsep
        )

        heads = _run([PY, "-m", "alembic", "heads"], env)
        head_lines = [line for line in heads.stdout.splitlines() if "(head)" in line]
        if heads.returncode != 0 or len(head_lines) != 1:
            print(f"Expected 1 migration head, found {len(head_lines)}", file=sys.stderr)
            print(heads.stdout + heads.stderr, file=sys.stderr)
            return 1

        for step in (
            ["upgrade", "head"],
            ["downgrade", "base"],
            ["upgrade", "head"],
        ):
            proc = _run([PY, "-m", "alembic", *step], env)
            if proc.returncode != 0:
                print(f"alembic {' '.join(step)} failed:", file=sys.stderr)
                print(proc.stdout + proc.stderr, file=sys.stderr)
                return 1

    print(f"migrations OK: single head ({head_lines[0].strip()}), upgrade/downgrade/upgrade passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
