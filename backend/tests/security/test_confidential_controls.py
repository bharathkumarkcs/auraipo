"""P14: confidential-material controls (CONTRACTS 8.1, 8.2 and 8.5).

The two private-folder settings are registered and read-only, and a document labelled
CONFIDENTIAL is never accepted for a deal whose only AI provider is a cloud provider.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from app.main import create_app
from fastapi import FastAPI
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

ADMIN = {"X-Acting-User": "u-admin"}
UPLOADER = {"X-Acting-User": "u-checker"}  # MAKER may not store CONFIDENTIAL


def _app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, llm_mode: str) -> FastAPI:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'confidential.sqlite'}")
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setenv("ALLOW_ACTING_USER_HEADER", "true")
    monkeypatch.setenv("LLM_MODE", llm_mode)
    app = create_app(init_on_create=True)
    app.state.extract_autorun = False
    return app


def _synthetic_pdf() -> bytes:
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf)
    pdf.drawString(72, 750, "SYNTHETIC CONFIDENTIAL NOTE - NOT A REAL DOCUMENT")
    pdf.showPage()
    pdf.save()
    return buf.getvalue()


def _deal(client: TestClient) -> str:
    deal = client.post(
        "/api/v1/deals",
        json={
            "name": "SYNTHETIC Confidential",
            "issuer": "SYNTHETIC Ltd",
            "board": "MAINBOARD",
        },
        headers=UPLOADER,
    )
    assert deal.status_code == 201, deal.text
    return str(deal.json()["result"]["deal_id"])


def _upload(client: TestClient, deal_id: str, level: str):  # type: ignore[no-untyped-def]
    return client.post(
        f"/api/v1/deals/{deal_id}/documents",
        files={"file": ("synthetic_note.pdf", _synthetic_pdf(), "application/pdf")},
        data={
            "doc_type": "OTHER",
            "confidentiality": level,
            "licence_note": "SYNTHETIC",
        },
        headers=UPLOADER,
    )


def _upload_confidential(client: TestClient) -> int:
    return int(_upload(client, _deal(client), "CONFIDENTIAL").status_code)


@pytest.mark.security
def test_private_folder_settings_are_listed_read_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("BANK_PACKAGE_DIR", raising=False)
    monkeypatch.delenv("POLICY_PACK_DIR", raising=False)
    with TestClient(_app(tmp_path, monkeypatch, "off")) as client:
        items = client.get("/api/v1/admin/config", headers=ADMIN).json()["result"]["items"]
        by_key = {item["key"]: item for item in items}
        assert by_key["BANK_PACKAGE_DIR"]["value"] == "bank_package"
        assert by_key["POLICY_PACK_DIR"]["value"] == "policy/packs/local"
        for key in ("BANK_PACKAGE_DIR", "POLICY_PACK_DIR"):
            assert by_key[key]["category"] == "paths"
            assert by_key[key]["read_only"] is True
            refused = client.put(
                "/api/v1/admin/config",
                json={"key": key, "value": "elsewhere", "reason": "SYNTHETIC attempt"},
                headers=ADMIN,
            )
            assert refused.status_code == 422
        assert all(item["read_only"] is False for item in items if item["category"] != "paths")


@pytest.mark.security
def test_private_folder_setting_follows_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BANK_PACKAGE_DIR", str(tmp_path / "private"))
    with TestClient(_app(tmp_path, monkeypatch, "off")) as client:
        items = client.get("/api/v1/admin/config", headers=ADMIN).json()["result"]["items"]
        entry = next(item for item in items if item["key"] == "BANK_PACKAGE_DIR")
        assert entry["value"] == str(tmp_path / "private")
        assert entry["source"] == "env"


@pytest.mark.security
def test_confidential_upload_refused_when_only_provider_is_cloud(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with TestClient(_app(tmp_path, monkeypatch, "cloud")) as client:
        assert _upload_confidential(client) in {403, 409, 422}


@pytest.mark.security
def test_refusal_names_the_reason_and_stores_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with TestClient(_app(tmp_path, monkeypatch, "cloud")) as client:
        deal_id = _deal(client)
        response = _upload(client, deal_id, "CONFIDENTIAL")
        assert response.status_code == 409
        body = response.json()
        assert body["exceptions"][0]["code"] == "FILE_REJECTED"
        assert body["result"]["details"]["reason"] == "CLOUD_PROVIDER_ONLY"
        listed = client.get(f"/api/v1/deals/{deal_id}/documents", headers=ADMIN)
        assert listed.json()["result"]["items"] == []


@pytest.mark.security
@pytest.mark.parametrize("mode", ["off", "local", "hybrid", "auto"])
def test_confidential_upload_accepted_unless_the_only_provider_is_cloud(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    with TestClient(_app(tmp_path, monkeypatch, mode)) as client:
        assert _upload_confidential(client) == 201


@pytest.mark.security
@pytest.mark.parametrize("level", ["PUBLIC", "INTERNAL"])
def test_lower_levels_are_accepted_with_a_cloud_provider(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, level: str
) -> None:
    with TestClient(_app(tmp_path, monkeypatch, "cloud")) as client:
        assert _upload(client, _deal(client), level).status_code == 201


@pytest.mark.security
def test_confidential_upload_accepted_when_provider_is_local(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with TestClient(_app(tmp_path, monkeypatch, "local")) as client:
        assert _upload_confidential(client) == 201
