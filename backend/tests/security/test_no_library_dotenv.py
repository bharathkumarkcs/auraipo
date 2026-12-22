"""A library must not load a .env file into the server (it once replaced the session secret)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[2]
PROBE = """
import os, sys
before = set(os.environ)
import app  # noqa: F401
try:
    import litellm  # noqa: F401
except ImportError:
    sys.exit(0)
added = sorted(set(os.environ) - before - {"LITELLM_MODE"})
print(",".join(added))
"""


def test_importing_the_llm_library_adds_no_settings_from_a_dotenv_file(tmp_path: Path) -> None:
    # Run as a script file, like the server: dotenv then searches up from the library's folder.
    probe = tmp_path / "probe.py"
    probe.write_text(PROBE, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in {"SECRET_MASTER_KEY", "LITELLM_MODE"}}
    env["PYTHONPATH"] = str(BACKEND)
    result = subprocess.run(
        [sys.executable, str(probe)], cwd=BACKEND, env=env, capture_output=True, text=True,
        timeout=120, check=False,
    )  # fmt: skip
    if result.returncode != 0:
        pytest.fail(result.stderr[-500:])
    added = [name for name in result.stdout.strip().split(",") if name]
    assert "SECRET_MASTER_KEY" not in added
    assert "DATABASE_URL" not in added
