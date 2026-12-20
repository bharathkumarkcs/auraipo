"""Security tests for P1.2 encrypted secret store (T-SEC secrets, AC-AD-3)."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select


@pytest.mark.security
def test_t_sec_secret_encrypted_at_rest_and_roundtrips(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Secrets are encrypted at rest with SECRET_MASTER_KEY and never stored in plaintext."""
    from app.db import create_session_factory, init_db
    from app.models.admin import SecretEntry
    from app.secret_store import SecretStore

    monkeypatch.setenv("SECRET_MASTER_KEY", "unit-test-master-key-32-bytes-ok")
    sf = create_session_factory(f"sqlite:///{tmp_path / 'sec.db'}")
    init_db(sf)
    store = SecretStore(sf)

    raw_secret = "sk-ant-api03-supersecret-value-1234567890"
    meta = store.set_key("anthropic", raw_secret, updated_by="u-admin")
    assert meta["provider"] == "anthropic"
    assert meta["configured"] is True
    assert raw_secret not in str(meta)

    with sf() as session:
        row = session.scalar(select(SecretEntry).where(SecretEntry.provider == "anthropic"))
        assert row is not None
        assert raw_secret not in row.ciphertext
        assert row.ciphertext != raw_secret

    assert store.get_decrypted("anthropic") == raw_secret


@pytest.mark.security
def test_t_sec_secret_missing_master_key_fails_closed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Missing SECRET_MASTER_KEY must fail closed and never store plaintext."""
    from app.db import create_session_factory, init_db
    from app.errors import AppError
    from app.secret_store import SecretStore

    monkeypatch.delenv("SECRET_MASTER_KEY", raising=False)
    sf = create_session_factory(f"sqlite:///{tmp_path / 'sec_fail.db'}")
    init_db(sf)
    store = SecretStore(sf)

    with pytest.raises(AppError):
        store.set_key("openai", "sk-proj-secret-9999", updated_by="u-admin")


@pytest.mark.security
def test_t_sec_wrong_master_key_cannot_decrypt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Decrypting with a different master key fails cleanly."""
    from app.db import create_session_factory, init_db
    from app.errors import AppError
    from app.secret_store import SecretStore

    sf = create_session_factory(f"sqlite:///{tmp_path / 'sec_wrong.db'}")
    init_db(sf)
    store = SecretStore(sf)

    monkeypatch.setenv("SECRET_MASTER_KEY", "master-key-A")
    store.set_key("gemini", "AIzaSySecretTestKey1234567890", updated_by="u-admin")

    monkeypatch.setenv("SECRET_MASTER_KEY", "master-key-B")
    with pytest.raises(AppError):
        store.get_decrypted("gemini")


@pytest.mark.security
def test_t_sec_ac_ad_3_api_never_returns_or_logs_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """AC-AD-3: API responses and logs never contain the plaintext key."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'api_sec.db'}")
    monkeypatch.setenv("SECRET_MASTER_KEY", "api-test-master-key")
    from app.main import create_app

    client = TestClient(create_app())
    headers = {"X-Acting-User": "u-admin"}
    raw_secret = "sk-live-never-return-or-log-this-secret-98765"

    with caplog.at_level(logging.DEBUG):
        post_resp = client.post(
            "/api/v1/admin/keys",
            headers=headers,
            json={"provider": "openai", "api_key": raw_secret},
        )
        assert post_resp.status_code == 200
        assert raw_secret not in post_resp.text

        list_resp = client.get("/api/v1/admin/keys", headers=headers)
        assert list_resp.status_code == 200
        assert raw_secret not in list_resp.text
        items = list_resp.json()["result"]["items"]
        assert any(i["provider"] == "openai" and i["configured"] is True for i in items)

        test_resp = client.post("/api/v1/admin/keys/openai/test", headers=headers)
        assert test_resp.status_code == 200
        assert raw_secret not in test_resp.text
        assert test_resp.json()["result"]["ok"] is True

    assert raw_secret not in caplog.text
