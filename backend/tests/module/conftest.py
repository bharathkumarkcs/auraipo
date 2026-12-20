"""Fixtures of the P2 route tests: a real app on a temporary database and artifact folder."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from app.main import create_app
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[FastAPI]:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'p2.sqlite'}")
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path / "artifacts"))
    yield create_app(init_on_create=True)


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)
