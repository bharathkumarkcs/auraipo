"""Shared helpers for the P2 route tests: a real app on a temp database, synthetic PDFs."""

from __future__ import annotations

import io
from typing import TYPE_CHECKING

from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

if TYPE_CHECKING:
    # starlette's TestClient is typed against httpx2; import it only for the checker.
    import httpx2 as httpx


def make_pdf(first_page: str = "RED HERRING PROSPECTUS", pages: int = 2) -> bytes:
    """A small valid PDF whose first page carries `first_page` (SYNTHETIC content)."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    for n in range(pages):
        pdf.drawString(72, 750, first_page if n == 0 else f"Synthetic page {n + 1}")
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def headers(user: str | None) -> dict[str, str]:
    return {"X-Acting-User": user} if user else {}


def create_deal(client: TestClient, user: str = "u-maker", name: str = "Synthetic Deal") -> str:
    response = client.post(
        "/api/v1/deals",
        json={"name": name, "issuer": "SYNTHETIC LTD", "board": "MAINBOARD"},
        headers=headers(user),
    )
    assert response.status_code == 201, response.text
    return str(response.json()["result"]["deal_id"])


def upload(
    client: TestClient,
    deal_id: str,
    data: bytes,
    *,
    user: str = "u-maker",
    filename: str = "rhp.pdf",
    **form: str,
) -> httpx.Response:
    return client.post(
        f"/api/v1/deals/{deal_id}/documents",
        files={"file": (filename, data, "application/pdf")},
        data=form,
        headers=headers(user),
    )


def error_code(response) -> str:  # type: ignore[no-untyped-def]
    return str(response.json()["exceptions"][0]["code"])
