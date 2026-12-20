"""P2.10 security fix: page routes check the deal, the confidentiality level, doc_id and dpi."""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.reading.page_routes import get_page_source
from app.reading.types import Box, Row
from fastapi import FastAPI
from fastapi.testclient import TestClient
from tests.module.p2_helpers import create_deal, error_code, headers, make_pdf, upload

pytestmark = pytest.mark.module


class _Source:
    page_count = 2
    calls = 0

    def page_png(self, doc_id: str, page_index: int, dpi: int) -> bytes:
        type(self).calls += 1
        return b"\x89PNG\r\n\x1a\nfake" + f"{dpi}".encode()

    def page_size(self, doc_id: str, page_index: int) -> tuple[float, float]:
        return 500.0, 1000.0

    def rows(self, doc_id: str, page_index: int) -> list[Row]:
        box = Box(x0=100.0, top=200.0, x1=400.0, bottom=250.0)
        return [Row(label="Revenue", values=(Decimal("1"),), raw=("1",), pdf_page_index=page_index,
                    top=200.0, bottom=250.0, box=box, confidence=Decimal("1"))]  # fmt: skip


def _doc(client: TestClient, user: str, level: str = "INTERNAL") -> str:
    deal_id = create_deal(client, user)
    got = upload(client, deal_id, make_pdf(), user=user, confidentiality=level)
    assert got.status_code == 201, got.text
    return str(got.json()["result"]["doc_id"])


def _wire(app: FastAPI) -> None:
    _Source.calls = 0
    app.dependency_overrides[get_page_source] = lambda: _Source()


def test_own_deal_document_is_readable(app: FastAPI, client: TestClient) -> None:
    _wire(app)
    doc = _doc(client, "u-maker")
    response = client.get(f"/api/v1/documents/{doc}/pages/0/boxes", headers=headers("u-maker"))
    assert response.status_code == 200


def test_a_document_of_another_deal_is_not_found_and_source_is_untouched(
    app: FastAPI, client: TestClient
) -> None:
    _wire(app)
    doc = _doc(client, "u-dual")  # created by u-dual: u-maker has no access to this deal
    response = client.get(f"/api/v1/documents/{doc}/pages/0/image", headers=headers("u-maker"))
    assert response.status_code == 404
    assert error_code(response) == "NOT_FOUND"
    assert _Source.calls == 0


def test_a_confidential_document_is_forbidden_to_a_role_below_its_level(
    app: FastAPI, client: TestClient
) -> None:
    _wire(app)
    doc = _doc(client, "u-dual", level="CONFIDENTIAL")
    response = client.get(f"/api/v1/documents/{doc}/pages/0/image", headers=headers("u-reviewer"))
    assert response.status_code == 403
    assert error_code(response) == "ROLE_FORBIDDEN"
    assert _Source.calls == 0
    allowed = client.get(f"/api/v1/documents/{doc}/pages/0/image", headers=headers("u-auditor"))
    assert allowed.status_code == 200


def test_an_unknown_document_is_not_found(app: FastAPI, client: TestClient) -> None:
    _wire(app)
    response = client.get("/api/v1/documents/doc-1/pages/0/image", headers=headers("u-auditor"))
    assert response.status_code == 404 and error_code(response) == "NOT_FOUND"


@pytest.mark.parametrize("dpi", ["9999", "301", "49", "0", "-5", "abc"])
def test_dpi_outside_the_allowed_range_is_rejected(
    app: FastAPI, client: TestClient, dpi: str
) -> None:
    _wire(app)
    doc = _doc(client, "u-maker")
    response = client.get(
        f"/api/v1/documents/{doc}/pages/0/image?dpi={dpi}", headers=headers("u-maker")
    )
    assert response.status_code == 422 and error_code(response) == "VALIDATION_ERROR"


def test_a_long_doc_id_is_rejected_before_any_lookup(app: FastAPI, client: TestClient) -> None:
    _wire(app)
    response = client.get(
        f"/api/v1/documents/{'a' * 65}/pages/0/image", headers=headers("u-auditor")
    )
    assert response.status_code == 422


def test_errors_use_the_standard_envelope_not_detail(app: FastAPI, client: TestClient) -> None:
    body = client.get("/api/v1/documents/doc-1/pages/0/image").json()
    assert body["status"] == "ERROR" and "detail" not in body
    assert body["exceptions"][0]["code"] == "ROLE_FORBIDDEN"
