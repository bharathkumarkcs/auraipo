"""Registers the `slow` marker used by the end-to-end tests (pyproject.toml is not ours to edit)."""

from __future__ import annotations

import pytest


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "slow: real-document runs that take a minute or more")
