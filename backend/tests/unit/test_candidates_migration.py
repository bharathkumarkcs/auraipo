"""T1: the candidates migration (0002) adds conflict_item_details and reverses cleanly."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

ROOT = Path(__file__).resolve().parents[2]


def _cfg(url: str) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


@pytest.mark.unit
def test_0002_and_0003_up_down_up(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'm.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    cfg = _cfg(url)
    command.upgrade(cfg, "head")
    engine = create_engine(url)
    assert {"conflict_item_details", "gold_labels"} <= set(inspect(engine).get_table_names())
    columns = {c["name"] for c in inspect(engine).get_columns("conflict_item_details")}
    assert {
        "conflict_id",
        "deal_id",
        "kind",
        "page_a",
        "page_b",
        "value_a",
        "value_b",
    } <= columns
    command.downgrade(cfg, "0001")
    left = set(inspect(create_engine(url)).get_table_names())
    assert not ({"conflict_item_details", "gold_labels"} & left)
    command.upgrade(cfg, "head")
    assert {"conflict_item_details", "gold_labels"} <= set(
        inspect(create_engine(url)).get_table_names()
    )
