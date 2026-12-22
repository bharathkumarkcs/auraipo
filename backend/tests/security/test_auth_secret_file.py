"""The session secret is kept across restarts, so open-desk guest workspaces are not lost."""

from __future__ import annotations

from pathlib import Path

from app.security.auth_secret_file import load_or_create_auth_secret


def test_same_secret_after_a_restart(tmp_path: Path) -> None:
    path = tmp_path / "db" / ".session_secret"
    first = load_or_create_auth_secret(path)
    again = load_or_create_auth_secret(path)
    assert first == again and len(first) == 32
    assert path.exists()
