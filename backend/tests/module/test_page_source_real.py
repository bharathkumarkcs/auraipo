"""The page routes over a real vault blob (no fake source): image, boxes, tamper, bad page."""

from __future__ import annotations

import pytest
from app.models.documents import Document
from app.vault.service import blob_root
from app.vault.store import BlobStore
from fastapi import FastAPI
from fastapi.testclient import TestClient
from tests.module.p2_helpers import create_deal, error_code, headers, make_pdf, upload

pytestmark = pytest.mark.module


def _doc(client: TestClient) -> str:
    deal_id = create_deal(client)
    return str(
        upload(client, deal_id, make_pdf(), confidentiality="PUBLIC").json()["result"]["doc_id"]
    )


def test_image_and_boxes_come_from_the_stored_pdf(client: TestClient) -> None:
    doc = _doc(client)
    image = client.get(f"/api/v1/documents/{doc}/pages/1/image?dpi=60", headers=headers("u-maker"))
    assert image.status_code == 200 and image.content.startswith(b"\x89PNG")
    boxes = client.get(f"/api/v1/documents/{doc}/pages/1/boxes", headers=headers("u-maker"))
    assert boxes.status_code == 200 and boxes.json()["page_index"] == 1
    assert isinstance(boxes.json()["items"], list)


def test_a_page_past_the_end_is_not_found(client: TestClient) -> None:
    doc = _doc(client)
    response = client.get(f"/api/v1/documents/{doc}/pages/2/image", headers=headers("u-maker"))
    assert response.status_code == 404 and error_code(response) == "NOT_FOUND"


def test_a_blob_that_fails_its_checksum_is_not_served(app: FastAPI, client: TestClient) -> None:
    doc = _doc(client)
    with app.state.session_factory() as session:
        sha = session.get(Document, doc).sha256
    blob = BlobStore(blob_root()).path_for(sha)
    blob.chmod(0o666)
    blob.write_bytes(blob.read_bytes() + b"changed")
    response = client.get(f"/api/v1/documents/{doc}/pages/0/image", headers=headers("u-maker"))
    assert response.status_code == 409 and error_code(response) == "STATE_INVALID"
