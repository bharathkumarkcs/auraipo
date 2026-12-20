"""Environment bootstrap and static path defaults (Spec Section 16)."""

from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]


def get_data_root() -> Path:
    """Return local data root: AURA_DATA_ROOT, D:/aura-ipo-data if present, else ./.local_data."""
    env_root = os.getenv("AURA_DATA_ROOT", "").strip()
    if env_root:
        return Path(env_root)
    if os.name == "nt" and Path("D:/").exists():
        return Path("D:/aura-ipo-data")
    return ROOT_DIR / ".local_data"


DEFAULT_DB_URL = f"sqlite:///{(get_data_root() / 'db' / 'aura_ipo.sqlite').as_posix()}"
DEFAULT_ARTIFACT_DIR = str(get_data_root() / "artifacts")


def load_dotenv_if_present(env_path: Path | None = None) -> None:
    """Populate missing os.environ entries from .env without overriding explicit env vars."""
    path = env_path or (ROOT_DIR / ".env")
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip())


def get_database_url() -> str:
    """Return configured database URL, falling back to local data root when D: is absent."""
    default_url = f"sqlite:///{(get_data_root() / 'db' / 'aura_ipo.sqlite').as_posix()}"
    return os.getenv("DATABASE_URL") or default_url


def get_artifact_dir() -> Path:
    """Return configured artifact directory, falling back to local data root when D: is absent."""
    return Path(os.getenv("ARTIFACT_DIR") or (get_data_root() / "artifacts"))
