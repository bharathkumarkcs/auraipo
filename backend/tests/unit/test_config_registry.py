"""Tests for P1.1 configuration registry (T-ADM-01..10, AC-AD-1, AC-AD-2)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.mark.unit
def test_t_adm_01_precedence_default_env_console(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """T-ADM-01: Precedence is console > environment > code default (AD-11)."""
    from app.db import create_session_factory, init_db
    from app.runtime_config import ConfigRegistry

    db_url = f"sqlite:///{tmp_path / 'cfg.db'}"
    sf = create_session_factory(db_url)
    init_db(sf)

    # 1. Default
    monkeypatch.delenv("MAX_PDF_PAGES", raising=False)
    reg = ConfigRegistry(sf)
    val, src = reg.get_with_source("MAX_PDF_PAGES")
    assert val == 800
    assert src == "default"

    # 2. Environment beats default
    monkeypatch.setenv("MAX_PDF_PAGES", "600")
    val, src = reg.get_with_source("MAX_PDF_PAGES")
    assert val == 600
    assert src == "env"

    # 3. Console beats environment
    reg.set("MAX_PDF_PAGES", 950, set_by="u-admin", reason="Increase for large RHP")
    val, src = reg.get_with_source("MAX_PDF_PAGES")
    assert val == 950
    assert src == "console"


@pytest.mark.unit
def test_t_adm_02_typed_settings_decimal_bool_int(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """T-ADM-02: Typed settings return Decimal, bool, int, str accurately."""
    from app.db import create_session_factory, init_db
    from app.runtime_config import ConfigRegistry

    sf = create_session_factory(f"sqlite:///{tmp_path / 'cfg2.db'}")
    init_db(sf)
    reg = ConfigRegistry(sf)

    assert isinstance(reg.get("CONF_REVIEW_BELOW"), Decimal)
    assert isinstance(reg.get("PUBLIC_MODE"), bool)
    assert isinstance(reg.get("MAX_UPLOAD_MB"), int)
    assert isinstance(reg.get("LLM_MODE"), str)

    monkeypatch.setenv("PUBLIC_MODE", "true")
    assert reg.get("PUBLIC_MODE") is True


@pytest.mark.unit
def test_t_adm_03_range_and_choice_validation(tmp_path: Path) -> None:
    """T-ADM-03: Out-of-range and invalid choice values are rejected."""
    from app.db import create_session_factory, init_db
    from app.errors import AppError
    from app.runtime_config import ConfigRegistry

    sf = create_session_factory(f"sqlite:///{tmp_path / 'cfg3.db'}")
    init_db(sf)
    reg = ConfigRegistry(sf)

    with pytest.raises(AppError) as exc:
        reg.set("MAX_PDF_PAGES", 999999, set_by="u-admin", reason="too big")
    assert exc.value.code == "VALIDATION_ERROR"

    with pytest.raises(AppError) as exc2:
        reg.set("CONF_REVIEW_BELOW", Decimal("1.5"), set_by="u-admin", reason=">1")
    assert exc2.value.code == "VALIDATION_ERROR"

    with pytest.raises(AppError) as exc3:
        reg.set("LLM_MODE", "invalid_mode", set_by="u-admin", reason="bad choice")
    assert exc3.value.code == "VALIDATION_ERROR"


@pytest.mark.unit
def test_t_adm_04_unknown_key_rejected(tmp_path: Path) -> None:
    """T-ADM-04: Unknown config keys cannot be set or read."""
    from app.db import create_session_factory, init_db
    from app.errors import AppError
    from app.runtime_config import ConfigRegistry

    sf = create_session_factory(f"sqlite:///{tmp_path / 'cfg4.db'}")
    init_db(sf)
    reg = ConfigRegistry(sf)

    with pytest.raises(AppError) as exc:
        reg.set("NON_EXISTENT_KEY", "x", set_by="u-admin", reason="bad")
    assert exc.value.code == "NOT_FOUND"


@pytest.mark.unit
def test_t_adm_05_history_and_revert(tmp_path: Path) -> None:
    """T-ADM-05 / AC-AD-2: Every change logs before/after and can be reverted."""
    from app.db import create_session_factory, init_db
    from app.runtime_config import ConfigRegistry

    sf = create_session_factory(f"sqlite:///{tmp_path / 'cfg5.db'}")
    init_db(sf)
    reg = ConfigRegistry(sf)

    h1 = reg.set("OCR_DPI", 300, set_by="u-admin", reason="Higher DPI for Hindi")
    h2 = reg.set("OCR_DPI", 450, set_by="u-admin", reason="Even higher DPI")
    assert reg.get("OCR_DPI") == 450

    history = reg.history("OCR_DPI")
    assert len(history) == 2
    assert history[0]["new_value"] == "450"
    assert history[0]["old_value"] == "300"
    assert history[1]["new_value"] == "300"

    reverted = reg.revert(h2["id"], set_by="u-admin", reason="Too slow at 450")
    assert reg.get("OCR_DPI") == 300
    assert reverted["old_value"] == "450"
    assert reverted["new_value"] == "300"
    assert h1["id"] != h2["id"]


@pytest.mark.unit
def test_t_adm_06_clear_console_override_restores_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """T-ADM-06: Reverting initial override to None restores env/default."""
    from app.db import create_session_factory, init_db
    from app.runtime_config import ConfigRegistry

    sf = create_session_factory(f"sqlite:///{tmp_path / 'cfg6.db'}")
    init_db(sf)
    reg = ConfigRegistry(sf)

    monkeypatch.setenv("MAX_UPLOAD_MB", "75")
    h1 = reg.set("MAX_UPLOAD_MB", 100, set_by="u-admin", reason="Temporary bump")
    assert reg.get("MAX_UPLOAD_MB") == 100

    reg.revert(h1["id"], set_by="u-admin", reason="Restore env")
    val, src = reg.get_with_source("MAX_UPLOAD_MB")
    assert val == 75
    assert src == "env"


@pytest.mark.contract
def test_t_adm_07_to_10_admin_config_api(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """T-ADM-07..10 / AC-AD-1: Admin config GET, PUT, history, revert via REST API."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'api_cfg.db'}")
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path / "artifacts"))
    from app.main import create_app

    client = TestClient(create_app())
    headers = {"X-Acting-User": "u-admin"}

    # GET config
    resp = client.get("/api/v1/admin/config", headers=headers)
    assert resp.status_code == 200
    items = {item["key"]: item for item in resp.json()["result"]["items"]}
    assert items["LLM_MAX_RETRIES"]["value"] == 2
    assert items["LLM_MAX_RETRIES"]["source"] == "default"
    assert items["MAX_PDF_PAGES"]["value"] == 800

    # PUT config
    resp2 = client.put(
        "/api/v1/admin/config",
        headers=headers,
        json={"key": "MAX_PDF_PAGES", "value": 900, "reason": "Large DRHP"},
    )
    assert resp2.status_code == 200
    assert resp2.json()["result"]["value"] == 900

    # Immediate read reflects change (AC-AD-1)
    resp3 = client.get("/api/v1/admin/config", headers=headers)
    items3 = {item["key"]: item for item in resp3.json()["result"]["items"]}
    assert items3["MAX_PDF_PAGES"]["value"] == 900
    assert items3["MAX_PDF_PAGES"]["source"] == "console"

    # Out of range rejected (422)
    bad = client.put(
        "/api/v1/admin/config",
        headers=headers,
        json={"key": "MAX_PDF_PAGES", "value": 99999, "reason": "bad"},
    )
    assert bad.status_code == 422

    # History & revert
    hist = client.get("/api/v1/admin/config/history", headers=headers)
    assert hist.status_code == 200
    entries = hist.json()["result"]["items"]
    assert len(entries) >= 1
    hid = entries[0]["id"]

    rev = client.post(
        "/api/v1/admin/config/revert",
        headers=headers,
        json={"history_id": hid, "reason": "Revert test"},
    )
    assert rev.status_code == 200
    assert client.get("/api/v1/admin/config", headers=headers).json()["result"]["items"]
