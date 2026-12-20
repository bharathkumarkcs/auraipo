"""P2.10 route: page image and box overlay, with a fake page source. Not mounted in the app yet."""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.reading.page_routes import (
    PageSource,
    get_page_source,
    get_user_directory,
    router,
)
from app.reading.types import Box, Row
from fastapi import FastAPI
from fastapi.testclient import TestClient
from tests.unit.reading.page_app import install

PNG = b"\x89PNG\r\n\x1a\nfake"


class FakeSource:
    page_count = 5

    def page_png(self, doc_id: str, page_index: int, dpi: int) -> bytes:
        return PNG + f"{page_index}:{dpi}".encode()

    def page_size(self, doc_id: str, page_index: int) -> tuple[float, float]:
        return 612.0, 792.0

    def rows(self, doc_id: str, page_index: int) -> list[Row]:
        box = Box(x0=61.2, top=79.2, x1=306.0, bottom=158.4)
        return [
            Row(label="Revenue", values=(Decimal("1"),), raw=("1",), pdf_page_index=page_index,
                top=79.2, bottom=158.4, box=box, confidence=Decimal("1"))
        ]  # fmt: skip


class SeededDirectory:
    """Synthetic users for tests only."""

    def roles_for(self, user_id: str) -> list[str] | None:
        return {"u-maker": ["MAKER"]}.get(user_id)


def client(source: PageSource | None) -> TestClient:
    app = install(FastAPI())
    app.include_router(router)
    if source is not None:
        app.dependency_overrides[get_page_source] = lambda: source
    app.dependency_overrides[get_user_directory] = lambda: SeededDirectory()
    return TestClient(app, headers={"X-Acting-User": "u-maker"})


@pytest.mark.unit
def test_image_route_returns_png_with_cache_headers_at_the_requested_dpi() -> None:
    response = client(FakeSource()).get("/documents/d1/pages/2/image?dpi=300")

    assert response.status_code == 200 and response.headers["content-type"] == "image/png"
    assert response.content.endswith(b"2:300")
    assert "immutable" in response.headers["cache-control"]


@pytest.mark.unit
@pytest.mark.parametrize("dpi", [9999, 301, 49])
def test_dpi_outside_the_range_is_rejected(dpi: int) -> None:
    response = client(FakeSource()).get(f"/documents/d1/pages/2/image?dpi={dpi}")

    assert response.status_code == 422


@pytest.mark.unit
def test_boxes_route_returns_normalised_decimals_as_strings() -> None:
    body = client(FakeSource()).get("/documents/d1/pages/2/boxes").json()

    assert body["page_index"] == 2 and body["items"][0]["label"] == "Revenue"
    assert body["items"][0]["box"] == {
        "x0": "0.100000",
        "y0": "0.100000",
        "x1": "0.500000",
        "y1": "0.200000",
    }


@pytest.mark.unit
def test_page_out_of_range_is_404() -> None:
    assert client(FakeSource()).get("/documents/d1/pages/5/image").status_code == 404
    assert client(FakeSource()).get("/documents/d1/pages/-1/boxes").status_code == 404


@pytest.mark.unit
def test_without_a_page_source_the_route_says_not_implemented() -> None:
    assert client(None).get("/documents/d1/pages/0/image").status_code == 501
