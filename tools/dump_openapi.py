"""Dump FastAPI OpenAPI schema to web/tests/fixtures/openapi.json without network or DB writes."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REHEARSAL_BACKEND = Path(__file__).resolve().parents[1] / "backend"
DEFAULT_LOCAL_BACKEND = ROOT / "backend"
DEFAULT_OUT = ROOT / "web" / "tests" / "fixtures" / "openapi.json"


def _load_create_app(backend_dir: Path):
    sys.path.insert(0, str(backend_dir))
    from app.main import create_app

    return create_app


def main() -> int:
    parser = argparse.ArgumentParser(description="Export AURA-IPO OpenAPI schema JSON")
    parser.add_argument(
        "--backend",
        type=Path,
        default=(
            DEFAULT_REHEARSAL_BACKEND
            if DEFAULT_REHEARSAL_BACKEND.is_dir()
            else DEFAULT_LOCAL_BACKEND
        ),
        help="Backend root directory containing app/main.py",
    )
    parser.add_argument(
        "--out", type=Path, default=DEFAULT_OUT, help="Output openapi.json path"
    )
    args = parser.parse_args()

    backend_dir = args.backend
    try:
        create_app = _load_create_app(backend_dir)
    except Exception:
        if backend_dir != DEFAULT_LOCAL_BACKEND:
            sys.path = [p for p in sys.path if p != str(backend_dir)]
            backend_dir = DEFAULT_LOCAL_BACKEND
            create_app = _load_create_app(backend_dir)
        else:
            raise

    app = create_app(database_url="sqlite:///:memory:", init_on_create=False)
    schema = app.openapi()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    path_count = len(schema.get("paths", {}))
    print(f"Wrote OpenAPI schema ({path_count} paths) from {backend_dir} -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
